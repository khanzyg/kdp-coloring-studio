"""승인된 셰프 작업을 배정하고 시도별 활동과 복구 순서를 관리한다."""

import json
import logging
import threading
import time
from contextlib import contextmanager
from copy import deepcopy
from dataclasses import asdict, dataclass, field
from pathlib import Path

import local_council
import office_permissions

from . import ChefError, dag, delegation, new_attempt_id, talkroom, watchdog, worktree
from .approvals import Idempotency, action_requires_approval, delegated_steps, job_delegation
from .executor import AttemptRequest, AttemptResult
from .redact import mask_payload


@dataclass
class _Active:
    """같은 과제를 다시 실행해도 이전 콜백과 섞이지 않는 시도별 자료."""

    request: AttemptRequest
    signals: watchdog.Signals
    watch: watchdog.WatchState
    snapshot: dict | None = None
    baseline: dict | None = None
    start_head: str = ""
    snapshot_options: dict = field(default_factory=dict)
    reported: list[str] = field(default_factory=list)
    pending_progress: str = ""
    exited: threading.Event = field(default_factory=threading.Event)


def _short(value):
    """이벤트 한도보다 짧게 자르기 전에 민감한 값을 가린다."""
    return mask_payload(str(value))[:400]


def _outputs(root, spec, changes=None):
    """명세의 모든 파일이 작업 트리 안에 링크 없이 남아 있어야 한다."""
    paths = [root / name for name in spec["outputs"]]
    if changes is not None and not set(paths).issubset(root / name for name in changes):
        return []
    try:
        if all(p.is_relative_to(root) and p.resolve() == p and p.is_file() for p in paths):
            return paths
    except (OSError, RuntimeError):
        pass
    return []


def _review_verdict(output, paths):
    """설명이나 코드 블록 안의 JSON도 읽고 상충하는 결과에서는 반려를 우선한다."""
    def sources():
        yield output
        for path in paths:
            with path.open(encoding="utf-8-sig", errors="replace") as report:
                yield report.read()

    decoder = json.JSONDecoder()
    passed = False
    for source in sources():
        offset = 0
        while (start := source.find("{", offset)) >= 0:
            try:
                obj, offset = decoder.raw_decode(source, start)
            except (ValueError, RecursionError):
                offset = start + 1
                continue
            if obj.get("verdict") == "fail":
                return False, json.dumps(mask_payload(obj), ensure_ascii=False)[:200]
            if obj.get("verdict") == "pass":
                passed = True
    return passed, ""


class _SaveFailed(ChefError):
    """저장 실패를 이미 보류 처리한 경로에서 재귀적으로 다시 저장하지 않는다."""


_PHASE_STATUS = dict(work="running", assemble="assembling", review="reviewing", done="done")


class ChefEngine:
    """한 서버에서 상태 변경과 배정을 직렬화하고 실제 실행은 잠금 밖에서 한다."""

    def __init__(self, cfg, events, store, gate, executor, clock=time.time):
        self.cfg, self.events, self.store = cfg, events, store
        self.gate, self.executor, self.clock = gate, executor, clock
        self._ids = Idempotency(store, "jobs", cfg.get("approval.idempotency_keep"))
        self._lock = threading.RLock()
        self._jobs = {}
        self._active = {}
        self._workers = []
        self._queue = []
        self._tick_errors = {}
        self._outputs = {}
        self._closed = threading.Event()
        self._timer = threading.Thread(target=self._poll, daemon=True)
        self._timer.start()

    def _system_error(self, name, exc, job_id="", **fields):
        """로그와 이벤트 중 어느 하나가 실패해도 감시 스레드는 유지한다."""
        error = type(exc).__name__
        logging.getLogger(__name__).warning("%s %s %s", name, job_id, error)
        try:
            self.events.append(name, job_id=job_id, error=error, **fields)
        except Exception:
            pass  # 이벤트 경로도 쓸 수 없을 때는 위 로그 한 줄만 남는다.

    def _poll(self):
        while not self._closed.is_set():
            try:
                if self._closed.wait(self.cfg.get("watchdog.poll_seconds")):
                    return
                self.tick()
            except Exception as exc:
                self._system_error("system.watchdog_error", exc)
                self._closed.wait(0.05)

    def _get(self, job_id):
        if job_id not in self._jobs:
            try:
                self._jobs[job_id] = self.store.load_job(job_id)
            except FileNotFoundError as exc:
                raise ChefError("job_not_found", "작업을 찾지 못했습니다.") from exc
        return self._jobs[job_id]

    def _persist(self, job, save, *args):
        """같은 식별자에만 짧게 세 번 재시도하고 더 이상 실행을 허용하지 않는다."""
        for retry in range(4):
            try:
                return save(*args)
            except Exception as exc:
                if retry < 3:
                    time.sleep(0.02 * 2**retry)
                    continue
                key = job["job_id"]
                if key in self._queue:
                    self._queue.remove(key)
                job.update(status="needs_human", reason="save_failed", queue_position=0)
                for task in job.get("tasks", {}).values():
                    if task.get("status") == "running":
                        task["status"] = "failed"
                    active = self._active.pop(task.get("attempt_id"), None)
                    if active:
                        active.request.cancel_event.set()
                self._system_error("system.save_failed", exc, key, retries=retry)
                # 시도나 체크포인트만 실패했으면 정상 상태 파일로 자동 재개를 막는다.
                if save != self.store.save_job:
                    try:
                        self.store.save_job({k: v for k, v in job.items() if k != "plan"})
                    except Exception:
                        pass
                raise _SaveFailed("save_failed", "작업을 저장하지 못해 실행을 보류했습니다.") from exc

    def _save(self, job):
        self._persist(job, self.store.save_job, {k: v for k, v in job.items() if k != "plan"})

    def _emit(self, job, name, task=None, **payload):
        fields = {}
        if task:
            task["last_event"] = name
            fields = dict(task_id=task["task_id"], attempt_id=task["attempt_id"],
                          model=task["model"], agent=task["agent"], actor="worker")
            if name == "task.progress" and len(json.dumps(fields["agent"])) > 150:
                fields.pop("agent")  # 비정상적으로 긴 담당자명도 진행 본문 200자를 넘지 않게 한다.
        if name in ("job.created", "plan.received"):
            self._persist(job, self.store.save_job, job)
        else:
            self._save(job)
        self.events.append(name, job_id=job["job_id"], **fields, **mask_payload(payload))

    def _progress(self, job, task, active, now):
        """감시 신호와 별개로 과제별 최신 활동만 남기고, 같은 종류의 반복은 15초로 묶는다."""
        signal = active.pending_progress
        if not signal:
            return
        sent = task.setdefault("_progress_at", {})
        if sent:
            latest = max(sent, key=sent.get)
            if latest == signal and task["last_event"] == "task.progress":
                active.pending_progress = ""
                return
            if now - sent[latest] < 1 or (signal in sent and now - sent[signal] < 15):
                return  # 바뀐 신호는 다음 감시 주기까지 보존한다.
        active.pending_progress = ""
        sent[signal] = now
        self._emit(job, "task.progress", task, signal=signal)

    def _model_of(self, agent):
        """설정에 없으면 그 대장의 최상위 모델을 쓴다(빈 모델로 승계되는 일 방지)."""
        return self._backup_model(agent) or "default"

    def _chef_view(self, job, tasks):
        """전광판·무대가 실제 지휘자와 관측 모델을 그릴 수 있게 현재 값을 계산한다."""
        plan = job.get("plan") if isinstance(job.get("plan"), dict) else {}
        lead = plan.get("chef") if isinstance(plan.get("chef"), dict) else {}
        primary = lead.get("primary") or ""
        rows = [t for t in tasks.values() if isinstance(t, dict)]
        running = next((t for t in rows if t.get("status") == "running"), None)
        current = (running or {}).get("agent") or primary or (rows[0].get("agent") if rows else "")
        model = ((running or {}).get("model")
                 or next((t.get("model") for t in rows if t.get("agent") == current and t.get("model")), "")
                 or (self._model_of(current) if current else ""))
        order = [a for a in (self.cfg.get("default_agent_order") or []) if isinstance(a, str) and a]
        backups = [a for a in (lead.get("backups") or order) if isinstance(a, str) and a != primary]
        observed = list((running or {}).get("observed_models") or [])
        if not observed:
            seen = next((t.get("observed_models") for t in rows
                         if t.get("agent") == current and t.get("observed_models")), [])
            observed = list(seen or []) if isinstance(seen, list) else []
        return dict(primary=primary or current, current=current, model=model,
                    observed=observed[:delegation.MAX_OBSERVED], backups=list(dict.fromkeys(backups))[:3])

    def _phone_view(self, job):
        """폰·PC 시계 차이에 기대지 않게 남은 초를 서버 기준으로 붙인다."""
        phone = dict(job.get("phone_ai") or {})
        deadline = phone.get("deadline")
        if isinstance(deadline, (int, float)) and deadline > 0:
            phone["remaining_s"] = max(0, round(deadline - self.clock(), 1))
        return phone

    def _public(self, job):
        tasks = job.get("tasks", {})
        if not isinstance(tasks, dict):
            tasks = {}
        done = sum(isinstance(t, dict) and t.get("status") == "done" for t in tasks.values())
        data = {k: job[k] for k in ("job_id", "title", "goal", "created_at", "status",
                                   "approval_id", "queue_position", "reason", "phase",
                                   "unreviewed", "violations", "unread_instructions",
                                   "committed_sha", "auto_approve", "auto_approve_steps") if k in job}
        if job["status"] == "approval_pending" and job.get("action_approval"):
            data["approval_id"] = job["action_approval"]["approval_id"]
        # 폰·PC 시계 차이에 기대지 않게 서버 기준 남은 시간을 함께 보낸다.
        phone = self._phone_view(job)
        data.update(progress=100 * done // max(1, len(tasks)), phone_ai=phone,
                    chef=self._chef_view(job, tasks))
        return mask_payload(data)

    def list_jobs(self):
        """제출 시각 순으로 작업 요약을 돌려준다."""
        with self._lock:
            return [self._public(self._jobs.get(job["job_id"], job)) for job in self.store.list_jobs()]

    def register_media(self, job_id, path, kind, caption=""):
        """같은 서버의 이벤트 순번을 이어서 미디어를 등록한다."""
        with self._lock:
            self._get(job_id)
        return talkroom.register_media(job_id, path, kind, caption, cfg=self.cfg, events=self.events)

    def state(self, job_id):
        """시도 입력, 비공개 경로, 멱등키를 제외한 화면 상태를 만든다."""
        with self._lock:
            job = self._get(job_id)
            approvals = [asdict(a) for a in self.gate.list_for_job(job_id)]
            for row in approvals:
                row.pop("idempotency_key", None)
            pending = talkroom.instruction_counts(self.store, job_id)
            private = {"resume_from", "packet", "backups", "_progress_at", "_resuming", "_model_at"}
            tasks = [{k: v for k, v in t.items() if k not in private}
                     for t in job.get("tasks", {}).values()]
            specs = {t["task_id"]: t for t in job.get("plan", {}).get("tasks", [])}
            for task in tasks:
                spec = specs.get(task["task_id"], {})
                task["phase"] = spec.get("phase", "work")
                task["depends_on"] = spec.get("depends_on", [])
                task["write_scope"] = spec.get("write_scope", [])
                task["done_criteria"] = spec.get("done_criteria", [])
                task["timeout_s"] = spec.get("timeout_s", 0)
                task["max_attempts"] = spec.get("max_attempts", 0)
                task["pending_instructions"] = pending.get(task["task_id"], 0)
                task["output_summary"] = (self._output_summary(job_id, task)
                                          if task.get("status") == "done" else "")
            return mask_payload(dict(job=self._public(job), tasks=tasks, approvals=approvals,
                                     pending_instructions=sum(pending.values()),
                                     unread_instructions=job.get("unread_instructions", 0),
                                     unreviewed=job.get("unreviewed", True),
                                     queue=dict(queue_position=job.get("queue_position", 0),
                                                reason=job.get("reason", ""), length=len(self._queue)),
                                     phone_ai=self._phone_view(job), media=talkroom.media_index(self.events, job_id)))

    def create_job(self, payload, idempotency_key=None):
        """같은 키의 작업은 재부팅 뒤에도 최초 접수 결과를 돌려준다."""
        if not isinstance(payload, dict):
            raise ChefError("bad_job", "작업 요청은 객체여야 합니다.")
        steps = delegated_steps(payload, self.cfg)
        option = payload.get("phone_ai", "none")
        goal = payload.get("goal") or payload.get("title")
        title = payload.get("title") or goal
        if not all(isinstance(x, str) and x.strip() for x in (title, goal)):
            raise ChefError("bad_job", "작업 목표가 필요합니다.")
        if option not in self.cfg.get("phone_ai.options"):
            raise ChefError("bad_phone_ai", "초대할 폰 AI를 확인하세요.")

        def create():
            job = self.store.create_job(title, goal, mask_payload(payload.get("meta", {})), save=False)
            self._jobs[job["job_id"]] = job
            job.update(status="draft", tasks={}, phone_ai=dict(option=option, joined=False),
                       auto_approve=bool(steps), auto_approve_steps=steps)
            self._emit(job, "job.created")
            if steps:
                self._emit(job, "job.delegation", actor="user", delegated_by="user", delegated_steps=steps)
            if option == "none":
                job["status"] = "approval_pending"
                self._save(job)
            else:
                self._invite(job)
            return self._public(job)

        with self._lock:
            return self._ids.run("create_job", idempotency_key, payload, create)

    def _invite(self, job):
        job["status"] = "phone_ai_wait"
        job["phone_ai"].update(deadline=self.clock() + self.cfg.get("phone_ai.invite_timeout_s"),
                               timed_out=False)
        self._emit(job, "phone_ai.invited", **job["phone_ai"])

    def _timeout(self, job):
        phone = job["phone_ai"]
        if not phone["timed_out"] and self.clock() >= phone["deadline"]:
            phone["timed_out"] = True
            self._emit(job, "phone_ai.timeout")

    def phone_ai_event(self, job_id, joined=False, decision="", who=""):
        """초대 기한이 지나면 사용자의 연장 또는 단독 진행 선택을 기다린다."""
        with self._lock:
            job = self._get(job_id)
            if job["status"] != "phone_ai_wait":
                error = ChefError("already_decided", "이미 폰 AI 대기가 끝난 작업입니다.")
                error.current = dict(status=job["status"], phone_ai=job.get("phone_ai", {}))
                raise error
            self._timeout(job)
            phone = job["phone_ai"]
            if not joined and not decision:
                return self._public(job)
            if joined is True and not phone["timed_out"] and not decision:
                option = phone.get("option") or "none"
                name = who if who in ("mungchi", "molkang") else (option if option in ("mungchi", "molkang") else "")
                if option == "both" and name not in ("mungchi", "molkang"):
                    raise ChefError("bad_decision", "어느 폰 AI가 입장하는지 지정하세요.")
                joined_by = phone.setdefault("joined_by", [])
                if name and name in joined_by:
                    return self._public(job)  # 같은 입장을 다시 보내도 상태·이벤트를 늘리지 않는다.
                if name:
                    joined_by.append(name)
                need = {"mungchi", "molkang"} if option == "both" else ({name} if name else set())
                if not need or need.issubset(set(joined_by)):
                    phone["joined"] = True
                    job["status"] = "approval_pending"
                    self._emit(job, "phone_ai.joined", joined_by=list(joined_by))
                else:
                    self._emit(job, "phone_ai.joined", joined_by=list(joined_by), partial=True)
            elif joined is True and phone["timed_out"]:
                # 기한이 지난 뒤의 입장은 사라진 선택이다 — 화면은 결정(대기/단독)을 고르면 된다.
                error = ChefError("already_decided", "폰 AI 입장 기한이 지났습니다. 더 기다리거나 단독 진행을 고르세요.")
                error.current = dict(status=job["status"], phone_ai=phone)
                raise error
            elif phone["timed_out"] and not joined and decision in ("wait", "start_without"):
                phone["decision"] = decision
                self._emit(job, "phone_ai.decision", decision=decision)
                if decision == "wait":
                    self._invite(job)
                else:
                    job["status"] = "approval_pending"
                    self._save(job)
            else:
                raise ChefError("bad_decision", "입장 기한과 대기 또는 단독 진행 선택을 확인하세요.")
            return self._public(job)

    def _backup_model(self, agent):
        """승계 담당자의 모델 — 설정 → 그 대장의 최상위 모델 → 빈 값 순으로 찾는다."""
        if not isinstance(agent, str) or not agent:
            return ""
        configured = (self.cfg.get("agents") or {}).get(agent) or {}
        model = configured.get("model") if isinstance(configured, dict) else ""
        if isinstance(model, str) and model.strip():
            return model.strip()
        return str(local_council.TOP_MODEL_IDS.get(agent) or "")

    def _task(self, spec, plan):
        agent = spec["assignee"]["agent"]
        backups = spec.get("backups", plan["chef"].get("backups", self.cfg.get("default_agent_order")))
        if not isinstance(backups, list) or not all(isinstance(a, str) and a.strip() for a in backups):
            raise ChefError("bad_task", "예비 담당자 목록을 확인하세요.")
        return dict(task_id=spec["task_id"], title=spec["title"], status="pending",
                    agent=agent, model=spec["assignee"]["model"], attempt_no=0, attempt_id="",
                    backups=list(dict.fromkeys(a for a in backups if a != agent)), last_event="")

    def attach_plan(self, job_id, plan_data):
        """검증한 명세 전체의 해시에 묶인 승인 요청을 한 번만 만든다."""
        with self._lock:
            job = self._get(job_id)
            if job["status"] != "approval_pending" or job.get("approval_id"):
                raise ChefError("bad_state", "지금은 명세를 등록할 수 없습니다.")
            plan = dag.validate_plan(plan_data)
            tasks = {key: self._task(plan.tasks[key], plan_data) for key in plan.topo_order()}
            if "step1_spec" in job_delegation(job, self.cfg):
                # 포화 시 명세·승인 번호가 남지 않아 같은 작업에 다시 제출할 수 있다.
                self._check_capacity(dict(job, tasks=tasks), plan)
            job.update(plan=deepcopy(plan_data), tasks=tasks,
                       unreviewed=not any(plan.phase_of(tid) == "review" for tid in tasks))
            self._emit(job, "plan.received", spec_sha256=plan.spec_hash())
            approval = self.gate.request(job_id, "step1_spec", plan_data["goal"], detail=plan.spec_hash(),
                                         tasks=list(plan.tasks.values()), risk=plan_data.get("risk", "normal"))
            job["approval_id"] = approval.approval_id
            self._save(job)
            if approval.status == "granted":
                self._plan(job)
                self._apply_decision(job, approval.status)
                return self.dispatch(job_id)
            return self._public(job)

    def _plan(self, job, granted=True):
        if not job.get("plan") or not job.get("approval_id"):
            raise ChefError("plan_required", "실행하려면 분배명세와 승인이 필요합니다.")
        stored = self.store.load_job(job["job_id"])
        if stored.get("plan") != job["plan"]:
            raise ChefError("approval_required", "접수 후 저장 명세가 변경되었습니다.")
        plan = dag.validate_plan(job["plan"])
        if not isinstance(job.get("tasks"), dict) or plan.tasks.keys() != job["tasks"].keys():
            raise ChefError("state_corrupt", "과제 목록이 명세와 일치하지 않습니다.")
        for tid, spec in plan.tasks.items():
            current = job["tasks"][tid]
            initial = self._task(spec, job["plan"])
            if not isinstance(current, dict) or not initial.keys() <= current.keys():
                raise ChefError("state_corrupt", "저장된 과제의 필수 값이 없습니다.")
            allowed = [initial["agent"], *initial["backups"]]
            agent = current["agent"]
            model = initial["model"] if agent == initial["agent"] else self._backup_model(agent)
            # 예전에 빈 모델로 저장된 승계 기록은 그대로 받아들인다(재개 호환).
            stale_model = current["model"] != model and not (current["model"] == "" and model)
            if (current["task_id"] != tid or agent not in allowed or stale_model
                    or current["backups"] != allowed[allowed.index(agent) + 1:]
                    or type(current["attempt_no"]) is not int or current["attempt_no"] < 0):
                raise ChefError("approval_required", "담당자 또는 시도 정보가 명세와 일치하지 않습니다.")
        approval = self.gate.get(job["approval_id"])
        if (approval.job_id != job["job_id"] or approval.kind != "step1_spec"
                or approval.detail != plan.spec_hash() or granted and approval.status != "granted"):
            raise ChefError("approval_required", "현재 명세와 일치하는 승인이 필요합니다.")
        return plan

    @staticmethod
    def _action_payload(plan, tid):
        return dict(task_id=tid, action_type=plan.action_type_of(tid), write_scope=plan.tasks[tid]["write_scope"])

    def _check_action(self, job, plan, approval):
        """명세 승인과 별개로 이번 과제에 한정된 행위 승인인지 확인한다."""
        target = job["action_approval"]
        tid = target["task_id"]
        if (approval.approval_id != target["approval_id"] or approval.job_id != job["job_id"]
                or approval.kind != "task_action" or approval.detail != plan.spec_hash()
                or tid not in plan.tasks or not action_requires_approval(plan.action_type_of(tid))
                or any(approval.payload.get(k) != v for k, v in mask_payload(self._action_payload(plan, tid)).items())):
            raise ChefError("approval_required", "현재 과제와 일치하는 행위 승인이 필요합니다.")

    def _apply_decision(self, job, status):
        if status == "granted":
            job["status"] = "ready"
            self._save(job)
        elif status in ("rejected", "expired"):
            self._end(job, "needs_human" if job.get("action_approval") else "stopped", status)

    def _pending_approval(self, job):
        target = job.get("action_approval")
        approval = self.gate.get(target["approval_id"] if target else job["approval_id"])
        if target:
            self._check_action(job, self._plan(job), approval)
        return approval

    def _allow_action(self, job, plan, tid):
        """승인 대기 중인 과제는 실행 슬롯이나 대기열을 점유하지 않는다."""
        target = job.get("action_approval")
        if target:
            approval = self.gate.get(target["approval_id"])
            self._check_action(job, plan, approval)
            if tid != target["task_id"]:
                raise ChefError("approval_required", "승인 대상 과제가 다릅니다.")
        elif action_requires_approval(plan.action_type_of(tid)):
            spec = plan.tasks[tid]
            approval = self.gate.request(job["job_id"], "task_action",
                                         f'{plan.action_type_of(tid)} · {spec["title"]}',
                                         detail=plan.spec_hash(), risk=job["plan"].get("risk", "normal"),
                                         payload=self._action_payload(plan, tid))
            job["action_approval"] = dict(task_id=tid, approval_id=approval.approval_id)
        else:
            return True
        if approval.status == "granted":
            return True
        if approval.status == "pending":
            job.update(status="approval_pending", queue_position=0, reason="task_action")
            self._save(job)
        else:
            self._apply_decision(job, approval.status)
        return False

    def decide_approval(self, approval_id, decision, actor, channel, idempotency_key=None):
        """승인 범위와 현재 명세가 일치할 때만 대기열에 배정한다."""
        with self._lock:
            approval = self.gate.get(approval_id)
            job = self._get(approval.job_id)
            target = job.get("action_approval")
            if approval_id != (target["approval_id"] if target else job.get("approval_id")):
                # 이전 요청의 멱등 응답으로 새 행위 승인을 통과시키지 않는다.
                if approval.status != "pending" and idempotency_key is not None:
                    return self.gate.decide(approval_id, decision, actor, channel, idempotency_key)
                raise ChefError("approval_required", "현재 작업의 승인 요청이 아닙니다.")
            plan = self._plan(job, granted=bool(target))
            if target:
                self._check_action(job, plan, approval)
            if approval.status == "pending":
                if job["status"] != "approval_pending":
                    raise ChefError("bad_state", "승인 대기 상태가 아닙니다.")
                if decision in ("approve", "granted", "grant"):
                    self._check_capacity(job, plan)
            if approval.status == "expired" and job["status"] == "approval_pending":
                self._apply_decision(job, "expired")
            result = self.gate.decide(approval_id, decision, actor, channel, idempotency_key)
            if job["status"] == "approval_pending":
                self._apply_decision(job, result["status"])
                if result["status"] == "granted":
                    self.dispatch(job["job_id"])
            return result

    def _check_capacity(self, job, plan):
        if len(self._queue) >= self.cfg.get("queue_max") and not self._available(job, plan):
            raise ChefError("queue_full", "대기열에 빈 자리가 없습니다.")

    def _available(self, job, plan):
        tasks = job["tasks"]
        ready = plan.ready_tasks(key for key, t in tasks.items() if t["status"] == "done")
        if target := job.get("action_approval"):
            ready = [key for key in ready if key == target["task_id"]]
        busy = {a.request.agent for a in self._active.values()}
        # 같은 트리의 변경을 한 시도에만 귀속한다. 격리한 다른 작업은 병렬 실행한다.
        active = [a.request for a in self._active.values()]
        if len(busy) >= self.cfg.get("max_parallel", 3) or any(a.job_id == job["job_id"] for a in active):
            return []
        if active and not self.cfg.get("worktree_isolation"):
            if any(a.write for a in active):
                return []
            ready = [key for key in ready if not plan.tasks[key]["write_scope"]]
        return [key for key in ready if tasks[key]["status"] == "pending" and tasks[key]["agent"] not in busy]

    def dispatch(self, job_id):
        """대기 순서를 존중해 의존성이 풀리고 담당자가 빈 과제만 배정한다."""
        with self._lock:
            job = self._get(job_id)
            self._plan(job)
            if job["status"] not in ("ready", "running", "assembling", "reviewing", "queued") or self._closed.is_set():
                raise ChefError("bad_state", "실행할 수 없는 작업입니다.")
            self._pump()
            return self._public(job)

    def _enter_phase(self, job, target):
        """비어 있는 단계도 한 번씩 통과하고 대기열 복귀 때는 중복 발행하지 않는다."""
        phases = (*dag.PHASES, "done")
        current = phases.index(job["phase"]) if job.get("phase") in phases else -1
        job.update(queue_position=0, reason="")
        for phase in phases[current + 1:phases.index(target) + 1]:
            if phase == "done":
                pending = talkroom.instruction_counts(self.store, job["job_id"])
                job["unread_instructions"] = sum(pending.values())
            job.update(phase=phase, status=_PHASE_STATUS[phase])
            if phase == "done" and job["unread_instructions"]:
                self._emit(job, "job.completed_with_unread", status="done",
                           unread_instructions=job["unread_instructions"])
            event = "job.started" if phase == "work" else "job." + job["status"]
            self._emit(job, event, **({"unreviewed": job["unreviewed"]} if phase == "done" else {}))
        job["status"] = _PHASE_STATUS[target]

    def _pump(self, *, during_tick=False):
        if self._closed.is_set():
            return
        for key in list(dict.fromkeys([*self._queue, *self._jobs])):
            with self._tick_item(key, enabled=during_tick):
                self._pump_job(key)
        for position, key in enumerate(list(self._queue), 1):
            with self._tick_item(key, enabled=during_tick):
                job = self._jobs[key]
                if job.get("queue_position") != position:
                    job["queue_position"] = position
                    self._emit(job, "queue.position", queue_position=position)

    def _pump_job(self, key):
        job = self._jobs[key]
        if job["status"] not in ("ready", "running", "assembling", "reviewing", "queued"):
            return
        try:
            plan = self._plan(job)
        except (ChefError, OSError) as exc:
            self._end(job, "needs_human", str(exc))
            return
        tasks = job["tasks"]
        if all(t["status"] == "done" for t in tasks.values()):
            if key in self._queue:
                self._queue.remove(key)
            self._complete(job, plan)
            return
        while available := self._available(job, plan):
            if key in self._queue:
                self._queue.remove(key)
            task_id = available[0]
            task, spec = tasks[task_id], plan.tasks[task_id]
            limit = min(spec["max_attempts"], self.cfg.get("watchdog.max_attempts_per_task"))
            if task["attempt_no"] >= limit and not task.get("_resuming"):
                self._end(job, "needs_human", "attempts_exhausted")
                break
            try:
                if not self._allow_action(job, plan, task_id):
                    break
            except _SaveFailed:
                raise
            except (ChefError, OSError) as exc:
                self._end(job, "needs_human", getattr(exc, "code", "approval_unavailable"))
                break
            self._enter_phase(job, plan.phase_of(task_id))
            self._launch(job, task, spec)
        if job["status"] in ("needs_human", "approval_pending"):
            return
        if not any(t["status"] == "running" for t in tasks.values()) and key not in self._queue:
            if len(self._queue) >= self.cfg.get("queue_max"):
                if job["status"] == "ready":
                    raise ChefError("queue_full", "대기열에 빈 자리가 없습니다.")
                self._end(job, "needs_human", "queue_full")
                return
            self._queue.append(key)
            reason = "slots_full" if len(self._active) >= self.cfg.get("max_parallel", 3) else "agent_busy"
            job.update(status="queued", queue_position=len(self._queue), reason=reason)
            self._emit(job, "job.queued", queue_position=len(self._queue), reason=reason)
            self._emit(job, "queue.position", queue_position=len(self._queue))

    def _complete(self, job, plan):
        """복구로 마지막 과제를 건너뛴 경우에도 실제 파일과 검수 기록을 확인한다."""
        key = job["job_id"]
        isolated = self.cfg.get("worktree_isolation")
        root = self.store._dir(key, "worktrees", "shared") if isolated else self.cfg.repo_root
        reviews = []
        work_outputs = []
        work_attempts = {}
        commits = []
        for tid, spec in plan.tasks.items():
            phase = plan.phase_of(tid)
            paths = _outputs(root, spec)
            committed = ""
            if isolated and phase == "work":
                attempt = self.store.latest_attempt(key, tid) or {}
                if attempt.get("status") == "done":
                    work_attempts[tid] = attempt
                    committed = attempt.get("result_head") or ""
                    if committed:
                        commits.append(committed)
            if not paths and not committed and (spec["outputs"] or phase in ("assemble", "review")):
                reason = "assembly_missing" if phase == "assemble" else "outputs_missing"
                self._hold(job, job["tasks"][tid], reason)
                return
            if phase == "review":
                reviews.append(tid)
            elif phase == "work":
                work_outputs.extend(paths)
        job["unreviewed"] = not reviews or not all(
            (self.store.latest_attempt(key, tid) or {}).get("review_passed") for tid in reviews)
        if not reviews and (work_outputs or commits):
            if not isolated:
                self._end(job, "needs_human", "commit_failed")
                return
            try:
                reason = self._commit_outputs(job, plan, root, work_outputs, work_attempts, commits)
            except (ChefError, OSError, RuntimeError):
                reason = "commit_failed"
            if reason:
                self._end(job, "needs_human", reason)
                return
        self._enter_phase(job, "done")

    def _commit_outputs(self, job, plan, root, outputs, attempts, commits):
        """등록된 전용 브랜치의 기존 결과를 확인하고 남은 산출물을 저장한다."""
        key = job["job_id"]
        if not (root / ".git").is_file():
            return "commit_failed"
        tree = worktree.ensure(self.cfg.repo_root, root, f"chef/{key}", cfg=self.cfg)
        if tree != root or tree == self.cfg.repo_root.resolve():
            return "commit_failed"
        changes = worktree.changed_files(tree)
        if any(plan.owner_of(name) is None for name in changes):
            return "write_scope_violation"
        timeout = self.cfg.get("executor.git_timeout_s")
        for sha in commits:
            worktree._git(tree, "merge-base", "--is-ancestor", sha, "HEAD", timeout=timeout)
        if not set(outputs).intersection(tree / name for name in changes):
            if not commits:
                if changes:
                    return "outputs_missing"
                # 이전 버전은 HEAD를 쓰지 않았다. 완료로 검증된 산출물만 확인한다.
                for path in outputs:
                    name = path.relative_to(tree).as_posix()
                    attempt = attempts.get(plan.owner_of(name), {})
                    if name not in attempt.get("changed_files", []):
                        return "outputs_missing"
                    start = attempt.get("start_head")
                    if start:
                        evidence = worktree._git(tree, "diff", "--name-only", "-z", start, "HEAD",
                                                 "--", f":(literal){name}", timeout=timeout)
                    else:
                        evidence = worktree._git(tree, "ls-tree", "-z", "HEAD", "--", name,
                                                 timeout=timeout)
                    if not evidence:
                        return "outputs_missing"
            job["committed_sha"] = worktree._git(tree, "rev-parse", "HEAD", timeout=timeout).strip()
            return ""
        worktree._git(tree, "add", "-A", timeout=timeout)
        if not worktree._git(tree, "diff", "--cached", "--name-only", "-z", timeout=timeout):
            return "outputs_missing"
        worktree._git(tree, "commit", "-m", f"chef({key}): 결과", timeout=timeout)
        job["committed_sha"] = worktree._git(tree, "rev-parse", "HEAD", timeout=timeout).strip()
        return ""

    def _launch(self, job, task, spec):
        key, tid = job["job_id"], task["task_id"]
        # 파일 순번은 재개 때도 증가시켜 latest_attempt가 새 기록을 고르게 한다.
        previous = self.store.latest_attempt(key, tid)
        seq = int(previous["attempt_id"].rsplit("_", 2)[1]) + 1 if previous else 1
        resumed = bool(task.pop("_resuming", False))
        n = task["attempt_no"] if resumed else task["attempt_no"] + 1
        action = job.pop("action_approval", None)
        record = self._persist(job, self.store.save_attempt, key, tid,
                               dict(status="running", attempt_id=new_attempt_id(tid, seq), attempt_no=n,
                                    resumed=resumed, agent=task["agent"],
                                    **({"action_approval_id": action["approval_id"]} if action else {}),
                                    model=task["model"], resume_from=task.get("resume_from")))
        aid = record["attempt_id"]
        task.update(status="running", attempt_no=n, attempt_id=aid)
        req = AttemptRequest(key, tid, aid, task["agent"], task["model"], "", self.cfg.repo_root,
                             min(spec["timeout_s"], self.cfg.get("watchdog.attempt_cap_s")),
                             write=bool(spec["write_scope"]))
        running = _Active(req, watchdog.Signals(started_at=self.clock(), attempt_no=n),
                          watchdog.WatchState(backups_exhausted=not task["backups"]))
        # 대장이 CLI 안에서 고용한 부하가 쓰는 모델을 실행 로그에서 발견하면 바로 알린다.
        req.on_model = lambda model: self._observe_model(running, model)
        self._active[aid] = running
        self._emit(job, "task.started", task, attempt_no=n, resumed=resumed)
        worker = threading.Thread(target=self._run_attempt, args=(running, n), daemon=True)
        self._workers = [w for w in self._workers if w.is_alive()] + [worker]
        worker.start()

    def _prompt(self, job, task, spec):
        packet = self.store.load_checkpoint(task["resume_from"]) if task.get("resume_from") else {}
        assigned = dict(spec, assignee=dict(agent=task["agent"], model=task["model"]))
        instructions = talkroom.consume_instructions(self.store, job["job_id"], task["task_id"])
        return json.dumps(dict(goal=job["plan"]["goal"], task=assigned,
                               forbidden=job["plan"].get("forbidden", []), handoff=packet,
                               instructions=instructions,
                               delegation=dict(
                                   tier=2, leader=task["agent"], team=task["agent"], plan_approved=True,
                                   skills=delegation.skill_paths(),
                                   route_preview=delegation.route_preview_path(),
                                   rules=delegation.rules_for(task["agent"]))), ensure_ascii=False)

    def _run_attempt(self, running, attempt_no):
        """작업 스레드에서 결과 처리에 실패해도 실행 중 상태를 방치하지 않는다."""
        try:
            self._execute(running, attempt_no)
        except _SaveFailed:
            return
        except Exception as exc:
            with self._lock:
                job = self._jobs[running.request.job_id]
                if not self._closed.is_set() and job["status"] in ("running", "assembling", "reviewing"):
                    self._system_error("system.watchdog_error", exc, job["job_id"])
                    try:
                        self._end(job, "needs_human", getattr(exc, "code", "attempt_error"))
                    except _SaveFailed:
                        pass

    def _execute(self, running, attempt_no):
        """외부 실행 전후로 시도 번호를 확인해 늦은 결과의 반영을 막는다."""
        req = running.request
        key, tid, aid = req.job_id, req.task_id, req.attempt_id

        def activity(signal):
            while not self._lock.acquire(timeout=0.05):
                if req.cancel_event.is_set():
                    return
            try:
                if aid in self._active:
                    running.signals.last_output_at = self.clock()
                    running.pending_progress = "file" if signal == "file" else "stdout"
                    self._progress(job, task, running, running.signals.last_output_at)
            finally:
                self._lock.release()

        try:
            dest = self.store._dir(key, "worktrees", "shared")
            req.cwd = worktree.ensure(self.cfg.repo_root, dest, f"chef/{key}", cfg=self.cfg)
            isolated = self.cfg.get("worktree_isolation")
            if isolated:
                timeout = self.cfg.get("executor.git_timeout_s")
                running.start_head = worktree._git(req.cwd, "rev-parse", "HEAD", timeout=timeout).strip()
            else:
                timeout = None
            if isolated or (req.cwd / ".git").exists():
                if not isolated:
                    running.snapshot_options = dict(exclude=self.store.root)
                running.baseline = worktree.snapshot(req.cwd, **running.snapshot_options)
                req.engine_tracks_changes = True
            with self._lock:
                if aid not in self._active:
                    return
                job = self._jobs[key]
                task = job["tasks"][tid]
                spec = self._plan(job).tasks[tid]
                if running.start_head:
                    self._persist(job, self.store.save_attempt, key, tid,
                                  dict(attempt_id=aid, start_head=running.start_head))
                running.snapshot = watchdog.scope_snapshot(req.cwd, spec["write_scope"])
                req.prompt = self._prompt(job, task, spec)
            if req.cancel_event.is_set():
                return
            result = self.executor.run(req, activity)
            running.reported = list(result.changed_files)
            running.signals.quota_hit = result.status == "quota"
        except _SaveFailed:
            raise
        except Exception as exc:
            result = AttemptResult("failed", error=_short(exc))
        finally:
            running.exited.set()
        with self._lock:
            if self._closed.is_set():
                return
            if aid not in self._active:
                self.events.append("attempt.stale", job_id=key, task_id=tid, attempt_id=aid,
                                   attempt_no=attempt_no)
                return
            job = self._jobs[key]
            task = job["tasks"][tid]
            plan = self._plan(job)
            changes = self._changes(running)
            result_head = ""
            if running.start_head:
                head = worktree._git(req.cwd, "rev-parse", "HEAD", timeout=timeout).strip()
                if head != running.start_head:
                    result_head = head
                    committed = worktree._git(req.cwd, "diff", "--no-renames", "--name-only", "-z",
                                               running.start_head, result_head, "--", timeout=timeout)
                    changes = list(dict.fromkeys([*changes, *filter(None, committed.split("\0"))]))
            violations = plan.violations(tid, changes)
            reason = "write_scope_violation" if violations else ""
            details = {}
            review = {}
            if not reason and result.status == "done":
                phase = plan.phase_of(tid)
                paths = _outputs(req.cwd, plan.tasks[tid], changes)
                if phase == "assemble" and not paths:
                    reason = "assembly_missing"
                elif phase == "work" and plan.tasks[tid]["outputs"] and not (paths or result_head):
                    reason = "outputs_missing"
                elif phase == "review":
                    if not paths:
                        reason = "outputs_missing"
                    else:
                        passed, rejection = _review_verdict(result.output, paths)
                        review["review_passed"] = passed
                        if rejection:
                            reason = "review_rejected"
                            details["verdict"] = rejection
                        elif not passed:
                            job["unreviewed"] = True
            if result.status == "done":
                # 로그에서 못 잡은 직원 모델은 대장이 남긴 staff JSON 으로 보충한다.
                for model in delegation.staff_models(result.output):
                    self._observe_model(running, model, source="staff")
            self._active.pop(aid)
            # 실행기의 stdout과 stderr 원문은 시도별 비공개 로그에만 남긴다.
            error = _short(result.error)
            try:
                has_log = bool(result.log_path and Path(result.log_path).stat().st_size)
            except OSError:
                has_log = False
            if error and has_log and result.status in ("failed", "quota"):
                error = "실행 오류가 발생했습니다. 해당 시도의 로그를 확인하세요."
            # 복구 시 완료된 시도는 건너뛰므로 검증이 끝나기 전에는 done을 기록하지 않는다.
            self._persist(job, self.store.save_attempt, key, tid,
                          dict(attempt_id=aid, status="failed" if reason else result.status,
                               has_log=has_log, error=error,
                               changed_files=changes, reason=reason, result_head=result_head, **review))
            # 답변 원문은 이벤트·상태 파일에 복제하지 않고 시도 폴더의 비공개 파일에만 둔다.
            # 화면에는 state()가 가린 요약만 내보낸다.
            excerpt = self._write_output(key, tid, aid, result.output)
            if reason:
                self._hold(job, task, reason, violations, **details)
            elif result.status == "done":
                if review.get("review_passed") is False:
                    self._emit(job, "job.unverified", task)
                task["status"] = "done"
                self._emit(job, "task.done", task)
            elif result.status == "quota":
                action = watchdog.tick(running.watch, running.signals, self.clock(), self.cfg)
                self._advance(job, task, running, action.kind, action.reason, changes)
            elif result.status == "timeout":
                if req.timeout_s >= self.cfg.get("watchdog.attempt_cap_s"):
                    action = "continue_after_cap"
                else:
                    action = "retry" if attempt_no == 1 else "succession"
                self._advance(job, task, running, action, result.status, changes)
            else:
                task["status"] = "failed"
                self._emit(job, "task.failed", task, error=error)
                self._end(job, "failed", result.status)
            self._pump()

    def _write_output(self, job_id, task_id, attempt_id, output):
        """답변 요약을 시도 폴더의 0600 파일로 남기고 가린 짧은 본문을 돌려준다."""
        text = mask_payload(str(output or "").strip())
        if not text:
            return ""
        try:
            path = self.store._safe(self.store._dir(job_id, "attempts", task_id) / f"{attempt_id}.out.txt")
            office_permissions.write_private_atomic(path, text[:4000])
        except (ChefError, OSError):
            return ""
        self._outputs[(job_id, task_id, attempt_id)] = text[:700]
        return self._outputs[(job_id, task_id, attempt_id)]

    def _output_summary(self, job_id, task):
        """완료된 과제의 답변 요약을 읽어 온다(없으면 빈 값)."""
        attempt = (task or {}).get("attempt_id")
        if not attempt:
            return ""
        cache_key = (job_id, task.get("task_id"), attempt)
        if cache_key in self._outputs:
            return self._outputs[cache_key]
        try:
            path = self.store._safe(self.store._dir(job_id, "attempts", task["task_id"]) / f"{attempt}.out.txt")
            text = path.read_text(encoding="utf-8")[:700] if path.is_file() else ""
        except (ChefError, OSError):
            text = ""
        self._outputs[cache_key] = text
        return text

    def _observe_model(self, running, model, source="log"):
        """실행 로그에서 발견한 부하 모델을 과제에 남기고 새 값만 이벤트로 알린다.

        실행 중단은 엔진 잠금을 잡은 채 시도 종료를 기다린다. 관측 콜백이 같은 잠금을
        무한정 기다리면 그 대기가 겹칠 수 있으므로 짧게만 시도하고 버린다.
        """
        if not self._lock.acquire(timeout=0.05):
            return False
        try:
            if self._closed.is_set():
                return False
            req = running.request
            if self._active.get(req.attempt_id) is not running:
                return False
            job = self._jobs.get(req.job_id)
            task = (job or {}).get("tasks", {}).get(req.task_id) if isinstance(job, dict) else None
            if not isinstance(task, dict):
                return False
            seen = task.setdefault("observed_models", [])
            if model in seen or len(seen) >= delegation.MAX_OBSERVED:
                return True
            try:
                self._emit(job, "task.model", task, observed_model=model, observed_source=source)
            except Exception as exc:  # noqa: BLE001 - 관측 실패가 실행을 막으면 안 된다
                # 알림이 실패하면 기록하지 않아 다음 조각에서 다시 시도한다.
                self._system_error("system.tick_error", exc, req.job_id, attempt_id=req.attempt_id)
                return False
            seen.append(model)
            return True
        finally:
            self._lock.release()

    @staticmethod
    def _changes(active):
        """공유 트리의 앞선 결과는 제외하고 이번 시도의 증거만 합친다."""
        changes = list(active.reported)
        if active.baseline is not None:
            changes.extend(worktree.changed_since(active.request.cwd, active.baseline, **active.snapshot_options))
        return list(dict.fromkeys(changes))

    def _hold(self, job, task, reason, violations=(), **details):
        """원본 파일을 유지하고 전체 경로는 상태에, 요약만 크기 제한이 있는 이벤트에 둔다."""
        task.update(status="failed", reason=reason)
        if violations:
            job["violations"] = violations
            details = dict(violations=[_short(p)[:120] for p in violations[:4]],
                           violation_count=len(violations))
        self._emit(job, "task.failed", task, reason=reason, **details)
        self._end(job, "needs_human", reason, **details)

    def _cancel(self, aid):
        active = self._active.get(aid)
        if active:
            # 중단 직전에 이미 범위 밖 파일을 고쳤는지 확인해 둔다 — 재개로 우회하지 못하게.
            self._note_violations(active)
        active = self._active.pop(aid, None)
        if active:
            req = active.request
            req.cancel_event.set()
            if hasattr(self.executor, "stop"):
                self.executor.stop(aid)
            self._persist(self._jobs[req.job_id], self.store.save_attempt, req.job_id, req.task_id,
                          dict(attempt_id=aid, status="interrupted"))
            if active.snapshot is not None:
                stopped = active.exited.wait(self.cfg.get("executor.stop_timeout_s") + 1)
                # 프로세스가 끝난 뒤 한 번 더 본다 — 검사와 종료 사이에 생긴 파일까지 잡는다.
                self._note_violations(active)
                if not stopped:
                    # 종료를 확인하지 못했으면 나무 상태를 믿을 수 없다.
                    job = self._jobs.get(req.job_id)
                    marker = job.get("stopped_from") if isinstance(job, dict) else None
                    if isinstance(marker, dict):
                        marker["violations_unknown"] = True
                return stopped
        return True

    def _note_violations(self, active):
        """시도 중단 시점의 변경을 명세 범위와 대조해 작업에 남긴다(실패해도 중단은 계속).

        대조하지 못했으면 '확인 못 함'을 남겨, 그 상태로 재개해 위반을 덮지 않게 한다.
        """
        job = self._jobs.get(active.request.job_id)
        if not isinstance(job, dict):
            return
        try:
            if active.snapshot is None and active.baseline is None:
                return
            plan = self._plan(job)
            violations = plan.violations(active.request.task_id, self._changes(active))
            if violations:
                job["violations"] = violations
                stopped = job.get("stopped_from")
                if isinstance(stopped, dict):
                    stopped["violations"] = violations
        except (_SaveFailed, ChefError, OSError, ValueError, RuntimeError):
            stopped = job.get("stopped_from")
            if isinstance(stopped, dict):
                stopped["violations_unknown"] = True
            return

    def _advance(self, job, task, active, action, reason, changes=None):
        req = active.request
        plan = self._plan(job)
        spec = plan.tasks[req.task_id]
        if action != "checkpoint" and not self._cancel(req.attempt_id):
            self._hold(job, task, "stop_timeout")
            return
        if changes is None:
            changes = self._changes(active)
            violations = plan.violations(req.task_id, changes)
            if violations:
                if action == "checkpoint":
                    self._cancel(req.attempt_id)
                self._persist(job, self.store.save_attempt, req.job_id, req.task_id,
                              dict(attempt_id=req.attempt_id, status="failed",
                                   reason="write_scope_violation", changed_files=changes))
                self._hold(job, task, "write_scope_violation", violations)
                return
        if action != "checkpoint" and (
                action == "needs_human" or action == "succession" and not task["backups"]
                or task["attempt_no"] >= min(spec["max_attempts"], self.cfg.get("watchdog.max_attempts_per_task"))):
            self._hold(job, task, reason)
            return
        packet = watchdog.handoff_packet(reason, job["plan"], spec, changes, task.get("resume_from"))
        path = self._persist(job, self.store.save_checkpoint, req.job_id, req.task_id, req.attempt_id, packet)
        task["resume_from"] = str(path)
        self._emit(job, "task.checkpoint", task, reason=reason)
        if action == "checkpoint":
            return
        task["status"] = "pending"
        if action == "succession":
            prior = task["agent"]
            task["agent"] = task["backups"].pop(0)
            task["model"] = self._backup_model(task["agent"])
            task.pop("observed_models", None)  # 새 담당자의 관측만 남긴다.
            self._emit(job, "task.handed_off", task, previous_agent=prior, reason=reason)
        else:
            self._emit(job, "task.retry", task, reason=reason)

    def _end(self, job, status, reason, **details):
        key = job["job_id"]
        if key in self._queue:
            self._queue.remove(key)
        tasks = job.get("tasks")
        for task in tasks.values() if isinstance(tasks, dict) else ():
            if isinstance(task, dict) and task.get("status") == "running" and task.get("attempt_id"):
                self._cancel(task["attempt_id"])
                task["status"] = "stopped"
        job.update(status=status, queue_position=0, reason=_short(reason))
        self._emit(job, "job." + status, reason=job["reason"], **details)

    def stop(self, job_id, reason=""):
        """중단 표시를 남긴 뒤 빈 자리를 다음 작업에 넘긴다."""
        with self._lock:
            job = self._get(job_id)
            if job["status"] not in ("done", "failed", "stopped"):
                # 중단 직전 상태·사유를 남긴다 — 재개할 때 막힌 이유를 다시 검사한다.
                job["stopped_from"] = dict(status=job["status"], reason=job.get("reason", ""))
                job["user_stopped"] = True
                self._end(job, "stopped", reason)
                self._pump()
            return self._public(job)

    def resume(self, job_id, *, human=False):
        """미완료 과제만 명세 승인 확인 후 다시 배정한다(사람이 중단한 작업은 사람만)."""
        with self._lock:
            job = self._get(job_id)
            # 중단 여부 검사도 같은 잠금 안에서 해야 중단과 재개가 엮이지 않는다.
            if job.get("user_stopped") and not human:
                raise ChefError("human_required", "사람이 중단한 작업은 PC 사무실이나 뭉치에서만 재개할 수 있습니다.")
            status, reason = job["status"], job.get("reason", "")
            blocked = ("outputs_missing", "assembly_missing", "review_rejected", "commit_failed",
                       "write_scope_violation", "approval_required", "state_corrupt", "restore_failed")
            # 중단이 원래의 막힌 이유를 덮어쓰므로, 중단 직전 사유도 함께 본다.
            prior = (job.get("stopped_from") or {}).get("reason", "")
            prior_blocked = isinstance(prior, str) and prior in blocked
            # 중단 전·중단 중에 이미 잡힌 범위 위반이 있으면 재개하지 않는다.
            noted = job.get("violations") or (job.get("stopped_from") or {}).get("violations")
            unverified = (job.get("stopped_from") or {}).get("violations_unknown")
            # 구버전에서 시스템 중단으로 남긴 작업만 사용자 중단과 구별해 복구한다.
            # 구버전에서 최종 커밋 확인만 막힌 작업은 실행기를 다시 부르지 않는다.
            all_done = all(t["status"] == "done" for t in job.get("tasks", {}).values())
            finish_legacy = status == "needs_human" and reason == "outputs_missing" and all_done
            recoverable = (
                finish_legacy
                or
                status == "needs_human" and reason not in blocked
                or status == "stopped" and reason not in ("rejected", "expired") and not prior_blocked
                or status == "failed" and reason in ("quota", "timeout")
            )
            # 명시적인 재개 요청은 사용자가 방금 중단한 작업도 다시 살린다(부팅 자동 복구는 제외).
            if self._closed.is_set() or not recoverable or noted or unverified:
                raise ChefError("bad_state", "재개할 수 없는 작업입니다.")
            plan = self._plan(job)
            if all_done and not finish_legacy:
                raise ChefError("bad_state", "재개할 과제가 없습니다.")
            candidate = deepcopy(job)
            candidate.pop("action_approval", None)
            for task in candidate["tasks"].values():
                if task["status"] != "done":
                    if task["attempt_no"] and (task["status"] != "pending" or job.get("reason") == "attempts_exhausted"):
                        task["_resuming"] = True
                    task["status"] = "pending"
                    task.pop("reason", None)
            if not finish_legacy and len(self._queue) >= self.cfg.get("queue_max") and not self._available(candidate, plan):
                raise ChefError("queue_full", "대기열에 빈 자리가 없습니다.")
            candidate.update(status="ready", queue_position=0, reason="")
            candidate.pop("user_stopped", None)
            self._jobs[job_id] = candidate
            self._emit(candidate, "job.resumed")
            self._pump()
            return self._public(candidate)

    def tick(self):
        """개별 주기 오류는 기록하고 다음 주기에서 감시를 계속한다."""
        try:
            self._tick()
        except _SaveFailed:
            pass
        except Exception as exc:
            self._system_error("system.watchdog_error", exc)

    @contextmanager
    def _tick_item(self, job_id, attempt_id="", *, enabled=True):
        """한 대상의 예외만 격리하고 같은 작업 또는 시도의 반복 경고를 60초로 묶는다."""
        try:
            yield
        except Exception as exc:
            if not enabled:
                raise
            now = self.clock()
            target = attempt_id or job_id
            if now - self._tick_errors.get(target, float("-inf")) >= 60:
                self._tick_errors = {k: at for k, at in self._tick_errors.items() if now - at < 60}
                self._tick_errors[target] = now
                self._system_error("system.tick_error", exc, job_id, attempt_id=attempt_id)

    def _tick(self):
        """폰 입장 기한과 PC 시도별 무진척 시간을 독립적으로 검사한다."""
        with self._lock:
            if self._closed.is_set():
                return
            for key, job in list(self._jobs.items()):
                with self._tick_item(key):
                    if job["status"] == "phone_ai_wait":
                        self._timeout(job)
                    if job["status"] == "approval_pending" and job.get("approval_id"):
                        try:
                            self._apply_decision(job, self._pending_approval(job).status)
                        except _SaveFailed:
                            raise
                        except (ChefError, OSError):
                            self._end(job, "needs_human", "approval_unavailable")
                            raise
            for aid, active in list(self._active.items()):
                if aid not in self._active:
                    continue
                key = getattr(getattr(active, "request", None), "job_id", "")
                with self._tick_item(key, aid):
                    req = active.request
                    job = self._jobs[req.job_id]
                    task = job["tasks"][req.task_id]
                    try:
                        self._tick_attempt(job, task, active)
                    except _SaveFailed:
                        raise
                    except Exception as exc:
                        if isinstance(exc, (ChefError, OSError)) or aid not in self._active:
                            self._end(job, "needs_human", getattr(exc, "code", "watchdog_error"))
                        raise
            self._pump(during_tick=True)

    def _tick_attempt(self, job, task, active):
        req = active.request
        now = self.clock()
        if active.snapshot is not None:
            files = watchdog.scope_snapshot(req.cwd, self._plan(job).tasks[req.task_id]["write_scope"])
            if files != active.snapshot:
                active.snapshot = files
                active.signals.file_activity_at = now
                active.pending_progress = "file"
        self._progress(job, task, active, now)
        action = watchdog.tick(active.watch, active.signals, now, self.cfg)
        if action.kind in ("notice", "stall_warn"):
            name = "task.notice" if action.kind == "notice" else "task.stalled"
            self._emit(job, name, task, reason=action.reason)
        elif action.kind != "none":
            self._advance(job, task, active, action.kind, action.reason)

    def resume_on_boot(self):
        """재시작 전 실행 중인 과제부터 새 시도로 복구한 뒤 대기 순서를 복원한다."""
        with self._lock:
            if self._active:
                raise ChefError("bad_state", "실행 도중 복구할 수 없습니다.")
            restored = self.store.restore()
            self._jobs = {j["job_id"]: j for j in self.store.list_jobs()}
            self._queue.clear()
            resuming = {j["job_id"] for j in restored["resuming"]}
            queued = []
            for key, job in self._jobs.items():
                try:
                    if self.events.save_failed(key) and job["status"] not in ("needs_human", "stopped", "done", "failed"):
                        self._end(job, "needs_human", "save_failed")
                        continue
                    if job["status"] == "approval_pending" and job.get("approval_id"):
                        self._apply_decision(job, self._pending_approval(job).status)
                    if job["status"] in ("running", "assembling", "reviewing", "resuming"):
                        if key not in resuming:
                            raise ChefError("state_corrupt", "저장된 시도를 복구할 수 없습니다.")
                        self._plan(job)
                        job["status"] = "ready"
                        for tid, task in job["tasks"].items():
                            if tid in job["resume_tasks"] and task["status"] == "running" and task["attempt_no"]:
                                task["_resuming"] = True
                            task["status"] = "pending" if tid in job["resume_tasks"] else "done"
                            if tid in job["resume_from"]:
                                task["resume_from"] = job["resume_from"][tid]
                        self._queue.append(key)
                    elif job["status"] == "queued":
                        self._plan(job)
                        queued.append((int(job.get("queue_position", 0)), key))
                except _SaveFailed:
                    continue
                except (ChefError, OSError, TypeError, ValueError, KeyError):
                    self._end(job, "needs_human", "restore_failed")
            self._queue.extend(key for _, key in sorted(queued))
            self._pump()
            return self.list_jobs()

    def close(self):
        """주기 검사를 종료하고 미완료 상태를 유지한 채 실행기 중단을 요청한다."""
        with self._lock:
            self._closed.set()
            for aid in list(self._active):
                try:
                    self._cancel(aid)
                except _SaveFailed:
                    continue
        self._timer.join(timeout=1)
        deadline = time.monotonic() + 0.5
        for worker in self._workers:
            worker.join(timeout=max(0, deadline - time.monotonic()))
