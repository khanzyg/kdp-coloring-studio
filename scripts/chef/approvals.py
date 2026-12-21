"""PC와 폰이 공유하는 승인 기록과 중복 요청 처리."""

import hashlib
import office_approvals
import math
import re
import secrets
import threading
import time
from datetime import datetime
from dataclasses import asdict, dataclass, field
from pathlib import PureWindowsPath

from . import ChefError
from .config import DELEGABLE, MANUAL_ONLY
from .redact import mask_payload
from .store import _check_id, _json, _read

AUTO_ACTIONS = {"read", "draft", "local_write"}
APPROVE_ACTIONS = frozenset(MANUAL_ONLY)
# 원클릭 출동 문장에서 위험 행위를 찾는 표 — 위에서부터 먼저 맞는 행위를 쓴다.
# 자동 승인 대상(local_write)이 아닌 행위는 명세 승인 뒤에 행위 승인을 한 번 더 받는다.
_ACTION_HINTS = tuple((action, re.compile(pattern, re.I)) for action, pattern in (
    ("payment", r"결제|구매|주문|충전|송금|이체|payment|checkout|purchase|"
                r"transfer\s+(?:the\s+)?(?:money|funds)|(?<![a-z])pay(?![a-z])"),
    ("delete", r"삭제|지워|지우|제거|비우|remove|delete|(?<![a-z])rm\s+-|del\s+/[fsq]"),
    ("account_change", r"계정|비밀번호|패스워드|권한|로그인\s*정보|account[_ -]change|account|password|credential"),
    ("publish", r"발행|출판|게시|게시물|포스팅|올려|올리기|올릴|올린|업로드|배포|푸시|푸쉬|upload|publish|deploy|release|"
                r"(?<![a-z])post(?![a-z])|(?<![a-z])push(?![a-z])"),
    ("send", r"보내|보낼|외부\s*전송|전송|메일|이메일|문자|카톡|쪽지|알림톡|(?<![a-z])send|email|e-mail|(?<![a-z])dm(?![a-z])"),
    ("external_share", r"external[_ -]share|외부\s*공유|공유\s*링크|공개\s*링크|외부에\s*공개|share\s*link"),
    ("paid_ai", r"유료\s*(?:api|ai|모델|크레딧|서비스|도구|플랜)|크레딧\s*충전|과금|구독\s*결제|"
                r"paid\s*(?:api|ai|model|credit|plan)"),
))
_ROLES = {"assemble": "worker", "judge": "chef", "final_review": "external_ai"}
_DECISIONS = {"grant": "granted", "granted": "granted", "approve": "granted",
              "reject": "rejected", "rejected": "rejected"}
# 같은 서버에서 서로 다른 게이트와 톡방 인스턴스도 읽기·판정·저장을 직렬화한다.
_LOCK = threading.RLock()


def _allowed_steps(cfg):
    """설정이 바뀌더라도 고정 허용 범위를 넓히지 않는다."""
    configured = cfg.get("approval.delegable", DELEGABLE)
    manual = cfg.get("approval.manual_only", MANUAL_ONLY)
    return [step for step in DELEGABLE if step in configured and step not in manual]


def delegated_steps(payload, cfg):
    """작업 생성 때만 전체 위임 기본값을 적용한다. 명시한 빈 목록은 위임하지 않는다."""
    enabled = payload.get("auto_approve", "auto_approve_steps" in payload)
    allowed = _allowed_steps(cfg)
    steps = payload.get("auto_approve_steps", allowed)
    if (type(enabled) is not bool or not isinstance(steps, list)
            or any(not isinstance(step, str) or step not in allowed for step in steps)):
        raise ChefError("bad_auto_approve", "자동 승인 여부와 위임 가능한 단계 목록을 확인하세요.")
    return list(dict.fromkeys(steps)) if enabled else []


def job_delegation(job, cfg):
    """기존 작업은 명시적으로 저장한 범위와 현재 정책이 모두 허용해야 한다."""
    steps = job.get("auto_approve_steps")
    if job.get("auto_approve") is not True or not isinstance(steps, list):
        return []
    allowed = _allowed_steps(cfg)
    return [step for step in steps if step in allowed]


def action_requires_approval(action_type):
    """자동 허용 목록 밖의 모든 행위를 보류한다."""
    return action_type not in AUTO_ACTIONS


# '올려'처럼 발행·조정 두 뜻이 있는 말은 조정 쪽 표현을 먼저 지운다.
_BENIGN = re.compile(
    r"(?:해상도|해상|화질|크기|음량|볼륨|폰트|폰트\s*크기|수치|점수|단계|레벨|온도|속도|밝기|명암|"
    r"우선순위)\s*(?:를|을|가|이|좀|조금|더|많이|약간)?\s*(?:올려|높여|키워)"
    r"(?:\s*(?:줘|줄래|주세요|라|면|고|서|야|어|여|게|기|자))?", re.I)


def classify_action(prompt):
    """한 문장 지시에서 수동 승인이 필요한 행위를 찾고 없으면 local_write 로 둔다."""
    text = prompt if isinstance(prompt, str) else ""
    text = _BENIGN.sub(" ", text)
    for action, pattern in _ACTION_HINTS:
        if pattern.search(text):
            return action
    return "local_write"


def skill_write_requires_approval(path, mode):
    """공용 스킬 폴더 아래의 새 파일 작성만 자동 허용한다."""
    parts = PureWindowsPath(str(path).casefold()).parts
    return mode != "create" or ".." in parts or not any(
        parts[i:i + 2] == (".agents", "skills") for i in range(len(parts) - 2)
    )


def role_of(stage):
    """제작·판정·최종 검토의 고정 역할을 조회한다."""
    if stage not in _ROLES:
        raise ChefError("unknown_stage", "작업 단계를 확인하세요.")
    return _ROLES[stage]


def _digest(value):
    """원문을 중복 저장하지 않고 재전송 여부를 비교한다."""
    return hashlib.sha256(_json(value).encode("utf-8")).hexdigest()


class Idempotency:
    """기능별로 최근 요청의 지문과 최초 결과를 저장한다."""

    def __init__(self, store, namespace, keep):
        """보존 개수와 서버 내부 저장 위치를 고정한다."""
        _check_id(namespace, r"[\w-]+")
        self.store = store
        self.path = store._safe(store.root / f"idempotency-{namespace}.json")
        self.keep = keep

    def run(self, scope, key, payload, fn):
        """같은 키와 본문은 이전 결과를 반환하고 본문 변경은 거부한다."""
        with _LOCK:
            if key is None:
                return fn()
            record_id = _digest([scope, key])
            fingerprint = _digest(payload)
            records = _read(self.path)["entries"] if self.path.exists() else []
            for item in records:
                if item["id"] == record_id:
                    if item["fingerprint"] != fingerprint:
                        raise ChefError("idempotency_conflict", "같은 요청 키로 다른 내용을 보낼 수 없습니다.")
                    return dict(item["result"], replayed=True)
            result = fn()
            records.append(dict(id=record_id, fingerprint=fingerprint, result=result))
            self.store._write(self.path, _json({"entries": records[-self.keep:]}))
            return result


@dataclass
class Approval:
    """승인 대상과 최초 결정의 근거를 함께 보관한다."""

    approval_id: str
    job_id: str
    kind: str
    summary: str
    detail: str
    risk: str
    created_at: float
    expires_at: float
    idempotency_key: str | None = None
    status: str = "pending"
    decided_at: float | None = None
    decided_by: str = ""
    channel: str = ""
    payload: dict = field(default_factory=dict)
    replayed: bool = False
    tasks: list = field(default_factory=list)
    spec_sha256: str = ""
    ledger_bound: bool = False


def _task_summary(tasks):
    """승인 화면에서 필요한 항목만 복사한다. 입력 지시나 임의의 추가 필드는 제외한다."""
    return mask_payload([
        dict(task_id=t["task_id"], title=t["title"], write_scope=t["write_scope"],
             assignee={k: t["assignee"][k] for k in ("agent", "model")})
        for t in tasks
    ])


class ApprovalGate:
    """하나의 요청에 최초 결정만 허용하고 만료와 판정 이벤트를 기록한다."""

    def __init__(self, store, events, cfg, clock=None, *, approval_db=None, unified=False):
        """시계와 공용 기록 저장소를 연결한다."""
        self.store, self.events, self.cfg = store, events, cfg
        self.clock = clock or time.time
        self.approval_db, self.unified = approval_db, unified
        self.folder = store._safe(store.root / "approvals")
        self.keys = Idempotency(store, "approvals", cfg.get("approval.idempotency_keep"))

    def _register(self, record):
        job = self.store.load_job(record.job_id)
        caller = (job.get("meta") or {}).get("approval_caller", "unknown")
        task_id = record.payload.get("task_id", "")
        scope = record.payload.get("action_type") or record.kind
        try:
            if self.approval_db is None:
                raise office_approvals.ApprovalError("ledger_unavailable")
            return office_approvals.register_request(
                self.approval_db, mode="bridge", caller=caller,
                summary=" ".join(record.summary.split())[:240] or record.kind,
                scope=scope, target=record.job_id, task_id=task_id,
                dispatch_id=record.approval_id, approval_id=record.approval_id,
                bridge_id=record.approval_id, created_at=record.created_at,
                expires_at=record.expires_at,
                content={"detail": record.detail, "payload": record.payload, "tasks": record.tasks,
                         "summary": record.summary, "risk": record.risk, "spec": record.spec_sha256})
        except office_approvals.ApprovalError as exc:
            raise ChefError("ledger_unavailable", "승인 원장을 확인할 수 없습니다.") from exc

    def _existing(self, approval_id):
        try:
            return office_approvals.find_dispatch(self.approval_db, "bridge", approval_id)
        except office_approvals.ApprovalError as exc:
            raise ChefError("ledger_unavailable", "승인 원장을 확인할 수 없습니다.") from exc

    def sync_pending(self):
        """Import only outstanding requests, leaving all historical grants intact."""
        for path in self.folder.glob("apr_*.json"):
            record = Approval(**_read(path))
            if record.status == "pending" and self.clock() < record.expires_at:
                self._register(record)

    def cancel_pending(self, job_id):
        for record in self.list_for_job(job_id):
            if record.status == "pending":
                item = self._register(record)
                office_approvals.cancel(self.approval_db, item["id"], reason="job_stopped")

    def _path(self, approval_id):
        """승인 파일 이름으로 단일 식별자만 받는다."""
        _check_id(approval_id, r"apr_[a-f0-9]{12}")
        return self.store._safe(self.folder / f"{approval_id}.json")

    def _save(self, record):
        """승인 본문과 요청 키는 이벤트에 복제하지 않는다."""
        self.store._write(self._path(record.approval_id), _json(asdict(record)))
        auto = record.channel == "auto"
        event = "approval.auto_granted" if auto else "approval." + record.status
        actor = "auto" if auto else ("user" if record.decided_by else "system")
        delegation = {key: record.payload[key] for key in ("delegated_by", "delegated_steps")} if auto else {}
        self.events.append(event, job_id=record.job_id, actor=actor, **delegation,
                           approval_id=record.approval_id, status=record.status,
                           kind=record.kind, summary=record.summary[:250],
                           channel=record.channel, decided_by=record.decided_by)

    def request(self, job_id, kind, summary, detail="", risk="normal", idempotency_key=None,
                ttl_s=None, *, tasks=None, payload=None):
        """승인 요청을 등록하고 재전송 때도 같은 승인 번호의 최신 상태를 반환한다."""
        ttl = self.cfg.get("approval.ttl_s") if ttl_s is None else ttl_s
        if not all(isinstance(v, str) and v.strip() for v in (job_id, kind, summary, risk)) or not isinstance(detail, str):
            raise ChefError("bad_approval", "승인 종류와 요청 내용을 확인하세요.")
        if type(ttl) not in (int, float) or not math.isfinite(ttl) or ttl < 0:
            raise ChefError("bad_approval", "승인 유효 시간을 확인하세요.")

        reserved = {"decision_key", "delegated_by", "delegated_steps"}
        if payload is not None and (not isinstance(payload, dict) or reserved.intersection(payload)):
            raise ChefError("bad_approval", "승인 요청의 상세 내용을 확인하세요.")
        shown = _task_summary(tasks) if tasks is not None else []
        digest = detail if kind == "step1_spec" and re.fullmatch("[0-9a-f]{64}", detail) else ""

        def create():
            now = round(self.clock(), 6) if self.unified else self.clock()
            approval_id = "apr_" + (_digest([job_id, inputs])[:12] if self.unified else secrets.token_hex(6))
            if self.unified:
                existing = self._existing(approval_id)
                if existing:
                    now = datetime.fromisoformat(existing["created_at"]).timestamp()
            record = Approval(approval_id, job_id, kind, mask_payload(summary),
                              detail, mask_payload(risk), now, now + ttl, idempotency_key,
                              payload=mask_payload(payload) if payload is not None else {},
                              tasks=shown, spec_sha256=digest, ledger_bound=self.unified)
            # 요청 본문이 위임 권한을 부여할 수 없도록 해당 작업의 저장 기록만 읽는다.
            step = record.payload.get("action_type") if kind == "task_action" else kind
            if not self.unified and step in DELEGABLE and ttl > 0:
                steps = job_delegation(self.store.load_job(job_id), self.cfg)
                if step in steps:
                    record.status, record.decided_at = "granted", now
                    record.decided_by = record.channel = "auto"
                    record.payload.update(delegated_by="user", delegated_steps=steps)
            if self.unified:
                self._register(record)
            self._save(record)
            return {"approval_id": record.approval_id}

        inputs = [kind, summary, detail, risk, ttl_s]
        if tasks is not None:
            inputs.append(shown)
        if payload is not None:
            inputs.append({"payload": payload})
        result = self.keys.run(job_id, idempotency_key, inputs, create)
        record = self.get(result["approval_id"])
        record.replayed = result.get("replayed", False)
        return record

    def get(self, approval_id):
        """저장된 승인 하나를 읽고 만료 시 한 번만 상태를 전환한다."""
        with _LOCK:
            path = self._path(approval_id)
            if not path.is_file():
                raise ChefError("approval_not_found", "승인 요청을 찾을 수 없습니다.")
            record = Approval(**_read(path))
            if self.unified:
                item = self._existing(record.approval_id)
                if record.ledger_bound and not item:
                    raise ChefError("ledger_unavailable", "승인 기록을 확인할 수 없습니다.")
                if item:
                    # Merely reading an approved row must never start a Chef job.
                    # Only a separate trusted consumer may spend the execution right.
                    record.status = {"cancelled": "rejected", "denied": "rejected",
                                     "expired": "expired"}.get(item["status"], "pending")
                    return record
            if record.status == "pending" and self.clock() >= record.expires_at:
                record.status = "expired"
                record.decided_at = record.expires_at
                self._save(record)
            return record

    def list_for_job(self, job_id):
        """해당 작업의 승인 이력을 생성 순으로 반환한다."""
        with _LOCK:
            records = (self.get(path.stem) for path in self.folder.glob("apr_*.json"))
            return sorted((a for a in records if a.job_id == job_id), key=lambda a: a.created_at)

    def pending(self, job_id):
        """현재 결정 가능한 승인만 반환한다."""
        return [a for a in self.list_for_job(job_id) if a.status == "pending"]

    def decide(self, approval_id, decision, actor, channel, idempotency_key=None):
        """최초 결정을 저장하고 같은 결정과 키를 재전송하면 원래 판정을 돌려준다."""
        if self.unified:
            raise ChefError("human_required", "용민의 인증이 필요합니다.")
        if (channel not in ("pc", "phone") or not isinstance(decision, str) or decision not in _DECISIONS
                or not isinstance(actor, str) or not actor.strip() or len(actor) > 100):
            raise ChefError("bad_decision", "결정 종류와 결정자, 채널을 확인하세요.")
        with _LOCK:
            record = self.get(approval_id)
            status = _DECISIONS[decision]
            if record.status != "pending":
                if (record.status == status and idempotency_key is not None
                        and record.payload.get("decision_key") == _digest(idempotency_key)):
                    record.replayed = True
                else:
                    expired = record.status == "expired"
                    error = ChefError("approval.expired" if expired else "already_decided",
                                      f"승인 요청이 이미 처리되었습니다 ({record.status}).")
                    error.current = mask_payload(asdict(record))
                    error.status = record.status
                    raise error
            else:
                record.status, record.decided_at = status, self.clock()
                record.decided_by, record.channel = mask_payload(actor), channel
                if idempotency_key is not None:
                    record.payload["decision_key"] = _digest(idempotency_key)
                self._save(record)
            return mask_payload(asdict(record))
