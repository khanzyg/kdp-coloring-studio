"""사무실 공용 가림 규칙에 셰프 자격 증명 패턴을 보탠다."""

import re

from office_redaction import redact

_MASK = "[가림]"
_KEY = re.compile("token|password|passwd|secret|key|credential|비밀번호|패스워드|암호|인증키|토큰", re.I)
_SECRET = re.compile(
    r"""(?ix)
    # NGROK_AUTHTOKEN= / GITHUB_TOKEN= / API_KEY= / password: / 비밀번호: 처럼
    # 이름과 값이 함께 적힌 줄은 이름 쪽을 넓게 잡아 값만 가린다.
    (?:(?:\b[A-Z0-9_]*(?:PASSWORD|PASSWD|SECRET|TOKEN|API[_-]?KEY|CREDENTIAL)[A-Z0-9_]*
        ["']?\s*[:=]\s*(?:"[^"\r\n]*"|'[^'\r\n]*'|[^\s&;,]{1,512}))
    # 한국어 라벨은 '값이 비밀처럼 생겼을 때'만 가린다(지시문을 망가뜨리지 않도록).
        |(?:(?:비밀\s*번호|패스\s*워드|암호|인증\s*키|토큰)\s*[:=]\s*
            (?:"[^"\r\n]*"|'[^'\r\n]*'
             |(?=[^\s&;,]*(?:[0-9!@#$%^&*_+./=-]))[^\s&;,]{5,}
             |[A-Za-z][A-Za-z0-9._-]{5,})))
    # 알려진 발급 형식은 이름 없이 나와도 가린다.
    |(?:\b(?:sk-[A-Za-z0-9_-]{16,}|ghp_|gho_|ghs_|ghu_|ghr_|github_pat_|xox[abpsr]-|AKIA[0-9A-Z]{16}|AIza[0-9A-Za-z_-]{20,})[\w.:-]+)
    |(?:\beyJ[\w-]*\.[\w-]+\.[\w-]+)
    |(?:[0-9a-f]{32,})
    """
)
# 저장소 안 상대 경로(32자 이상 해시 파일명 포함)는 404 가 나지 않도록 그대로 둔다.
_PATH = re.compile(r"[\w./\\-]{1,400}")


def _relative_path(value):
    """구분자가 있고 공백·제어문자가 없는 상대 경로만 참으로 본다."""
    return bool(_PATH.fullmatch(value)) and ("/" in value or "\\" in value)


def mask_payload(value):
    """중첩 본문을 복제해 비밀값을 가리고 명시적인 파일·명세 해시만 보존한다."""
    if isinstance(value, dict):
        result = {}
        for key, item in value.items():
            if key == "thumb" and isinstance(item, str) and re.fullmatch(r"media/thumbs/[0-9a-f]{64}\.jpg", item):
                result[key] = item
            elif key == "path" and isinstance(item, str) and _relative_path(item):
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
