from __future__ import annotations

import base64
import ctypes
import os
from ctypes import wintypes

MAGIC = b"PXS1"
PLAIN_MAGIC = b"PLN1"

if os.name == "nt":
    class _DataBlob(ctypes.Structure):
        _fields_ = [
            ("cbData", wintypes.DWORD),
            ("pbData", ctypes.POINTER(ctypes.c_char)),
        ]

    _crypt32 = ctypes.windll.crypt32
    _kernel32 = ctypes.windll.kernel32

    _crypt32.CryptProtectData.argtypes = [
        ctypes.POINTER(_DataBlob),
        wintypes.LPCWSTR,
        ctypes.POINTER(_DataBlob),
        ctypes.c_void_p,
        ctypes.c_void_p,
        wintypes.DWORD,
        ctypes.POINTER(_DataBlob),
    ]
    _crypt32.CryptProtectData.restype = wintypes.BOOL
    _crypt32.CryptUnprotectData.argtypes = [
        ctypes.POINTER(_DataBlob),
        ctypes.POINTER(wintypes.LPWSTR),
        ctypes.POINTER(_DataBlob),
        ctypes.c_void_p,
        ctypes.c_void_p,
        wintypes.DWORD,
        ctypes.POINTER(_DataBlob),
    ]
    _crypt32.CryptUnprotectData.restype = wintypes.BOOL
    _kernel32.LocalFree.argtypes = [ctypes.c_void_p]
    _kernel32.LocalFree.restype = ctypes.c_void_p


def _blob(data: bytes):
    buffer = ctypes.create_string_buffer(data)
    return _DataBlob(len(data), ctypes.cast(buffer, ctypes.POINTER(ctypes.c_char))), buffer


def _dpapi(data: bytes, protect: bool) -> bytes:
    if os.name != "nt":
        raise RuntimeError("DPAPI is only available on Windows")
    source, source_buffer = _blob(data)
    target = _DataBlob()
    if protect:
        ok = _crypt32.CryptProtectData(
            ctypes.byref(source),
            "Pixiv Studio",
            None,
            None,
            None,
            0,
            ctypes.byref(target),
        )
    else:
        ok = _crypt32.CryptUnprotectData(
            ctypes.byref(source),
            None,
            None,
            None,
            None,
            0,
            ctypes.byref(target),
        )
    if not ok:
        raise OSError("Windows DPAPI operation failed")
    try:
        return ctypes.string_at(target.pbData, target.cbData)
    finally:
        _kernel32.LocalFree(ctypes.cast(target.pbData, ctypes.c_void_p))


def dpapi_protect(data: bytes) -> bytes:
    return _dpapi(data, True)


def dpapi_unprotect(data: bytes) -> bytes:
    return _dpapi(data, False)


def seal(data: bytes) -> bytes:
    if os.name != "nt":
        return PLAIN_MAGIC + base64.b64encode(data)
    return MAGIC + _dpapi(data, True)


def unseal(data: bytes) -> bytes:
    if data.startswith(PLAIN_MAGIC):
        return base64.b64decode(data[len(PLAIN_MAGIC):])
    if not data.startswith(MAGIC):
        raise ValueError("unknown encrypted data format")
    if os.name != "nt":
        raise RuntimeError("DPAPI is only available on Windows")
    return _dpapi(data[len(MAGIC):], False)

