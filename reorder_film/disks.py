"""I dischi conosciuti (quelli del catalogo) e dove sono adesso.

Un disco si riconosce dall'impronta del suo archivio (.reorderfilm), non dalla lettera:
così lo si ritrova anche se Windows da E: lo passa a F:, e non lo si confonde con un altro
disco che ha preso la sua lettera. Qui si legge soltanto."""

from __future__ import annotations

import shutil
import sqlite3
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Iterable

from .library import DB_NAME, LIBRARY_DIR

UNREADABLE = "?"     # l'archivio c'è ma adesso non si legge (occupato, protetto…)


@dataclass
class DiskInfo:
    cid: str
    label: str
    root: Path                 # dove era all'ultima analisi
    where: Path | None         # dove è adesso (None = non collegato)
    films: int = 0
    updated: float = 0.0
    free: int = 0
    total: int = 0

    @property
    def online(self) -> bool:
        return self.where is not None


def drive_mask() -> int:
    """Le lettere in uso adesso: se cambia, è stato collegato o tolto un disco."""
    if sys.platform != "win32":
        return 0
    import ctypes
    return ctypes.windll.kernel32.GetLogicalDrives()


def drive_roots() -> list[Path]:
    """Dischi fissi e chiavette collegati (niente rete né lettori CD: potrebbero far aspettare)."""
    if sys.platform != "win32":
        return []
    import ctypes
    mask = drive_mask()
    roots = [f"{chr(65 + i)}:\\" for i in range(26) if mask & (1 << i)]
    return [Path(r) for r in roots if ctypes.windll.kernel32.GetDriveTypeW(r) in (2, 3)]


def read_cid(root: Path) -> str | None:
    """L'impronta della collezione in quella cartella; None se non c'è un archivio."""
    path = Path(root) / LIBRARY_DIR / DB_NAME
    try:
        if not path.is_file():
            return None
        conn = sqlite3.connect(f"{path.as_uri()}?mode=ro", uri=True, timeout=2)
        try:
            row = conn.execute("SELECT v FROM meta WHERE k = 'collection_id'").fetchone()
        finally:
            conn.close()
        return row[0] if row else UNREADABLE
    except (OSError, ValueError, sqlite3.Error):
        return UNREADABLE


def find(cid: str, root: Path, drives: Iterable[Path], cids: dict[Path, str | None] | None = None) -> Path | None:
    """Dove sta adesso quel disco: prima al solito posto, poi nella stessa cartella delle altre unità."""
    cids = {} if cids is None else cids

    def cid_at(folder: Path) -> str | None:
        if folder not in cids:
            cids[folder] = read_cid(folder)
        return cids[folder]

    root = Path(root)
    here = cid_at(root)
    if here in (cid, UNREADABLE):
        return root
    if not root.drive or root.drive.startswith("\\\\"):
        return None
    rel = root.relative_to(root.anchor)
    for drive in drives:
        folder = Path(drive) / rel
        if folder != root and cid_at(folder) == cid:
            return folder
    return None


def locate(known: Iterable[dict], drives: Iterable[Path] | None = None) -> list[DiskInfo]:
    """I dischi del catalogo con la posizione e lo spazio di adesso. Può volerci qualche
    secondo (un disco fermo deve ripartire): si chiama in sottofondo."""
    drives = drive_roots() if drives is None else list(drives)
    cids: dict[Path, str | None] = {}
    out = []
    for d in known:
        info = DiskInfo(d["cid"], d["label"], Path(d["root"]), None, d["films"], d["updated"])
        info.where = find(info.cid, info.root, drives, cids)
        if info.where is not None:
            try:
                usage = shutil.disk_usage(info.where)
                info.free, info.total = usage.free, usage.total
            except OSError:
                pass
        out.append(info)
    return out
