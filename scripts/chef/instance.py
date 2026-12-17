"""셰프 상태를 한 서버만 복구하고 갱신하도록 파일 잠금을 유지한다."""

import errno
import json
import os
import secrets
from datetime import datetime, timedelta, timezone

from . import ChefError


def acquire_instance(root):
    """기록은 진단용이다. 이전 프로세스의 비정상 종료 여부는 운영체제 잠금으로 판정한다."""
    root.mkdir(parents=True, exist_ok=True)
    path = root / "instance.lock"
    if path.resolve() != path:
        raise ChefError("invalid_path", "셰프 잠금 파일에 연결 경로를 사용할 수 없습니다.")
    flags = os.O_RDWR | os.O_CREAT | getattr(os, "O_NOFOLLOW", 0) | getattr(os, "O_BINARY", 0)
    handle = os.fdopen(os.open(path, flags, 0o600), "r+b")
    try:
        if os.fstat(handle.fileno()).st_nlink != 1:
            raise ChefError("invalid_path", "셰프 잠금 파일을 공유할 수 없습니다.")
        try:
            if os.name == "nt":
                import msvcrt
                # Windows에서는 잠긴 바이트를 읽을 수도 없으므로 JSON 뒤의 한 바이트를 예약한다.
                handle.seek(4096)
                msvcrt.locking(handle.fileno(), msvcrt.LK_NBLCK, 1)
            else:
                import fcntl
                fcntl.flock(handle, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError as exc:
            if exc.errno not in (errno.EACCES, errno.EAGAIN, errno.EDEADLK):
                raise
            raise ChefError("instance_locked", "다른 셰프가 이 상태 폴더를 사용 중입니다.") from exc
        now = datetime.now(timezone(timedelta(hours=9)))
        boot_id = f"boot-{now:%Y%m%dT%H%M%S}-{secrets.token_hex(3)}"
        info = dict(pid=os.getpid(), boot_id=boot_id, started_at=now.isoformat())
        handle.seek(0)
        handle.write(json.dumps(info).encode("utf-8"))
        handle.truncate()
        handle.flush()
        # 잠금 파일을 교체하거나 지우지 않는다. 파일을 닫으면 운영체제가 잠금을 해제한다.
        return handle, boot_id
    except BaseException:
        handle.close()
        raise
