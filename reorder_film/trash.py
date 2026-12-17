"""Eliminazione dei file nel Cestino di Windows (recuperabili), mai cancellazione diretta."""

from __future__ import annotations

import ctypes
import os
import sys
from ctypes import wintypes
from pathlib import Path

_DRIVE_REMOVABLE = 2
_DRIVE_REMOTE = 4


def has_recycle_bin(path: Path) -> bool:
    """Windows non ha il Cestino sulle chiavette USB e sui dischi di rete:
    lì un file "eliminato" sparisce per sempre."""
    if sys.platform != "win32":
        return True
    drive = os.path.splitdrive(str(path.resolve()))[0]
    if not drive or drive.startswith("\\\\"):
        return False  # percorso di rete \\server\cartella
    kind = ctypes.windll.kernel32.GetDriveTypeW(drive + "\\")
    return kind not in (_DRIVE_REMOVABLE, _DRIVE_REMOTE)


class _SHFILEOPSTRUCTW(ctypes.Structure):
    _fields_ = [
        ("hwnd", wintypes.HWND),
        ("wFunc", wintypes.UINT),
        ("pFrom", wintypes.LPCWSTR),
        ("pTo", wintypes.LPCWSTR),
        ("fFlags", ctypes.c_ushort),
        ("fAnyOperationsAborted", wintypes.BOOL),
        ("hNameMappings", ctypes.c_void_p),
        ("lpszProgressTitle", wintypes.LPCWSTR),
    ]


_FO_DELETE = 0x0003
_FOF_SILENT = 0x0004
_FOF_NOCONFIRMATION = 0x0010
_FOF_ALLOWUNDO = 0x0040
_FOF_NOERRORUI = 0x0400


def send_to_trash(paths: list[Path]) -> None:
    """Sposta i file nel Cestino. Solleva OSError se Windows non ci riesce."""
    files = [str(p.resolve()) for p in paths if p.exists()]
    if not files:
        return
    if sys.platform != "win32":
        raise OSError("Cestino disponibile solo su Windows")
    op = _SHFILEOPSTRUCTW()
    op.wFunc = _FO_DELETE
    op.pFrom = "\0".join(files) + "\0\0"  # elenco terminato da un doppio zero
    op.fFlags = _FOF_ALLOWUNDO | _FOF_NOCONFIRMATION | _FOF_SILENT | _FOF_NOERRORUI
    result = ctypes.windll.shell32.SHFileOperationW(ctypes.byref(op))
    if result != 0 or op.fAnyOperationsAborted:
        raise OSError(f"Windows non ha potuto spostare il file nel Cestino (codice {result}).")
    still = [f for f in files if os.path.exists(f)]
    if still:
        raise OSError(f"File ancora presente: {Path(still[0]).name}")
