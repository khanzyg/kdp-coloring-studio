"""등록·선택 상태를 건드리지 않고 설정한 루트 바로 아래 Git 프로젝트를 읽는다."""

from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
import hashlib
import json
import subprocess
import threading
import time

from office_permissions import write_private_atomic

from . import ChefError
from .redact import mask_payload

_LOCK = threading.Lock()


class ProjectList(list):
    """목록 응답에 실패한 저장소의 수만 별도로 보관한다."""

    git_error = 0


def _git(folder, timeout, *args):
    """상태 조회가 인덱스를 다시 쓰거나 터미널을 기다리지 않게 한다."""
    return subprocess.check_output(
        ["git", "--no-optional-locks", "-c", "core.quotepath=false", *args],
        cwd=folder, timeout=timeout, stdin=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
    ).decode("utf-8", errors="replace").rstrip("\r\n")


def _paragraph(raw):
    """README 제목, 빈 줄과 앞쪽 배지를 건너뛰고 첫 문단을 한 줄로 잇는다."""
    lines = []
    for line in raw.decode("utf-8-sig", errors="replace").splitlines():
        line = line.strip()
        if line.startswith(("===", "---")) and len(lines) == 1:
            lines.clear()
            continue
        if not line or line.startswith(("#", "![", "[![", "<!--")):
            if lines:
                break
            continue
        lines.append(line)
    return " ".join(lines)


def _project(folder, cfg, old, now):
    """캐시 적중 시에도 작업 파일과 현재 브랜치는 새로 확인한다."""
    timeout = cfg.get("executor.git_timeout_s")
    timestamp, head = _git(folder, timeout, "rev-list", "--timestamp", "-1", "HEAD").split()
    status = _git(folder, timeout, "status", "--porcelain", "-uall", "-b", "-z")
    header, _, files = status.partition("\0")
    branch = header.removeprefix("## ").split("...")[0].split(" ")[0]
    raw = b""
    for name in ("README.md", "README", "README.txt"):
        path = folder / name
        if path.is_file() and path.resolve() == path:
            raw = path.read_bytes()
            break
    key = [head, hashlib.sha256(raw).hexdigest(), int(timestamp)]
    length = cfg.get("projects.max_readme_chars")
    if (not isinstance(old, dict) or old.get("key") != key or old.get("length") != length
            or not isinstance(old.get("at"), (int, float))
            or not 0 <= now - old["at"] < cfg.get("projects.cache_ttl_s")
            or not isinstance(old.get("subject"), str) or not isinstance(old.get("summary"), str)):
        old = dict(key=key, at=now, length=length, summary=mask_payload(_paragraph(raw))[:length],
                   subject=mask_payload(_git(folder, timeout, "log", "-1", "--format=%s", head)))
    row = dict(name=folder.name, branch=branch, dirty=bool(files),
               last_commit_at=datetime.fromtimestamp(int(timestamp), timezone.utc).isoformat(),
               commit_subject=old["subject"], description=old["summary"] or old["subject"][:length],
               description_source="readme" if old["summary"] else "commit")
    return row, old


def list_projects(cfg, refresh=False) -> list[dict]:
    """최신 커밋부터 나열하고 비공개 폴더, 링크, Git 오류 항목은 생략한다."""
    cache = cfg.state_root() / "projects-cache.json"
    if any(p.resolve() != p for p in (cache, cache.with_suffix(".json.tmp"))):
        raise ChefError("invalid_path", "프로젝트 캐시에 연결 경로를 사용할 수 없습니다.")
    hidden = {name.casefold() for name in cfg.get("hidden_projects")}
    result = ProjectList()
    with _LOCK:
        now = time.time()
        try:
            previous = {} if refresh else json.loads(cache.read_bytes())
            if not isinstance(previous, dict):
                previous = {}
        except (OSError, ValueError):
            previous = {}
        entries = {}
        folders, seen = [], set()
        for root in cfg.project_roots():
            try:
                candidates = list(root.iterdir())
            except OSError:
                continue
            for folder in candidates:
                if folder.name.startswith(".") or folder.name.casefold() in hidden:
                    continue
                try:
                    # 루트가 겹치면 같은 저장소를 두 번 읽지 않는다.
                    key = folder.resolve()
                except (OSError, RuntimeError):
                    continue
                if key in seen:
                    continue
                seen.add(key)
                folders.append(folder)

        def collect(folder):
            """한 저장소를 읽고 결과를 돌려준다(타임아웃·오류는 그 항목만 실패)."""
            try:
                marker = folder / ".git"
                if folder.resolve() != folder or not marker.exists() or marker.resolve() != marker:
                    return None, None, None
                identity = hashlib.sha256(str(folder).encode()).hexdigest()
                item, entry = _project(folder, cfg, previous.get(identity), now)
                return identity, item, entry
            except (OSError, RuntimeError, ValueError, OverflowError, subprocess.SubprocessError):
                return None, None, False

        # 저장소별 git 호출을 병렬로 돌려 목록 응답 시간을 줄인다(결과 순서는 아래에서 정렬).
        workers = max(1, min(8, len(folders)))
        with ThreadPoolExecutor(max_workers=workers) as pool:
            results = list(pool.map(collect, folders))
        for identity, item, entry in results:
            if entry is False:
                result.git_error += 1
                continue
            if identity is None or identity in entries:
                continue
            entries[identity] = entry
            result.append(item)
        if entries != previous or not cache.exists() or refresh:
            cache.parent.mkdir(parents=True, exist_ok=True)
            write_private_atomic(cache, json.dumps(entries, ensure_ascii=False))
    result.sort(key=lambda item: item["last_commit_at"], reverse=True)
    return result
