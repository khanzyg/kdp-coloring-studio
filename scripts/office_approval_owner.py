"""Provision the phone owner's separate credential once from a local console."""
from __future__ import annotations

import os
from pathlib import Path
import secrets
import tempfile

from office_permissions import restrict_to_owner

KEY_PATH = Path(__file__).resolve().parents[1] / "output/orca6finish/private/owner.key"


def provision(path: Path):
    path.parent.mkdir(parents=True, exist_ok=True)
    # Publish a fully written, protected inode only if the final name is free.
    # A crash before the link leaves no partial key at the configured name.
    fd, name = tempfile.mkstemp(dir=path.parent, prefix=".owner-", suffix=".tmp")
    staging = Path(name)
    try:
        with os.fdopen(fd, "wb") as handle:
            restrict_to_owner(staging)
            handle.write(secrets.token_urlsafe(32).encode("ascii"))
            handle.flush()
            os.fsync(handle.fileno())
        os.link(staging, path)
    finally:
        staging.unlink(missing_ok=True)


if __name__ == "__main__":
    try:
        provision(KEY_PATH)
    except FileExistsError:
        print("기존 승인 키를 유지했습니다.")
    except OSError:
        raise SystemExit("승인 키 발급 실패. 로컬 파일 권한과 파일 시스템을 확인하세요.") from None
    else:
        print("소유자 전용 승인 키를 발급했습니다.")
