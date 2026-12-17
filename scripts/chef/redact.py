"""사무실 공용 가림 규칙에 셰프 자격 증명 패턴을 보탠다."""

import re

from office_redaction import redact

_MASK = "[가림]"
_KEY = re.compile("token|password|secret|key", re.I)
_SECRET = re.compile(
    r"""(?ix)(?:\b(?:password|token|secret)\s*=\s*(?:"[^"]*"|'[^']*'|[^\s&;,]+)"""
    r"""|\b(?:sk-|ghp_|xoxb-)[\w.-]+"""
    r"""|\beyJ[\w-]*\.[\w-]+\.[\w-]+"""
    r"""|[0-9a-f]{32,})"""
)


def mask_payload(value):
    """중첩 본문을 복제해 비밀값을 가리고 명시적인 파일·명세 해시만 보존한다."""
    if isinstance(value, dict):
        result = {}
        for key, item in value.items():
            if key == "thumb" and isinstance(item, str) and re.fullmatch(r"media/thumbs/[0-9a-f]{64}\.jpg", item):
                result[key] = item
            elif _KEY.search(str(key)):
                result[key] = _MASK
            elif key == "committed_sha" and isinstance(item, str) and re.fullmatch(r"[0-9a-f]{40}(?:[0-9a-f]{24})?", item):
                result[key] = item
            elif key in ("sha256", "spec_sha256") and isinstance(item, str) and re.fullmatch("[0-9a-f]{64}", item):
                result[key] = item
            else:
                result[key] = mask_payload(item)
        return result
    if isinstance(value, (list, tuple)):
        return [mask_payload(item) for item in value]
    if isinstance(value, str):
        return redact(_SECRET.sub(_MASK, value)).replace("***", _MASK)
    return value
