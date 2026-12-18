"""Windows data protection API (DPAPI) decrypt through ctypes. Windows only."""

from __future__ import annotations

import ctypes
from ctypes import wintypes


class _Blob(ctypes.Structure):
    _fields_ = [("cbData", wintypes.DWORD), ("pbData", ctypes.POINTER(ctypes.c_char))]


def unprotect(blob: bytes) -> bytes:
    """Decrypt a DPAPI blob made for this Windows user."""
    windll = getattr(ctypes, "windll", None)
    if windll is None:
        raise OSError("DPAPI is only available on Windows")
    buf = ctypes.create_string_buffer(blob, len(blob))
    src = _Blob(len(blob), ctypes.cast(buf, ctypes.POINTER(ctypes.c_char)))
    out = _Blob()
    if not windll.crypt32.CryptUnprotectData(ctypes.byref(src), None, None, None, None, 0, ctypes.byref(out)):
        raise OSError("DPAPI decrypt failed")
    try:
        return ctypes.string_at(out.pbData, out.cbData)
    finally:
        windll.kernel32.LocalFree(out.pbData)
