"""Owner-only access for the office's local credentials and state."""
import os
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
