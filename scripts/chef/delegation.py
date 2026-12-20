"""2단 직원 위임(어벤저스) — 대장 프롬프트 규칙과 고용한 직원 모델 추출."""

import json
import re
from pathlib import Path

LEADERS = ("codex", "claude", "gemini", "grok")
MAX_OBSERVED = 8
SKILL_PATHS = ("avengers/SKILL.md", "astra-playbook/SKILL.md", "claudex-route/SKILL.md",
               "fable-playbook/SKILL.md")
ROUTE_PREVIEW = "avengers/scripts/av_route_preview.py"
_MODEL_ID = r"[A-Za-z0-9][A-Za-z0-9._:/+-]{2,60}"
_NOT_MODEL = {"model", "models", "default", "none", "null", "true", "false", "high", "low", "max",
              "unknown", "auto"}
_SCAN_LIMIT = 200_000


def skills_root() -> str:
    """PC 공용 스킬 원본 폴더."""
    return (Path.home() / ".agents" / "skills").as_posix()


def skill_paths() -> list[str]:
    """대장이 먼저 읽을 공용 스킬 파일 경로."""
    root = skills_root()
    return [f"{root}/{rel}" for rel in SKILL_PATHS]


def route_preview_path() -> str:
    """모델·강도 미리보기 스크립트 경로."""
    return f"{skills_root()}/{ROUTE_PREVIEW}"


def rules_for(leader: str, *, single_command: bool = False) -> str:
    """2단 대장 프롬프트에 넣는 위임 규칙 전문.

    single_command=True 는 총괄셰프 작업표(plan) 없이 들어오는 단건 지시(/exec)용이다.
    작업표 승인 문구 대신 '단순 1회 조회는 직접, 수정·구현·반복은 위임' 단서를 넣는다.
    기본값(False)의 출력은 기존과 글자 하나까지 같다(하위호환 100%).
    """
    skills = "\n".join(f"  - {path}" for path in skill_paths())
    approved = ("이 단건 지시(/exec)는 사용자가 이미 실행 위임했다. 직원 고용·배정 때문에 "
                "추가 승인을 기다리지 말고 바로 진행한다.") if single_command else (
        "이 작업표(plan)는 사용자가 이미 승인했다. 직원 고용·배정 때문에 추가 승인을 기다리지 말고 바로 진행한다.")
    scope = ("대장은 이 작업에서 맡은 작업 폴더 안 파일만 쓰고, 범위 밖 파일은 읽기만 한다"
             "(다른 팀 파일·산출물 불가침).") if single_command else (
        "대장은 이 작업의 write_scope 안 파일만 쓴다. 범위 밖 파일은 읽기만 한다(다른 팀 파일·산출물 불가침).")
    lines = [
        f"너는 [{leader}] 팀의 대장(그 회사 최상위 모델)이다.",
        approved,
        "PC 공용 스킬을 먼저 읽어라(있는 파일만, 없으면 없다고 보고):",
        skills,
        f'필요하면 python -B -X utf8 {route_preview_path()} --brief "<비밀없는 업무 한 단위>" --phase write '
        "로 모델·강도를 미리 본다(미리보기는 호출도 승인도 아니다).",
        "핵심 설계·판단·최종 검수·통합은 대장인 네가 직접 한다.",
    ]
    if single_command:
        lines.append("단순 1회 조회·답변(읽기 전용·파일 수정 금지 등)이면 대장인 네가 바로 답하고, "
                     "파일 수정·구현·반복 작업이 포함되면 반드시 하위 모델 직원에게 단일 책임으로 위임하라.")
    lines += [
        "단위 구현·반복 작업·단순 정리는 같은 회사(네 CLI)의 적정 하위 모델 직원(서브에이전트)에게 단독 책임으로 맡긴다. "
        "직원마다 맡을 일·모델 ID·추론 강도를 정해 지시하라. 무조건 한 단계 아래로 고정하지 말고 업무 난도·위험도에 맞춘다"
        "(avengers adaptive: 설계·고위험·최종 판정 = high, 승인된 구현 = balanced, 좁고 명확히 단순·저위험 = fast).",
        "단독 책임(꼬임 방지): 한 업무·산출물을 두 직원에게 중복 배정하거나 공동으로 수정하지 않는다. "
        "각 직원의 쓰기 범위(write_scope)가 서로·대장과 겹치지 않게 나누고, 직원은 맡은 범위 끝까지 책임진다.",
        scope,
        ("마지막 답변에 실제로 고용한 직원이 있으면 아래 JSON 한 블록으로 남긴다"
         "(직원을 고용하지 않았으면 이 블록을 생략한다): "
         if single_command else "마지막 답변에 실제로 고용한 직원을 아래 JSON 한 블록으로 남긴다: ")
        + '{"staff":[{"role":"역할","model":"실제 모델 ID","effort":"high|balanced|fast",'
        '"write_scope":["경로"],"result":"한 줄 결과"}]}',
    ]
    return "\n".join(lines)


def staff_models(output: str) -> list[str]:
    """최종 답변에 섞인 {"staff":[...]} 블록들에서 유효한 모델 ID만 순서대로 모은다."""
    if not isinstance(output, str):
        return []
    text = output[-_SCAN_LIMIT:]
    decoder = json.JSONDecoder()
    found = []
    start = text.find("{")
    while start >= 0:
        try:
            value, _ = decoder.raw_decode(text, start)
        except (ValueError, RecursionError):
            value = None
        staff =value.get("staff") if isinstance(value, dict) else None
        for item in staff if isinstance(staff, list) else ():
            model = item.get("model") if isinstance(item, dict) else None
            if (isinstance(model, str) and re.fullmatch(_MODEL_ID, model)
                    and model.casefold() not in _NOT_MODEL and model not in found):
                found.append(model)
        start = text.find("{", start + 1)
    return found
