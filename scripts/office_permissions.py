"""Owner-only access for the office's local credentials and state."""
import os
import time
from pathlib import Path


def restrict_to_owner(path: Path) -> None:
    if os.name != "nt":
        os.chmod(path, 0o600)
        return

    # Windows chmod only changes the read-only attribute. Apply an explicit,
    # protected file DACL. OW (Owner Rights) refers to this file's owner.
    import ctypes
    from ctypes import wintypes

    security = ctypes.WinDLL("advapi32", use_last_error=True)
    kernel = ctypes.WinDLL("kernel32", use_last_error=True)
    convert = security.ConvertStringSecurityDescriptorToSecurityDescriptorW
    convert.argtypes = [wintypes.LPCWSTR, wintypes.DWORD, ctypes.POINTER(ctypes.c_void_p),
                        ctypes.POINTER(wintypes.DWORD)]
    convert.restype = wintypes.BOOL
    apply_security = security.SetFileSecurityW
    apply_security.argtypes = [wintypes.LPCWSTR, wintypes.DWORD, ctypes.c_void_p]
    apply_security.restype = wintypes.BOOL
    kernel.LocalFree.argtypes = [ctypes.c_void_p]
    kernel.LocalFree.restype = ctypes.c_void_p
    descriptor = ctypes.c_void_p()
    if not convert("D:P(A;;FA;;;OW)", 1, ctypes.byref(descriptor), None):
        raise ctypes.WinError(ctypes.get_last_error())
    try:
        dacl_security_information = 0x00000004
        protected_dacl_security_information = 0x80000000
        if not apply_security(str(path), dacl_security_information | protected_dacl_security_information,
                              descriptor):
            raise ctypes.WinError(ctypes.get_last_error())
    finally:
        kernel.LocalFree(descriptor)


def write_private_atomic(path: Path, text: str) -> None:
    """임시 파일에 쓰고 fsync 한 뒤 바꿔치기한다(전원이 나가도 반쯤 쓴 파일이 남지 않게)."""
    tmp = path.with_name(path.name + ".tmp")
    with open(tmp, "w", encoding="utf-8") as handle:
        handle.write(text)
        handle.flush()
        os.fsync(handle.fileno())
    try:
        restrict_to_owner(tmp)
    except Exception:  # noqa: BLE001 - 권한 설정 실패가 저장 자체를 막지는 않는다
        pass
    os.replace(tmp, path)
    if os.name != "nt":  # 이름 바꾸기까지 디스크에 내린다(Windows 는 폴더 fsync 가 없다)
        try:
            fd = os.open(path.parent, os.O_RDONLY)
            try:
                os.fsync(fd)
            finally:
                os.close(fd)
        except OSError:
            pass


def preserve_corrupt(path: Path) -> Path:
    """손상된 파일을 `<파일명>.corrupt-<YYYYMMDDHHMMSS>` 로 복사해 둔다. 실패하면 OSError.

    같은 내용의 보존 사본이 이미 있으면 새로 만들지 않는다(재시작할 때마다 쌓이지 않게).
    """
    data = path.read_bytes()
    for old in sorted(path.parent.glob(path.name + ".corrupt-*")):
        try:
            if old.read_bytes() == data:
                return old
        except OSError:
            continue
    dest = path.with_name(f"{path.name}.corrupt-{time.strftime('%Y%m%d%H%M%S')}")
    with open(dest, "wb") as handle:
        handle.write(data)
        handle.flush()
        os.fsync(handle.fileno())
    try:
        restrict_to_owner(dest)
    except Exception:  # noqa: BLE001
        pass
    return dest


def phone_approval_allowed(channel, supplied_keys, owner_file, bridge_token):
    """The sole remote decision exception requires an independent owner credential."""
    import hmac
    import re

    if channel != "phone" or len(supplied_keys) != 1:
        return False
    key = supplied_keys[0]
    if not re.fullmatch(r"[A-Za-z0-9_-]{43,128}", key):
        return False
    try:
        with owner_file.open("rb") as handle:
            expected = handle.read(132).strip()
    except OSError:
        return False
    return (not hmac.compare_digest(expected, bridge_token.encode())
            and hmac.compare_digest(key.encode("ascii"), expected))
