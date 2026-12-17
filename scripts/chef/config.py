"""셰프 공통 설정을 저장소별 파일과 환경변수로 덮어쓴다."""

import json
import os
import warnings
from copy import deepcopy
from pathlib import Path

from . import ChefError


# 로컬 설정으로도 이 일곱 행위를 위임하거나 새 위임 대상을 추가할 수 없다.
MANUAL_ONLY = ("payment", "delete", "account_change", "external_share", "publish", "send", "paid_ai")
DELEGABLE = ("step1_spec", "local_write", "draft", "read")

_DEFAULTS = {
    "enabled": True,
    "state_dir": "_work/chef",
    "projects_roots": [".."],
    "hidden_projects": [],
    "default_agent_order": ["codex", "claude", "gemini", "grok"],
    "agents": {},
    "queue_max": 50,
    "max_parallel": 3,
    "executor": {"git_timeout_s": 5, "stop_timeout_s": 3},
    "watchdog": {
        "poll_seconds": 5,
        "notice_after_s": 120,
        "stall_after_s": 180,
        "recheck_s": 45,
        "checkpoint_after_s": 840,
        "attempt_cap_s": 900,
        "max_attempts_per_task": 3,
    },
    "phone_ai": {"invite_timeout_s": 90, "options": ["none", "mungchi", "molkang", "both"]},
    "approval": {
        "ttl_s": 86400, "idempotency_keep": 500,
        "manual_only": list(MANUAL_ONLY), "delegable": list(DELEGABLE),
    },
    "projects": {"cache_ttl_s": 60, "max_readme_chars": 240},
    "media": {
        "max_inline_bytes": 4096000, "thumb_px": 320,
        "max_upload_bytes": 67108864,
        "allowed_mime": ["image/png", "image/jpeg", "image/webp", "image/gif", "video/mp4", "video/webm"],
    },
    "talkroom": {"idempotency_keep": 500},
    "worktree_isolation": True,
    "events_fsync": False,
}
_AGENT_FIELDS = {"model": "", "exec_permissions": False}


def _bad(key):
    """개인 설정값은 오류 메시지에 포함하지 않는다."""
    return ChefError("bad_config", f"셰프 설정을 확인하세요 ({key})")


def _text(value):
    """공백뿐이거나 널 문자가 섞인 문자열을 거부한다."""
    return isinstance(value, str) and bool(value.strip()) and "\0" not in value


def _merge(target, data, schema, prefix=""):
    """알려진 항목만 형식에 맞게 병합하고 미지원 항목은 경고한다."""
    if not isinstance(data, dict):
        raise _bad(prefix or "root")
    for key, value in data.items():
        name = prefix + key
        if name == "agents":
            if not isinstance(value, dict):
                raise _bad(name)
            for agent, fields in value.items():
                if not _text(agent) or "." in agent:
                    raise _bad(name)
                _merge(target[key].setdefault(agent, {}), fields, _AGENT_FIELDS, f"agents.{agent}.")
            continue
        if key not in schema:
            warnings.warn(f"지원하지 않는 셰프 설정을 무시합니다 ({name})", stacklevel=2)
            continue
        expected = type(schema[key])
        if type(value) is not expected:
            raise _bad(name)
        if expected is dict:
            _merge(target[key], value, schema[key], name + ".")
            continue
        if (expected is int and value < 1) or (expected is str and not _text(value)):
            raise _bad(name)
        if expected is list:
            empty_ok = name in ("hidden_projects", "approval.manual_only", "approval.delegable")
            if not all(map(_text, value)) or (not value and not empty_ok):
                raise _bad(name)
            if name == "phone_ai.options" and not set(value) <= set(schema[key]):
                raise _bad(name)
        target[key] = value


def _from_env(name, text, example):
    """환경변수는 일반 문자열, 명시적 참거짓, JSON 정수·목록·객체로 읽는다."""
    if isinstance(example, str):
        return text
    if isinstance(example, bool):
        text = text.strip().lower()
        if text in {"true", "yes", "1", "on"}:
            return True
        if text in {"false", "no", "0", "off"}:
            return False
        raise _bad(name)
    try:
        return json.loads(text)
    except ValueError as exc:
        raise _bad(name) from exc


def _environment(data):
    """CHEF_QUEUE_MAX, CHEF_WATCHDOG_STALL_AFTER_S 등으로 개별 값을 재정의한다."""
    env = {k: v for k, v in os.environ.items() if k.startswith("CHEF_")}
    for key, default in _DEFAULTS.items():
        name = "CHEF_" + key.upper()
        if name in env:
            _merge(data, {key: _from_env(name, env.pop(name), default)}, _DEFAULTS)
        if isinstance(default, dict) and key != "agents":
            for field, example in default.items():
                var = name + "_" + field.upper()
                if var in env:
                    _merge(data, {key: {field: _from_env(var, env.pop(var), example)}}, _DEFAULTS)
    agents = set(data["agents"]).union(data["default_agent_order"], _DEFAULTS["default_agent_order"])
    for agent in agents:
        for key, example in _AGENT_FIELDS.items():
            name = f"CHEF_AGENTS_{agent}_{key}".upper()
            if name in env:
                fields = {key: _from_env(name, env.pop(name), example)}
                _merge(data, {"agents": {agent: fields}}, _DEFAULTS)
    for name in env:
        warnings.warn(f"지원하지 않는 셰프 환경변수를 무시합니다 ({name})", stacklevel=2)


class ChefConfig:
    """저장소 한 곳에 적용할 설정과 기준 경로를 보관한다."""

    def __init__(self, repo_root: Path, data: dict):
        """검증을 마친 설정으로 초기화한다."""
        self.repo_root = repo_root
        self._data = data

    @classmethod
    def load(cls, repo_root=None, *, state_dir=None):
        """기본값, 배포본, 저장소, 로컬, 환경변수, 명시한 상태 경로 순으로 읽는다."""
        root = Path(repo_root).resolve() if repo_root is not None else Path(__file__).resolve().parents[2]
        data = deepcopy(_DEFAULTS)
        for path in (root / "scripts/chef.config.json", root / "chef.config.json", root / "chef.local.json"):
            try:
                layer = json.loads(path.read_text(encoding="utf-8-sig"))
            except FileNotFoundError:
                continue
            except (OSError, ValueError) as exc:
                raise _bad(path.name) from exc
            _merge(data, layer, _DEFAULTS)
        _environment(data)
        approval = data["approval"]
        approval["manual_only"] = list(dict.fromkeys((*MANUAL_ONLY, *approval["manual_only"])))
        approval["delegable"] = [step for step in DELEGABLE
                                 if step in approval["delegable"] and step not in approval["manual_only"]]
        if state_dir is not None:
            _merge(data, {"state_dir": os.fspath(state_dir)}, _DEFAULTS)
        return cls(root, data)

    def get(self, key, default=None):
        """점으로 구분한 항목을 조회하고 없으면 기본값을 반환한다."""
        value = self._data
        for part in key.split("."):
            if not isinstance(value, dict) or part not in value:
                return default
            value = value[part]
        return deepcopy(value)

    def state_root(self) -> Path:
        """저장소를 기준으로 상태 디렉터리 경로를 계산한다."""
        return (self.repo_root / self.get("state_dir")).resolve()

    def project_roots(self) -> list[Path]:
        """프로젝트 탐색 경로를 저장소 기준 절대 경로로 바꾼다."""
        return [(self.repo_root / path).resolve() for path in self.get("projects_roots")]

    def to_public(self) -> dict:
        """로컬 경로와 비공개 프로젝트, 실행기 재정의를 뺀 공개 설정을 돌려준다."""
        return {key: self.get(key) for key in (
            "enabled", "default_agent_order", "queue_max", "max_parallel", "talkroom", "executor", "watchdog", "phone_ai",
            "approval", "projects", "media", "worktree_isolation", "events_fsync",
        )}
