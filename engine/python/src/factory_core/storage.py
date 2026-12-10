import json
import math
import os
import tempfile
import time
from contextlib import contextmanager
from pathlib import Path


def confined(root: Path, relative: str) -> Path:
    path = Path(relative)
    if path.is_absolute() or ".." in path.parts or ":" in relative:
        raise ValueError("Ruta fuera del ambito permitido")
    base = root.resolve()
    target = (base / path).resolve()
    if not target.is_relative_to(base):
        raise ValueError("Enlace fuera del ambito permitido")
    return target


def exclusive_write(path: Path, raw: bytes):
    path.parent.mkdir(parents=True, exist_ok=True)
    descriptor, name = tempfile.mkstemp(prefix="_factory-", suffix=".tmp", dir=path.parent)
    temporary = Path(name)
    try:
        with os.fdopen(descriptor, "wb") as stream:
            stream.write(raw)
            stream.flush()
            os.fsync(stream.fileno())
        if os.name == "nt":
            os.rename(temporary, path)  # Windows rename refuses an existing destination.
        else:
            os.link(temporary, path)
    finally:
        temporary.unlink(missing_ok=True)


@contextmanager
def file_lock(path: Path, timeout: float | None = 5):
    if timeout is not None and (not math.isfinite(timeout) or timeout < 0):
        raise ValueError("Timeout de bloqueo invalido")
    path.parent.mkdir(parents=True, exist_ok=True)
    deadline = time.monotonic() + timeout if timeout is not None else None
    if os.name == "nt":
        import ctypes
        from ctypes import wintypes

        kernel = ctypes.WinDLL("kernel32", use_last_error=True)
        kernel.CreateFileW.argtypes = [
            wintypes.LPCWSTR, wintypes.DWORD, wintypes.DWORD, ctypes.c_void_p,
            wintypes.DWORD, wintypes.DWORD, wintypes.HANDLE,
        ]
        kernel.CreateFileW.restype = wintypes.HANDLE
        kernel.CloseHandle.argtypes = [wintypes.HANDLE]
        kernel.CloseHandle.restype = wintypes.BOOL
        invalid = ctypes.c_void_p(-1).value
        while True:
            # ShareMode=0 interoperates with PS FileStream(FileShare.None).
            handle = kernel.CreateFileW(str(path), 0xC0000000, 0, None, 4, 0x80, None)
            if handle != invalid:
                break
            code = ctypes.get_last_error()
            if code not in (32, 33):
                raise ctypes.WinError(code)
            if deadline is not None and time.monotonic() >= deadline:
                raise TimeoutError(f"No se pudo adquirir el bloqueo {path.name}")
            time.sleep(0.05)
        try:
            yield
        finally:
            if not kernel.CloseHandle(handle):
                raise ctypes.WinError(ctypes.get_last_error())
    else:
        import fcntl

        with path.open("a+b") as handle:
            while True:
                try:
                    fcntl.flock(handle, fcntl.LOCK_EX | fcntl.LOCK_NB)
                    break
                except BlockingIOError:
                    if deadline is not None and time.monotonic() >= deadline:
                        raise TimeoutError(f"No se pudo adquirir el bloqueo {path.name}")
                    time.sleep(0.05)
            try:
                yield
            finally:
                fcntl.flock(handle, fcntl.LOCK_UN)


def _unique_pairs(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError(f"Clave JSON duplicada: {key}")
        result[key] = value
    return result


def _invalid_constant(value):
    raise ValueError(f"Numero JSON no finito: {value}")


def read_json(path: Path):
    return json.loads(path.read_text(encoding="utf-8-sig"),
                      object_pairs_hook=_unique_pairs, parse_constant=_invalid_constant)


def atomic_write(path: Path, content: bytes, backup: bool = False):
    path.parent.mkdir(parents=True, exist_ok=True)
    descriptor, name = tempfile.mkstemp(prefix=path.name + ".", suffix=".tmp", dir=path.parent)
    temp = Path(name)
    try:
        with os.fdopen(descriptor, "wb") as stream:
            stream.write(content)
            stream.flush()
            os.fsync(stream.fileno())
        if backup and path.exists():
            atomic_write(path.with_name(path.name + ".previous"), path.read_bytes())
        os.replace(temp, path)
    finally:
        temp.unlink(missing_ok=True)


def write_json(path: Path, value, backup: bool = False):
    content = json.dumps(value, ensure_ascii=False, allow_nan=False, separators=(",", ":"))
    atomic_write(path, content.encode("utf-8"), backup)


def append_text(path: Path, text: str):
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("ab") as stream:
        stream.write(text.encode("utf-8"))
        stream.flush()
        os.fsync(stream.fileno())
