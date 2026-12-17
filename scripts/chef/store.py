"""셰프 작업·실행 시도·체크포인트의 로컬 저장과 재시작 복구."""

import hashlib
import json
import logging
import re
import secrets
import threading
from datetime import datetime, timedelta, timezone
from pathlib import Path, PureWindowsPath

from office_permissions import preserve_corrupt, write_private_atomic

from . import ChefError, new_attempt_id


def _json(data) -> str:
    """같은 내용은 같은 해시를 갖도록 키 순서와 공백을 고정한다."""
    return json.dumps(data, ensure_ascii=False, sort_keys=True, separators=(",", ":"), allow_nan=False)


def _read(path: Path) -> dict:
    """사전 형태의 JSON만 읽고 손상된 원본은 별도로 보존한다."""
    try:
        obj = json.loads(path.read_bytes())
        if not isinstance(obj, dict):
            raise ValueError
        return obj
    except ValueError as exc:
        preserve_corrupt(path)
        raise ChefError("state_corrupt", "저장된 작업 상태가 손상되었습니다.") from exc


def _check_id(value, pattern):
    """경로 요소는 정해진 형식의 단일 식별자로 제한한다."""
    if not isinstance(value, str) or not re.fullmatch(pattern, value) or PureWindowsPath(value).is_reserved():
        raise ChefError("invalid_id", "작업 또는 시도 식별자를 확인하세요.")


def _seq_of(job) -> int:
    """제출 순번을 정수로 읽는다(손으로 고쳐 문자열이 된 값도 안전하게)."""
    value = job.get("created_seq")
    if isinstance(value, bool):
        return 0
    if isinstance(value, int):
        return value
    if isinstance(value, str) and value.isdecimal():
        return int(value)
    return 0


class ChefStore:
    """서버 한 대에서 사용하는 상태 폴더에 작업별 파일을 저장한다."""

    def __init__(self, root):
        """저장소의 기준 경로와 쓰기 잠금을 준비한다."""
        self.root = Path(root).resolve()
        self.jobs = self._safe(self.root / "jobs")
        self.jobs.mkdir(parents=True, exist_ok=True)
        self._lock = threading.RLock()

    def _safe(self, path: Path) -> Path:
        """링크나 상위 폴더를 통해 작업 영역을 벗어나는 경로를 거부한다."""
        if not path.is_relative_to(self.root) or path.resolve() != path:
            raise ChefError("invalid_path", "허용되지 않은 저장 경로입니다.")
        return path

    def _dir(self, job_id, section=None, task_id=None) -> Path:
        """작업과 하위 과제 이름을 검증한 경로를 반환한다."""
        _check_id(job_id, r"job_[0-9a-f]{12}")
        path = self.jobs / job_id
        if section:
            _check_id(task_id, r"[\w-]+")
            path = path / section / task_id
        return self._safe(path)

    def _write(self, path: Path, text: str):
        """임시 파일도 같은 저장 영역 안에 있는지 확인한 뒤 원자적으로 쓴다."""
        self._safe(path)
        self._safe(path.with_name(path.name + ".tmp"))
        path.parent.mkdir(parents=True, exist_ok=True)
        write_private_atomic(path, text)

    def _next_seq(self) -> int:
        """같은 시각(마이크로초)에 만들어진 작업도 제출 순서를 갖도록 단조 번호를 준다."""
        path = self._safe(self.jobs / ".seq")
        with self._lock:
            try:
                value = int(path.read_text(encoding="utf-8").strip() or 0)
            except (OSError, ValueError):
                value = 0
            value = value + 1 if value > 0 else 1
            write_private_atomic(path, f"{value}\n")
            return value

    def create_job(self, title, goal, meta=None, *, save=True) -> dict:
        """식별자와 폴더를 한 번 만든다. 엔진은 첫 저장에도 같은 재시도 정책을 적용한다."""
        with self._lock:
            job_id = "job_" + secrets.token_hex(6)
            folder = self._dir(job_id)
            folder.mkdir()
            for name in ("attempts", "checkpoints", "worktrees"):
                (folder / name).mkdir()
            job = dict(job_id=job_id, title=title, goal=goal, meta=meta or {}, status="queued",
                       created_seq=self._next_seq(),
                       created_at=datetime.now(timezone(timedelta(hours=9))).isoformat(timespec="microseconds"),
                       plan={})
            if save:
                self.save_job(job)
            return job

    def save_job(self, job: dict):
        """계획과 작업 상태를 각각 교체하며 계획이 생략된 경우 기존 파일을 유지한다."""
        with self._lock:
            folder = self._dir(job["job_id"])
            state = job.copy()
            if "plan" in state:
                self._write(folder / "plan.json", _json(state.pop("plan")))
            self._write(folder / "job.json", _json(state))

    def load_job(self, job_id) -> dict:
        """상태에 별도 보관한 계획을 합쳐 반환한다."""
        with self._lock:
            folder = self._dir(job_id)
            path = self._safe(folder / "job.json")
            job = _read(path)
            if (job.get("job_id") != job_id or not isinstance(job.get("status"), str)
                    or not isinstance(job.get("created_at", ""), str)):
                preserve_corrupt(path)
                raise ChefError("state_corrupt", "작업 식별자 또는 상태가 손상되었습니다.")
            plan = self._safe(folder / "plan.json")
            if plan.exists():
                job["plan"] = _read(plan)
            return job

    def list_jobs(self) -> list[dict]:
        """손상된 작업만 건너뛰고 제출 순으로 정렬한다(같은 시각은 단조 번호로 가른다)."""
        with self._lock:
            jobs = []
            for folder in self.jobs.glob("job_*"):
                try:
                    jobs.append(self.load_job(folder.name))
                except (ChefError, FileNotFoundError):
                    continue
            return sorted(jobs, key=lambda j: (j.get("created_at", ""), _seq_of(j), j["job_id"]))

    def save_attempt(self, job_id, task_id, attempt) -> dict:
        """시도 번호를 자동 부여하거나 같은 시도의 상태를 갱신한다."""
        with self._lock:
            folder = self._dir(job_id, "attempts", task_id)
            row = dict(attempt, job_id=job_id, task_id=task_id)
            if not row.get("attempt_id"):
                previous = self.latest_attempt(job_id, task_id)
                n = int(previous["attempt_id"].rsplit("_", 2)[1]) + 1 if previous else 1
                row["attempt_id"] = new_attempt_id(task_id, n)
            name = row["attempt_id"]
            _check_id(name, rf"att_{task_id}_[1-9][0-9]*_[0-9a-f]{{6}}")
            path = folder / f"{name}.json"
            if self._safe(path).exists():
                row = {**_read(path), **row}
            self._write(path, _json(row))
            return row

    def latest_attempt(self, job_id, task_id) -> dict | None:
        """문자열 정렬 대신 숫자 순번으로 가장 최근 실행을 찾는다."""
        with self._lock:
            folder = self._dir(job_id, "attempts", task_id)
            paths = (p for p in folder.glob("*.json")
                     if re.fullmatch(rf"att_{task_id}_[1-9][0-9]*_[0-9a-f]{{6}}", p.stem))
            path = max(paths, key=lambda p: int(p.stem.rsplit("_", 2)[1]), default=None)
            if path is None:
                return None
            attempt = _read(self._safe(path))
            if (attempt.get("attempt_id") != path.stem or attempt.get("task_id") != task_id
                    or attempt.get("job_id") != job_id):
                preserve_corrupt(path)
                raise ChefError("state_corrupt", "시도 파일의 식별자가 일치하지 않습니다.")
            return attempt

    def save_checkpoint(self, job_id, task_id, attempt_id, data) -> Path:
        """내용 해시를 파일명으로 쓰고 시도별 재개 위치를 별도로 연결한다."""
        with self._lock:
            folder = self._dir(job_id, "checkpoints", task_id)
            _check_id(attempt_id, rf"att_{task_id}_[1-9][0-9]*_[0-9a-f]{{6}}")
            text = _json(data)
            path = folder / (hashlib.sha256(text.encode("utf-8")).hexdigest() + ".json")
            if self._safe(path).exists():
                self.load_checkpoint(path)
            else:
                self._write(path, text)
            self.save_attempt(job_id, task_id, dict(attempt_id=attempt_id, resume_from=str(path)))
            return path

    def load_checkpoint(self, path):
        """체크포인트의 위치와 바이트 해시를 검증한 뒤 내용을 복원한다."""
        path = self._safe(Path(path))
        if not path.is_relative_to(self.jobs) or len(path.relative_to(self.jobs).parts) != 4:
            raise ChefError("invalid_path", "체크포인트 위치를 확인하세요.")
        job_id, section, task_id, name = path.relative_to(self.jobs).parts
        if section != "checkpoints" or self._dir(job_id, section, task_id) != path.parent:
            raise ChefError("invalid_path", "체크포인트 위치를 확인하세요.")
        _check_id(name, r"[0-9a-f]{64}\.json")
        raw = path.read_bytes()
        try:
            if hashlib.sha256(raw).hexdigest() != path.stem:
                raise ValueError
            return json.loads(raw)
        except ValueError as exc:
            preserve_corrupt(path)
            raise ChefError("checkpoint_corrupt", "체크포인트가 손상되었습니다.") from exc

    def _resume(self, job: dict):
        """계획 원문은 유지하고 작업 상태에만 재개 정보를 기록한다."""
        job_id = job["job_id"]
        tasks = job.get("tasks") or job.get("plan", {}).get("tasks", [])
        if isinstance(tasks, list) and all(isinstance(t, dict) for t in tasks):
            entries = [(t.get("task_id") or t.get("id"), t) for t in tasks]
        elif isinstance(tasks, dict) and all(isinstance(t, dict) for t in tasks.values()):
            entries = list(tasks.items())
        else:
            source = "job.json" if job.get("tasks") else "plan.json"
            preserve_corrupt(self._dir(job_id) / source)
            raise ChefError("state_corrupt", "과제 목록이 손상되었습니다.")
        done = ("done", "completed", "succeeded", "canceled", "cancelled")
        job.update(status="resuming", resume_tasks=[], resume_from={})
        for task_id, task in entries:
            if task.get("status") in done:
                continue
            attempt = self.latest_attempt(job_id, task_id) or {}
            if attempt.get("status") in done:
                continue
            checkpoint = attempt.get("resume_from")
            if checkpoint is not None:
                folder = self._dir(job_id, "checkpoints", task_id)
                if not isinstance(checkpoint, str) or Path(checkpoint).parent != folder:
                    raise ChefError("invalid_path", "시도와 체크포인트가 일치하지 않습니다.")
                self.load_checkpoint(checkpoint)
                job["resume_from"][task_id] = checkpoint
            job["resume_tasks"].append(task_id)
        self.save_job({k: v for k, v in job.items() if k != "plan"})

    def restore(self) -> dict:
        """손상된 작업을 건너뛰고 대기 순서와 실행 중이던 과제를 복원한다."""
        with self._lock:
            result = {"resuming": [], "queued": []}
            for job in self.list_jobs():
                if job["status"] == "queued":
                    result["queued"].append(job)
                elif job["status"] in ("running", "assembling", "reviewing", "resuming"):
                    try:
                        self._resume(job)
                    except (ChefError, OSError, ValueError):
                        logging.getLogger(__name__).warning("작업 복구 보류 (%s)", job["job_id"])
                        continue
                    result["resuming"].append(job)
            return result
