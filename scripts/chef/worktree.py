"""작업별 브랜치에 연결한 Git 작업 트리만 재사용하거나 정리한다."""

from pathlib import Path
import re
import subprocess

from . import ChefError
from .config import ChefConfig
from .executor import _git_status

_BRANCH = re.compile(r"chef/[\w-]+/[\w-]+")


def _error():
    """로컬 Git 오류나 경로는 화면에 보내지 않는다."""
    return ChefError("worktree_failed", "작업 트리 경로와 브랜치, 변경 파일을 확인하세요.")


def _git(root, *args):
    """대화형 입력 없이 제한 시간 안에 한 Git 명령을 실행한다."""
    try:
        return subprocess.check_output(
            ["git", "-c", "core.quotepath=false", *args], cwd=root,
            stdin=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=30,
        ).decode("utf-8", errors="replace")
    except (OSError, ValueError, subprocess.SubprocessError) as exc:
        raise _error() from exc


def _registered_branch(root, path):
    """원본 저장소의 등록 목록에서 목적지와 정확히 일치하는 브랜치를 찾는다."""
    for row in _git(root, "worktree", "list", "--porcelain", "-z").split("\0\0"):
        location, *fields = row.split("\0")
        if location and Path(location.removeprefix("worktree ")).resolve() == path:
            return next((f.removeprefix("branch refs/heads/") for f in fields
                         if f.startswith("branch refs/heads/")), "")
    return ""


def _destination(root, dest):
    """원본, 링크, 상위 디렉터리를 정리 대상으로 잘못 지정하지 못하게 한다."""
    path = Path(dest).absolute()
    if path.resolve() != path or root.is_relative_to(path):
        raise _error()
    return path


def ensure(repo_root, dest, branch, base="HEAD", *, cfg=None) -> Path:
    """비격리 설정이면 원본을, 격리 설정이면 해당 브랜치의 작업 트리를 반환한다."""
    root = Path(repo_root).resolve()
    if not (cfg or ChefConfig.load(root)).get("worktree_isolation"):
        return root
    path = _destination(root, dest)
    if (not isinstance(branch, str) or not _BRANCH.fullmatch(branch)
            or not isinstance(base, str) or not base or base.startswith("-")):
        raise _error()
    if path.exists() and (not path.is_dir() or any(path.iterdir())):
        marker = path / ".git"
        if (marker.is_file() and marker.resolve() == marker
                and _registered_branch(root, path) == branch
                and _git(path, "branch", "--show-current").strip() == branch):
            return path
        raise _error()
    if _git(root, "branch", "--list", branch).strip():
        _git(root, "worktree", "add", str(path), branch)
    else:
        _git(root, "worktree", "add", "-b", branch, str(path), base)
    return path


def remove(repo_root, dest):
    """이 저장소의 셰프 작업 트리만 정리하고 미커밋 파일이 있으면 중단한다."""
    root = Path(repo_root).resolve()
    path = _destination(root, dest)
    if not _BRANCH.fullmatch(_registered_branch(root, path)):
        raise _error()
    _git(root, "worktree", "remove", str(path))


def changed_files(dest) -> list[str]:
    """실행기와 같은 기준으로 미추적 파일을 포함한 변경 경로를 돌려준다."""
    changes = _git_status(dest, ChefConfig.load().get("executor.git_timeout_s"))
    if changes is None:
        raise _error()
    return sorted(changes)
