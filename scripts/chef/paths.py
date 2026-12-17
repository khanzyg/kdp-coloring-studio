"""셰프 API가 서버 모듈과 별개로 쓰는 경로 검사."""

from pathlib import Path


def is_within(child: Path, parent: Path) -> bool:
    """정규화한 자식 경로가 부모 경로에 속하는지 확인한다."""
    try:
        child.relative_to(parent)
        return True
    except ValueError:
        return False
