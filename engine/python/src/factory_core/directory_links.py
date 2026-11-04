import os
import struct
from pathlib import Path


def directory_link(path: Path, target: Path):
    """Create a junction on Windows without PowerShell or administrator symlink rights."""
    target = target.resolve(strict=True)
    if not target.is_dir():
        raise ValueError("El destino del enlace debe ser una carpeta")
    if str(target).startswith("\\\\"):
        raise ValueError("La union de directorio requiere un destino local")
    if os.name != "nt":
        path.symlink_to(target, target_is_directory=True)
        return
    import ctypes
    from ctypes import wintypes

    substitute = ("\\??\\" + str(target)).encode("utf-16-le")
    printed = str(target).encode("utf-16-le")
    data = struct.pack("<HHHH", 0, len(substitute), len(substitute) + 2, len(printed))
    data += substitute + b"\0\0" + printed + b"\0\0"
    buffer = struct.pack("<IHH", 0xA0000003, len(data), 0) + data
    if len(buffer) > 16384:
        raise ValueError("Ruta demasiado larga para una union de directorio")
    kernel = ctypes.WinDLL("kernel32", use_last_error=True)
    kernel.CreateFileW.argtypes = [wintypes.LPCWSTR, wintypes.DWORD, wintypes.DWORD,
                                  ctypes.c_void_p, wintypes.DWORD, wintypes.DWORD, wintypes.HANDLE]
    kernel.CreateFileW.restype = wintypes.HANDLE
    kernel.DeviceIoControl.argtypes = [wintypes.HANDLE, wintypes.DWORD, ctypes.c_void_p,
                                      wintypes.DWORD, ctypes.c_void_p, wintypes.DWORD,
                                      ctypes.POINTER(wintypes.DWORD), ctypes.c_void_p]
    kernel.DeviceIoControl.restype = wintypes.BOOL
    kernel.CloseHandle.argtypes = [wintypes.HANDLE]
    kernel.CloseHandle.restype = wintypes.BOOL
    path.mkdir()
    handle = kernel.CreateFileW(str(path), 0x40000000, 0, None, 3, 0x02200000, None)
    if handle == ctypes.c_void_p(-1).value:
        error = ctypes.get_last_error()
        path.rmdir()
        raise ctypes.WinError(error)
    try:
        returned = wintypes.DWORD()
        raw = ctypes.create_string_buffer(buffer)
        if not kernel.DeviceIoControl(handle, 0x000900A4, raw, len(buffer), None, 0,
                                      ctypes.byref(returned), None):
            raise ctypes.WinError(ctypes.get_last_error())
    finally:
        kernel.CloseHandle(handle)
