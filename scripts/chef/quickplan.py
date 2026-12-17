"""단일 요청에 대한 4대장 전략 제안과 실행 프롬프트를 생성한다."""

import json
import threading
import time
import uuid

from . import ChefError
from .executor import AttemptRequest, SubprocessExecutor


AGENTS = ("codex", "claude", "gemini", "grok")
_PROPOSAL_SLOTS = threading.BoundedSemaphore(2)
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


def propose(cfg, text, agent=None, timeout_s=75.0) -> dict:
    """지정 에이전트 1회 읽기 전용 호출로 전략 제안을 생성한다."""
    if not _PROPOSAL_SLOTS.acquire(blocking=False):
        raise ChefError("busy", "전략 제안 두 건이 진행 중입니다. 잠시 후 다시 시도해 주세요.")
    try:
        return _propose(cfg, text, agent, timeout_s)
    finally:
        _PROPOSAL_SLOTS.release()


def _propose(cfg, text, agent, timeout_s) -> dict:
    if agent is None:
        order = cfg.get("default_agent_order") or []
        agent = order[0] if order else "codex"
    if not isinstance(agent, str) or agent not in AGENTS:
        raise ChefError("bad_agent", "지원하지 않는 에이전트입니다.")
    model = ((cfg.get("agents") or {}).get(agent) or {}).get("model") or ""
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
    )
    result = SubprocessExecutor(cfg.state_root()).run(req, lambda _sig: None)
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
    )
