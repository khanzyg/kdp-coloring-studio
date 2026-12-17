"""단일 요청에 대한 4대장 전략 제안과 실행 프롬프트를 생성한다."""

import json
import threading
import time
import uuid

import local_council

from . import ChefError
from .executor import AttemptRequest, SubprocessExecutor
from .redact import mask_payload


AGENTS = ("codex", "claude", "gemini", "grok")
_PROPOSAL_SLOTS = threading.BoundedSemaphore(2)
_TICKETS = {}
_TICKET_KEEP = 8
_TICKET_TTL_S = 900.0
_TICKET_LOCK = threading.Lock()
_FIELDS = ("method", "reason", "alternative", "risk", "cost", "time", "agent", "skill", "prompt")
_SCHEMA = (
    '{"method":"","reason":"1줄","alternative":"","risk":"","cost":"",'
    '"time":"","agent":"codex|claude|gemini|grok","skill":"","prompt":"완성 프롬프트"}'
)


def _build_prompt(text: str) -> str:
    """JSON 객체 하나만 응답하도록 한국어 프롬프트를 구성한다."""
    return (
        "아래 JSON 객체 하나만 출력. 설명·코드펜스 금지.\n"
        f"스키마: {_SCHEMA}\n"
        "추천 agent는 그 일에 가장 강한 4대장 중 하나. "
        "prompt는 그 agent에게 바로 보낼 실제 지시문(존댓말 금지, 명령형).\n\n"
        f"요청:\n{text}"
    )


def _fallback(text: str, agent: str) -> dict:
    """모델 응답을 해석할 수 없을 때 원문을 보존한 기본 제안을 돌려준다."""
    return {
        "method": text[:120],
        "reason": "모델 응답을 해석하지 못했습니다.",
        "alternative": "",
        "risk": "",
        "cost": "",
        "time": "",
        "agent": agent,
        "skill": "",
        "prompt": text,
        "degraded": True,
    }


def _extract_json(raw: str):
    """원본이 순수 JSON이면 그대로, 아니면 첫 중괄호부터 마지막 중괄호까지 파싱한다."""
    stripped = raw.strip()
    if stripped:
        try:
            return json.loads(stripped)
        except ValueError:
            pass
    start = raw.find("{")
    end = raw.rfind("}")
    if start < 0 or end <= start:
        return None
    try:
        return json.loads(raw[start : end + 1])
    except ValueError:
        return None


def _parse_proposal(raw: str, text: str, agent: str) -> dict:
    """추출한 JSON 객체를 9개 문자열 필드와 degraded 플래그로 정규화한다."""
    parsed = _extract_json(raw)
    if not isinstance(parsed, dict):
        return _fallback(text, agent)
    proposal = {}
    for key in _FIELDS:
        val = parsed.get(key)
        proposal[key] = "" if val is None else (val if isinstance(val, str) else str(val))
    if proposal["agent"] not in AGENTS:
        proposal["agent"] = agent
    proposal["degraded"] = False
    return proposal


def _read_only_capable(agent) -> bool:
    """읽기 전용이 보장되는 실행기인지 — ACP 전용이면 전용 읽기전용 실행이 있어야 한다."""
    base = local_council.CLI_PRESETS.get(agent) or {}
    if not base:
        return False
    if base.get("protocol") != local_council.ACP_STDIO:
        return True
    read_only = base.get("read_only")
    return isinstance(read_only, dict) and bool(read_only.get("cmd"))


def _resolve_agent(cfg, agent):
    """읽기 전용을 못 하는 대장을 고르면 다음 대장으로 투명하게 대체한다."""
    if agent is None:
        order = cfg.get("default_agent_order") or []
        agent = order[0] if order else "codex"
    if not isinstance(agent, str) or agent not in AGENTS:
        raise ChefError("bad_agent", "지원하지 않는 에이전트입니다.")
    if _read_only_capable(agent):
        return agent, ""
    for alt in [*(cfg.get("default_agent_order") or []), *AGENTS]:
        if alt != agent and alt in AGENTS and _read_only_capable(alt):
            return alt, f"{agent} 는 읽기 전용 실행을 지원하지 않아 {alt} 가 대신 분석했습니다."
    raise ChefError("read_only_unsupported", "읽기 전용 전량 제안을 실행할 수 있는 대장이 없습니다.")


def propose(cfg, text, agent=None, timeout_s=75.0, cancel_event=None) -> dict:
    """지정 에이전트 1회 읽기 전용 호출로 전략 제안을 생성한다."""
    if not _PROPOSAL_SLOTS.acquire(blocking=False):
        raise ChefError("busy", "전략 제안 두 건이 진행 중입니다. 잠시 후 다시 시도해 주세요.")
    try:
        return _propose(cfg, text, agent, timeout_s, cancel_event)
    finally:
        _PROPOSAL_SLOTS.release()


def _drop_old_locked(now):
    """끝난 지 오래된 티켓을 지우고 최근 것만 남긴다."""
    for key in [k for k, v in _TICKETS.items() if now - v.get("at", now) > _TICKET_TTL_S]:
        _TICKETS.pop(key, None)
    while len(_TICKETS) > _TICKET_KEEP:
        oldest = min(_TICKETS, key=lambda k: _TICKETS[k].get("at", 0))
        if _TICKETS[oldest].get("state") == "running":
            break
        _TICKETS.pop(oldest, None)


def start(cfg, text, agent=None, timeout_s=75.0) -> str:
    """백그라운드에서 제안을 만들고 바로 티켓 번호를 돌려준다(인앱 비동기 호출)."""
    if not _PROPOSAL_SLOTS.acquire(blocking=False):
        raise ChefError("busy", "전략 제안 두 건이 진행 중입니다. 잠시 후 다시 시도해 주세요.")
    cancel = threading.Event()
    ticket = "qpt_" + uuid.uuid4().hex[:12]
    entry = dict(state="running", at=time.time(), cancel=cancel)
    with _TICKET_LOCK:
        _drop_old_locked(entry["at"])
        _TICKETS[ticket] = entry

    def work():
        """습득 실패도 티켓 상태로 남겨 화면이 오류를 표시하게 한다."""
        outcome = dict(state="error", code="internal_error", message="전략 제안을 처리하지 못했습니다.")
        try:
            result = _propose(cfg, text, agent, timeout_s, cancel)
            outcome = dict(state="proposal", **result)
        except ChefError as exc:
            outcome = (dict(state="canceled", code="", message="") if exc.code == "canceled"
                       else dict(state="error", code=exc.code, message=exc.message))
        except Exception:  # noqa: BLE001 - 어떤 실패든 티켓으로 알린다
            pass
        finally:
            with _TICKET_LOCK:
                # 취소가 먼저 기록됐으면 늦게 끝난 결과로 덮어쓰지 않는다.
                if entry.get("state") == "running":
                    entry.update(outcome)
                entry["at"] = time.time()
                entry.pop("cancel", None)
            _PROPOSAL_SLOTS.release()

    try:
        threading.Thread(target=work, daemon=True).start()
    except Exception:  # noqa: BLE001 - 스레드를 못 열면 슬롯을 즉시 돌려준다
        with _TICKET_LOCK:
            _TICKETS.pop(ticket, None)
        _PROPOSAL_SLOTS.release()
        raise ChefError("internal_error", "전략 제안을 시작하지 못했습니다.") from None
    return ticket


def ticket_status(ticket) -> dict:
    """티켓의 진행 상태와 결과를 돌려준다(가림 처리된 사본)."""
    with _TICKET_LOCK:
        entry = _TICKETS.get(ticket)
        if entry is None:
            raise ChefError("not_found", "전략 제안 티켓을 찾지 못했습니다.")
        if entry.get("state") != "running" and time.time() - entry.get("at", 0) > _TICKET_TTL_S:
            _TICKETS.pop(ticket, None)
            raise ChefError("not_found", "전략 제안 티켓이 만료되었습니다.")
        result = {k: v for k, v in entry.items()
                  if k in ("state", "proposal", "source", "elapsed_s", "code", "message", "note")}
    return mask_payload(result)


def cancel(ticket) -> dict:
    """진행 중인 제안의 실행을 중단하고 취소 상태로 표시한다."""
    with _TICKET_LOCK:
        entry = _TICKETS.get(ticket)
        if entry is None:
            raise ChefError("not_found", "전략 제안 티켓을 찾지 못했습니다.")
        event = entry.get("cancel")
        if event is not None and entry.get("state") == "running":
            event.set()
            entry.update(state="canceled", at=time.time())
        return dict(state=entry.get("state"))


def _propose(cfg, text, agent, timeout_s, cancel_event=None) -> dict:
    agent, note = _resolve_agent(cfg, agent)
    base = local_council.CLI_PRESETS.get(agent) or {}
    if base.get("protocol") == local_council.ACP_STDIO and _read_only_capable(agent):
        # ACP 대장의 읽기 전용 실행은 첫 호출에서 훅·스킬 스캔으로 느리다(PC 실측 56초).
        timeout_s = max(float(timeout_s), 150.0)
    model = ((cfg.get("agents") or {}).get(agent) or {}).get("model") or ""
    if not model:
        model = str(local_council.TOP_MODEL_IDS.get(agent) or "")
    started = time.monotonic()
    req = AttemptRequest(
        job_id="quickplan",
        task_id="proposal",
        attempt_id=uuid.uuid4().hex,
        agent=agent,
        model=model,
        prompt=_build_prompt(text),
        cwd=cfg.repo_root,
        timeout_s=timeout_s,
        write=False,
        cancel_event=cancel_event or threading.Event(),
    )
    result = SubprocessExecutor(cfg.state_root()).run(req, lambda _sig: None)
    if result.status == "canceled":
        raise ChefError("canceled", "취소된 전략 제안입니다.")
    if result.status == "timeout":
        raise ChefError("timeout", "전략 제안 시간이 초과되었습니다.")
    if result.status == "quota":
        raise ChefError("quota", "모델 사용 한도에 도달했습니다.")
    if result.status != "done":
        raise ChefError("agent_failed", "에이전트 실행에 실패했습니다.")
    proposal = _parse_proposal(result.output or "", text, agent)
    return dict(
        proposal=proposal,
        elapsed_s=round(time.monotonic() - started, 1),
        source="agent:" + agent,
        note=note,
    )
