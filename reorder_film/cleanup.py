"""Pulizia della collezione: cartelle rimaste vuote e file inutili lasciati dai download
(.txt, .url, .nfo dei gruppi, sample, Thumbs.db…). Si guarda solo dove l'app lavora
(«Film», «Serie TV» e i file sciolti nella radice), e niente sparisce senza conferma:
tutto va nel Cestino di Windows."""

from __future__ import annotations

import os
from dataclasses import dataclass, field
from pathlib import Path

from .organizer import FILM_DIR, SAMPLE_MAX_BYTES, SERIES_DIR, is_collection_root
from .parser import SIDECAR_EXTENSIONS, VIDEO_EXTENSIONS

# (chiave, titolo, spiegazione, scelto all'inizio)
CATEGORIES = (
    ("notes", "Note e collegamenti dei download", ".txt, .url, .website, .lnk, .torrent, .sfv, .md5", True),
    ("nfo", "Schede .nfo dei gruppi di rilascio", ".nfo che non hanno il nome di un film accanto", True),
    ("samples", "Spezzoni «sample» e «trailer»", "video brevi con «sample» o «trailer» nel nome", True),
    ("system", "File nascosti di sistema", "Thumbs.db, .DS_Store, file «._» del Mac", True),
    ("images", "Immagini", ".jpg, .png… (copertine e schermate dei download)", False),
    ("programs", "Programmi", ".exe, .bat, .scr dentro le cartelle dei film: quasi sempre inutili o pericolosi", False),
)
NOTES = {".txt", ".url", ".website", ".lnk", ".torrent", ".sfv", ".md5", ".par2", ".diz"}
IMAGES = {".jpg", ".jpeg", ".png", ".gif", ".bmp", ".webp"}
PROGRAMS = {".exe", ".bat", ".cmd", ".scr", ".com", ".msi", ".vbs"}
SYSTEM = {"thumbs.db", ".ds_store"}  # desktop.ini è di Windows: non si tocca


@dataclass
class CleanupPlan:
    files: dict[str, list[Path]] = field(default_factory=dict)
    empty_dirs: list[Path] = field(default_factory=list)

    def size(self, key: str) -> int:
        total = 0
        for p in self.files.get(key, []):
            try:
                total += p.stat().st_size
            except OSError:
                pass
        return total

    @property
    def count(self) -> int:
        return sum(len(v) for v in self.files.values()) + len(self.empty_dirs)


def _scopes(root: Path) -> list[tuple[Path, bool]]:
    """Dove guardare: (cartella, anche le sottocartelle)."""
    if is_collection_root(root):
        return [(root, False)] + [(root / name, True) for name in (FILM_DIR, SERIES_DIR) if (root / name).is_dir()]
    return [(root, True)]


def _kind(path: Path, videos_here: set[str]) -> str | None:
    name = path.name.lower()
    ext = path.suffix.lower()
    if name in SYSTEM or name.startswith("._"):
        return "system"
    if ext in NOTES:
        return "notes"
    if ext == ".nfo":
        return None if path.stem.lower() in videos_here else "nfo"
    if ext in IMAGES:
        return "images"
    if ext in PROGRAMS:
        return "programs"
    if ext in VIDEO_EXTENSIONS and ("sample" in name or "trailer" in name):
        try:
            return "samples" if path.stat().st_size < SAMPLE_MAX_BYTES else None
        except OSError:
            return None
    return None


def find_junk(root: Path) -> CleanupPlan:
    plan = CleanupPlan(files={key: [] for key, *_ in CATEGORIES})
    root = Path(root)
    keep = {".reorderfilm"}
    for scope, deep in _scopes(root):
        walker = os.walk(scope) if deep else [(str(scope), [], [e.name for e in os.scandir(scope) if e.is_file()])]
        for dirpath, dirnames, filenames in walker:
            dirnames[:] = [d for d in dirnames if d not in keep and not d.startswith("$")
                           and d.lower() != "system volume information"]
            folder = Path(dirpath)
            videos_here = {Path(f).stem.lower() for f in filenames if Path(f).suffix.lower() in VIDEO_EXTENSIONS}
            for fname in filenames:
                path = folder / fname
                if path.suffix.lower() in SIDECAR_EXTENSIONS - {".nfo"}:
                    continue  # i sottotitoli non si toccano mai
                kind = _kind(path, videos_here)
                if kind:
                    plan.files[kind].append(path)
    plan.empty_dirs = empty_dirs(root, plan, set())
    return plan


def empty_dirs(root: Path, plan: CleanupPlan, chosen: set[str]) -> list[Path]:
    """Le cartelle che restano vuote (anche togliendo i file scelti), dalle più profonde."""
    removing = {str(p).lower() for key in chosen for p in plan.files.get(key, [])}
    out: list[Path] = []
    for scope, deep in _scopes(Path(root)):
        if not deep:
            continue
        for dirpath, dirnames, filenames in os.walk(scope, topdown=False):
            folder = Path(dirpath)
            if folder == scope or ".reorderfilm" in folder.parts:
                continue
            left = [f for f in filenames if str(folder / f).lower() not in removing]
            subdirs_left = [d for d in dirnames if (folder / d) not in out]
            if not left and not subdirs_left:
                out.append(folder)
    return out


def remove_empty(dirs: list[Path]) -> int:
    """Toglie le cartelle vuote (solo se lo sono davvero: rmdir non cancella mai file)."""
    removed = 0
    for d in sorted(dirs, key=lambda p: len(p.parts), reverse=True):
        try:
            d.rmdir()
            removed += 1
        except OSError:
            pass
    return removed
