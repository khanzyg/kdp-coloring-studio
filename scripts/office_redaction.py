"""공유 진행 로그에서 홈 경로, 인증 정보, 이메일 주소를 가린다."""

import re


_HOME_PATH = r"(?:[a-z]:[\\/]users[\\/]|/home/)"
_TAIL_PATH = re.compile(
    rf"""(?i)(["']){_HOME_PATH}[^\r\n]*?\1|{_HOME_PATH}[^\s"'<>]*"""
)
_TAIL_SECRET = re.compile(
    r"""(?ix)\b(?:sk-[\w.-]+|bearer[ \t]+[^\s"'<>]+|token=[^\s&"'<>]+)"""
    r"|[\w.%+-]+@[\w.-]+\.[\w-]+"
)


def redact(text: str) -> str:
    return _TAIL_SECRET.sub("***", _TAIL_PATH.sub("…", text))


def mask_tail(text: str) -> str:
    return redact(text[-200:])
