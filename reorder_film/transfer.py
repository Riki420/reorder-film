"""«Copia su…»: copia film e serie scelti su una chiavetta, un altro disco o una cartella.

I file originali non si toccano mai. Sulla destinazione i film arrivano con la stessa
struttura (Film\\Genere\\Titolo (Anno).mkv), con i loro sottotitoli; prima di partire si
controlla lo spazio e il limite di 4 GB per file delle chiavette FAT32."""

from __future__ import annotations

import os
import shutil
import sys
from dataclasses import dataclass, field
from pathlib import Path
from typing import Callable, Iterable

FAT32_LIMIT = 4 * 1024 ** 3 - 1      # il file più grande che una chiavetta FAT32 accetta
CHUNK = 8 * 1024 * 1024              # si copia a blocchi da 8 MB (veloce e si può fermare)


@dataclass
class Drive:
    root: Path
    label: str
    free: int
    total: int
    filesystem: str
    removable: bool

    @property
    def title(self) -> str:
        kind = "Chiavetta" if self.removable else "Disco"
        return f"{self.label or kind}  ({str(self.root).rstrip(chr(92))})"


@dataclass
class CopyItem:
    src: Path
    dst: Path
    size: int
    skip: bool = False      # già presente con la stessa dimensione


@dataclass
class CopyPlan:
    items: list[CopyItem] = field(default_factory=list)
    too_big: list[CopyItem] = field(default_factory=list)  # oltre 4 GB su FAT32
    free: int | None = None
    filesystem: str = ""

    @property
    def to_copy(self) -> list[CopyItem]:
        return [i for i in self.items if not i.skip and i not in self.too_big]

    @property
    def bytes_needed(self) -> int:
        return sum(i.size for i in self.to_copy)

    @property
    def fits(self) -> bool:
        return self.free is None or self.bytes_needed <= self.free


# ------------------------------------------------------------------ dischi
def drives(exclude: Iterable[Path] = ()) -> list[Drive]:
    """Chiavette e dischi collegati (tranne quelli esclusi), con spazio libero e formato."""
    if sys.platform != "win32":
        return []
    import ctypes

    excluded = {str(Path(p).anchor).upper() for p in exclude}
    out = []
    mask = ctypes.windll.kernel32.GetLogicalDrives()
    for i in range(26):
        if not mask & (1 << i):
            continue
        root = f"{chr(65 + i)}:\\"
        if root.upper() in excluded:
            continue
        kind = ctypes.windll.kernel32.GetDriveTypeW(root)
        if kind not in (2, 3):           # 2 = rimovibile, 3 = disco fisso
            continue
        label = ctypes.create_unicode_buffer(261)
        fs = ctypes.create_unicode_buffer(261)
        if not ctypes.windll.kernel32.GetVolumeInformationW(root, label, 261, None, None, None, fs, 261):
            continue                     # lettore vuoto o non pronto
        try:
            usage = shutil.disk_usage(root)
        except OSError:
            continue
        out.append(Drive(Path(root), label.value.strip(), usage.free, usage.total, fs.value.upper(), kind == 2))
    return out


def filesystem_of(path: Path) -> str:
    if sys.platform != "win32":
        return ""
    import ctypes

    fs = ctypes.create_unicode_buffer(261)
    anchor = Path(path).anchor or str(path)
    if ctypes.windll.kernel32.GetVolumeInformationW(anchor, None, 0, None, None, None, fs, 261):
        return fs.value.upper()
    return ""


# ------------------------------------------------------------------ piano
def files_of(movie) -> list[Path]:
    """Il video e i file che lo accompagnano (sottotitoli, anche quelli abbinati a parte)."""
    out = [movie.path]
    for extra in list(getattr(movie, "sidecars", [])) + list(getattr(movie, "extra_subs", [])):
        if extra not in out:
            out.append(extra)
    return out


def relative_place(path: Path, root: Path | None) -> Path:
    """Dove mettere il file sulla destinazione: lo stesso percorso che ha nella collezione
    (Film\\Azione\\Titolo.mkv); fuori dalla collezione, solo il nome."""
    for base in filter(None, (root, Path(path.anchor) if path.anchor else None)):
        try:
            return path.relative_to(base)
        except ValueError:
            continue
    return Path(path.name)


def plan_copy(movies: Iterable, root: Path | None, dest: Path, keep_folders: bool = False) -> CopyPlan:
    """Cosa copiare e dove. Di solito tutto nella cartella principale della destinazione (chi
    usa la chiavetta trova subito i film); con keep_folders la struttura della collezione."""
    dest = Path(dest)
    plan = CopyPlan()
    seen: set[str] = set()
    used: dict[str, str] = {}       # nome sulla destinazione (minuscolo) -> file di origine
    for movie in movies:
        for src in files_of(movie):
            key = str(src).lower()
            if key in seen:
                continue
            seen.add(key)
            try:
                size = src.stat().st_size
            except OSError:
                continue                     # file non raggiungibile (disco scollegato)
            dst = dest / (relative_place(src, root) if keep_folders else Path(src.name))
            if not keep_folders:
                # due file con lo stesso nome (due copie dello stesso film): «Titolo [2].mkv»
                n = 2
                while used.get(dst.name.lower(), key) != key:
                    dst = dest / f"{src.stem} [{n}]{src.suffix}"
                    n += 1
                used[dst.name.lower()] = key
            item = CopyItem(src, dst, size)
            try:
                item.skip = dst.stat().st_size == size
            except OSError:
                pass
            plan.items.append(item)
    try:
        plan.free = shutil.disk_usage(dest if dest.exists() else Path(dest.anchor)).free
    except OSError:
        plan.free = None
    plan.filesystem = filesystem_of(dest)
    if plan.filesystem in ("FAT32", "FAT"):
        plan.too_big = [i for i in plan.items if not i.skip and i.size > FAT32_LIMIT]
    return plan


# ------------------------------------------------------------------ copia
@dataclass
class CopyResult:
    copied: list[CopyItem] = field(default_factory=list)
    failed: list[tuple[CopyItem, str]] = field(default_factory=list)
    stopped: bool = False


def copy_files(plan: CopyPlan, progress: Callable[[int, int, CopyItem], None] | None = None,
               should_stop: Callable[[], bool] = lambda: False) -> CopyResult:
    """Copia a blocchi: prima in «nome.part», poi rinominato (mai file a metà col nome vero)."""
    result = CopyResult()
    total = plan.bytes_needed
    done = 0
    for item in plan.to_copy:
        if should_stop():
            result.stopped = True
            break
        part = item.dst.with_name(item.dst.name + ".part")
        try:
            item.dst.parent.mkdir(parents=True, exist_ok=True)
            with open(item.src, "rb") as fin, open(part, "wb") as fout:
                while True:
                    if should_stop():
                        raise InterruptedError
                    chunk = fin.read(CHUNK)
                    if not chunk:
                        break
                    fout.write(chunk)
                    done += len(chunk)
                    if progress:
                        progress(done, total, item)
            shutil.copystat(item.src, part)  # stessa data di modifica dell'originale
            os.replace(part, item.dst)
            result.copied.append(item)
        except InterruptedError:
            part.unlink(missing_ok=True)
            result.stopped = True
            break
        except OSError as exc:
            part.unlink(missing_ok=True)
            result.failed.append((item, str(exc)))
    return result

