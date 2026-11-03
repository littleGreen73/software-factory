"""Interop probe for the existing dpapi-current-user-v1 format; no file writes."""

import base64
import ctypes
import os
from ctypes import wintypes

PROTECTION = "dpapi-current-user-v1"


class ProtectionError(RuntimeError):
    pass


class Blob(ctypes.Structure):
    _fields_ = [("size", wintypes.DWORD), ("data", ctypes.POINTER(ctypes.c_ubyte))]


def _crypt(raw: bytes, decrypt: bool) -> bytes:
    if os.name != "nt":
        raise ProtectionError("Windows DPAPI is unavailable on this platform")
    crypt32 = ctypes.WinDLL("crypt32", use_last_error=True)
    kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
    byte_array = (ctypes.c_ubyte * len(raw)).from_buffer_copy(raw)
    source = Blob(len(raw), byte_array)
    output = Blob()
    operation = crypt32.CryptUnprotectData if decrypt else crypt32.CryptProtectData
    operation.argtypes = [
        ctypes.POINTER(Blob), ctypes.c_void_p, ctypes.c_void_p, ctypes.c_void_p,
        ctypes.c_void_p, wintypes.DWORD, ctypes.POINTER(Blob),
    ]
    operation.restype = wintypes.BOOL
    kernel32.LocalFree.argtypes = [ctypes.c_void_p]
    kernel32.LocalFree.restype = ctypes.c_void_p
    try:
        # CRYPTPROTECT_UI_FORBIDDEN; no LOCAL_MACHINE flag, so CurrentUser only.
        if not operation(ctypes.byref(source), None, None, None, None, 1, ctypes.byref(output)):
            raise ProtectionError("DPAPI failed for the current Windows user; no provider was invoked")
        return ctypes.string_at(output.data, output.size)
    finally:
        ctypes.memset(byte_array, 0, len(raw))
        if output.data:
            ctypes.memset(output.data, 0, output.size)
            kernel32.LocalFree(ctypes.cast(output.data, ctypes.c_void_p))


def protect(value: str, name: str = "API_KEY") -> dict:
    if not isinstance(value, str) or not value:
        raise ProtectionError("A nonempty string is required")
    raw = _crypt(value.encode("utf-8"), False)
    return {
        "protection": PROTECTION,
        "data": base64.b64encode(raw).decode("ascii"),
        "hint": "" if any(part in name for part in ("URL", "HOST", "ENDPOINT")) else value[-4:],
    }


def unprotect(value: dict) -> str:
    if not isinstance(value, dict) or value.get("protection") != PROTECTION:
        raise ProtectionError("Unsupported credential format; re-enter the credential")
    try:
        encrypted = base64.b64decode(value["data"], validate=True)
        if not encrypted:
            raise ValueError("Empty ciphertext")
        return _crypt(encrypted, True).decode("utf-8")
    except (ValueError, KeyError, TypeError, UnicodeError) as error:
        raise ProtectionError("Invalid credential blob; no provider was invoked") from error
