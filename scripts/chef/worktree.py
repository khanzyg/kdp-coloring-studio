"""작업별 브랜치에 연결한 Git 작업 트리만 재사용하거나 정리한다."""

import hashlib
import os
from pathlib import Path
import re
import stat
import subprocess

from . import ChefError
from .config import ChefConfig

_BRANCH = re.compile(r"chef/[\w-]+(?:/[\w-]+)?")


def _error():
    """로컬 Git 오류나 경로는 화면에 보내지 않는다."""
    return ChefError("worktree_failed", "작업 트리 경로와 브랜치, 변경 파일을 확인하세요.")


def _git(root, *args, timeout=30):
    """대화형 입력 없이 제한 시간 안에 한 Git 명령을 실행한다."""
    try:
        return subprocess.check_output(
            ["git", "-c", "core.quotepath=false", *args], cwd=root,
            stdin=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=timeout,
        ).decode("utf-8", errors="surrogateescape")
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


def _status(dest, timeout, include_ignored, paths=(".",)):
    """폴더를 파일별로 펼치고 이름 변경은 삭제와 생성 두 경로로 검사한다."""
    options = ["--ignored=traditional"] if include_ignored else []
    raw = _git(dest, "--no-optional-locks", "status", "--porcelain=v1", "-z",
               "--no-renames", "--untracked-files=all", *options, "--", *paths, timeout=timeout)
    return {row[3:]: row[:2] for row in raw.split("\0") if row}


def changed_files(dest) -> list[str]:
    """기존 조회는 Git이 표시하는 추적·미추적 변경 경로만 반환한다."""
    return sorted(_status(dest, ChefConfig.load().get("executor.git_timeout_s"), False))


def _fingerprint(path):
    """링크를 따라가지 않고 같은 Git 상태의 재수정과 삭제를 구별한다."""
    try:
        if path.parent.resolve() != path.parent:
            raise _error()
        info = path.lstat()
        mode = info.st_mode
        if stat.S_ISLNK(mode) or (os.name == "nt" and info.st_reparse_tag == stat.IO_REPARSE_TAG_MOUNT_POINT):
            return mode, os.readlink(path)
        if stat.S_ISREG(mode):
            with path.open("rb") as stream:
                return mode, hashlib.file_digest(stream, "sha256").digest()
        return mode, None
    except FileNotFoundError:
        return None
    except (OSError, RuntimeError) as exc:
        raise _error() from exc


def snapshot(dest, *, timeout=None, include_ignored=True, exclude=None) -> dict:
    """인덱스의 파일별 객체 ID와 변경·신규 파일의 실제 내용을 함께 기록한다."""
    root = Path(dest).resolve()
    if timeout is None:
        timeout = ChefConfig.load().get("executor.git_timeout_s")
    paths = ["."]
    if exclude is not None:
        state = Path(exclude).resolve()
        if state == root:
            raise _error()
        if state.is_relative_to(root):
            paths.append(":(exclude,literal)" + state.relative_to(root).as_posix())
    index = _git(root, "ls-files", "--stage", "-z", "--", *paths, timeout=timeout)
    files = {}
    for row in index.split("\0"):
        if row:
            entry, name = row.split("\t", 1)
            files[name] = entry
    for name, status in _status(root, timeout, include_ignored, paths).items():
        files[name] = (files.get(name), status, _fingerprint(root / name))
    return files


def changed_since(dest, before, **options) -> list[str]:
    """같은 작업 트리에서 이번 시도 동안 바뀐 파일만 정렬해 반환한다."""
    after = snapshot(dest, **options)
    return sorted(name for name in before.keys() | after.keys()
                  if before.get(name) != after.get(name))
