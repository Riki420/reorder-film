"""Il catalogo di tutti i dischi: un archivio sul PC (o in una cartella a scelta) con i film
di ogni disco analizzato, i dati TMDb e le locandine. Così si vede e si cerca tutta la
collezione anche con i dischi scollegati e senza internet.

Ogni disco tiene comunque il suo archivio (.reorderfilm), che viaggia con lui: il
catalogo ne è una copia riunita, aggiornata a ogni analisi. I dati presi da TMDb restano
al massimo 6 mesi (termini d'uso di TMDb); titoli, posizione dei file e dati dell'utente
restano per sempre."""

from __future__ import annotations

import json
import shutil
import sqlite3
import sys
import threading
import time
from dataclasses import asdict
from pathlib import Path
from typing import Iterable

from .config import app_data_dir
from .organizer import SHORT_STATUS, MovieFile
from .parser import EpisodeInfo, ParsedName
from .tmdb import CACHE_MAX_AGE, MovieMatch
from .videoinfo import VideoInfo

DB_NAME = "catalogo.db"
SCHEMA = """
CREATE TABLE IF NOT EXISTS disks (
    cid     TEXT PRIMARY KEY,   -- l'identità dell'archivio del disco (meta collection_id)
    label   TEXT NOT NULL,      -- il nome del disco («4T FILM»)
    root    TEXT NOT NULL,      -- dove era l'ultima volta (la lettera può cambiare)
    films   INTEGER NOT NULL,
    updated REAL NOT NULL
);
CREATE TABLE IF NOT EXISTS items (
    cid  TEXT NOT NULL,
    rel  TEXT NOT NULL,         -- percorso relativo alla radice del disco
    data TEXT NOT NULL,         -- il film (titolo letto, episodio, scelte, qualità…)
    PRIMARY KEY (cid, rel)
);
CREATE TABLE IF NOT EXISTS tmdb (
    tmdb_id INTEGER PRIMARY KEY,
    data    TEXT NOT NULL,
    fetched REAL NOT NULL       -- quando è stato scaricato da TMDb (scade dopo 6 mesi)
);
CREATE TABLE IF NOT EXISTS user_data (
    cid  TEXT PRIMARY KEY,
    data TEXT NOT NULL          -- copia di liste e punto raggiunto del disco
);
"""


def default_folder() -> Path:
    return app_data_dir() / "catalogo"


def volume_label(root: Path) -> str:
    """Il nome del disco («4T FILM»); per una cartella qualsiasi, il suo nome."""
    anchor = Path(root.anchor) if root.anchor else root
    if sys.platform == "win32" and root == anchor:
        try:
            import ctypes

            buf = ctypes.create_unicode_buffer(261)
            if ctypes.windll.kernel32.GetVolumeInformationW(str(anchor), buf, 261, None, None, None, None, 0):
                if buf.value.strip():
                    return buf.value.strip()
        except (AttributeError, OSError):
            pass
        return f"Disco {str(anchor).rstrip(chr(92)).rstrip(':')}"
    return root.name or str(root)


def _db_id(match: MovieMatch) -> int:
    return -match.tmdb_id if match.is_tv else match.tmdb_id


def _serialize(m: MovieFile, rel: str) -> dict:
    return {
        "rel": rel,
        "kind": m.kind,
        "parsed": asdict(m.parsed),
        "episode": asdict(m.episode) if m.episode else None,
        "episode_title": m.episode_title,
        "manual": [m.manual_title, m.manual_year, m.manual_genre, m.manual_kind, m.manual_season, m.manual_episode],
        "local": m.local,
        "short_set": m.short_set,
        "short_date": list(m.short_date) if m.short_date else None,
        "added": m.added,
        "mtime": m.mtime,
        "size": m.size or m.known_size,
        "video": asdict(m.video) if m.video else None,
        "tmdb": _db_id(m.match) if m.match else None,
    }


def _deserialize(d: dict, root: Path, label: str, matches: dict[int, MovieMatch]) -> MovieFile:
    parsed = ParsedName(**{k: v for k, v in (d.get("parsed") or {}).items()
                           if k in ParsedName.__dataclass_fields__})
    movie = MovieFile(path=root / d["rel"], parsed=parsed)
    movie.kind = d.get("kind") or "film"
    if d.get("episode"):
        movie.episode = EpisodeInfo(**d["episode"])
    movie.episode_title = d.get("episode_title")
    (movie.manual_title, movie.manual_year, movie.manual_genre, movie.manual_kind,
     movie.manual_season, movie.manual_episode) = (list(d.get("manual") or []) + [None] * 6)[:6]
    movie.local = bool(d.get("local"))
    movie.short_date = tuple(d["short_date"]) if d.get("short_date") else None
    movie.short_set = d.get("short_set")
    if movie.local and movie.kind == "episode":   # prima della 4.38 i corti erano una «serie»
        title = (movie.episode_title or "").split("  (")[0].strip()
        movie.kind, movie.episode, movie.episode_title = "film", None, None
        movie.parsed = ParsedName(title=title, year=movie.short_date[0] if movie.short_date else None, part=None)
    movie.added, movie.mtime = d.get("added") or 0.0, d.get("mtime") or 0.0
    movie.known_size = d.get("size") or 0
    if d.get("video"):
        movie.video = VideoInfo(**{k: v for k, v in d["video"].items() if k in VideoInfo.__dataclass_fields__})
    tid = d.get("tmdb")
    if tid is not None and tid in matches:
        movie.match = matches[tid]
        movie.status = "Riconosciuto"
    elif movie.local:
        movie.status = SHORT_STATUS
    else:
        movie.status = "Non trovato"
    movie.selected = False          # niente spostamenti per i film degli altri dischi
    movie.elsewhere = label
    return movie


class Catalog:
    def __init__(self, folder: Path | None = None):
        self.folder = Path(folder) if folder else default_folder()
        self.posters = self.folder / "posters"
        self._conn: sqlite3.Connection | None = None
        self._lock = threading.Lock()

    # ------------------------------------------------------------ apertura
    def open(self) -> bool:
        if self._conn is not None:
            return True
        try:
            self.posters.mkdir(parents=True, exist_ok=True)
            conn = sqlite3.connect(self.folder / DB_NAME, check_same_thread=False, timeout=10)
            conn.executescript(SCHEMA)
            conn.commit()
        except (OSError, sqlite3.Error):
            return False
        self._conn = conn
        return True

    def close(self) -> None:
        # aspetta la scrittura in corso (l'aggiornamento gira in un thread a parte)
        with self._lock:
            if self._conn is not None:
                self._conn.close()
                self._conn = None

    def _run(self, fn):
        if not self.open():
            return None
        with self._lock:
            if self._conn is None:  # chiuso nel frattempo
                return None
            try:
                result = fn(self._conn)
                self._conn.commit()
                return result
            except sqlite3.Error:
                self._conn.rollback()
                return None

    # ------------------------------------------------------------ scrittura
    def update_disk(self, cid: str, root: Path, movies: Iterable[MovieFile], library_posters: Path | None = None,
                    lists: dict | None = None, progress: dict | None = None, label: str | None = None) -> int:
        """Rimette nel catalogo i film del disco appena analizzato (sostituisce i vecchi).
        Ritorna quanti film ci sono ora per quel disco."""
        root = Path(root)
        rows, tmdb_rows, posters = [], [], set()
        for m in movies:
            if getattr(m, "elsewhere", None):
                continue
            try:
                rel = m.path.relative_to(root).as_posix()
            except ValueError:
                continue
            rows.append((cid, rel, json.dumps(_serialize(m, rel), ensure_ascii=False)))
            if m.match:
                data = {k: v for k, v in m.match.to_dict().items() if k != "fetched"}
                tmdb_rows.append((_db_id(m.match), json.dumps(data, ensure_ascii=False), m.match.fetched or time.time()))
                if m.match.poster_path:
                    posters.add(m.match.poster_path)
        label = label or volume_label(root)
        user = json.dumps({"lists": lists or {}, "progress": {k: list(v) for k, v in (progress or {}).items()}},
                          ensure_ascii=False)

        def write(c: sqlite3.Connection):
            c.execute("DELETE FROM items WHERE cid = ?", (cid,))
            c.executemany("INSERT OR REPLACE INTO items (cid, rel, data) VALUES (?, ?, ?)", rows)
            c.executemany("INSERT INTO tmdb (tmdb_id, data, fetched) VALUES (?, ?, ?) "
                          "ON CONFLICT(tmdb_id) DO UPDATE SET data = excluded.data, fetched = excluded.fetched "
                          "WHERE excluded.fetched >= tmdb.fetched", tmdb_rows)
            c.execute("INSERT OR REPLACE INTO disks (cid, label, root, films, updated) VALUES (?, ?, ?, ?, ?)",
                      (cid, label, str(root), len(rows), time.time()))
            c.execute("INSERT OR REPLACE INTO user_data (cid, data) VALUES (?, ?)", (cid, user))
        self._run(write)
        if library_posters is not None:
            self._copy_posters(library_posters, posters)
        return len(rows)

    def _copy_posters(self, source: Path, paths: set[str]) -> None:
        """Le locandine del disco anche nel catalogo (stessa data: la scadenza non si allunga)."""
        for path in paths:
            name = f"w342_{path.strip('/')}"
            dest = self.posters / name
            if dest.exists():
                continue
            try:
                shutil.copy2(source / name, dest)
            except OSError:
                pass

    def purge_expired(self) -> int:
        """Via i dati TMDb e le locandine più vecchi di 6 mesi (restano titoli e dati dell'utente)."""
        limit = time.time() - CACHE_MAX_AGE
        removed = self._run(lambda c: c.execute("DELETE FROM tmdb WHERE fetched < ?", (limit,)).rowcount) or 0
        try:
            for f in self.posters.iterdir():
                try:
                    if f.is_file() and f.stat().st_mtime < limit:
                        f.unlink()
                except OSError:
                    pass
        except OSError:
            pass
        return removed

    # ------------------------------------------------------------ lettura
    def disks(self) -> list[dict]:
        rows = self._run(lambda c: c.execute(
            "SELECT cid, label, root, films, updated FROM disks ORDER BY label").fetchall()) or []
        return [{"cid": r[0], "label": r[1], "root": r[2], "films": r[3], "updated": r[4]} for r in rows]

    def set_root(self, cid: str, root: Path) -> None:
        """Il disco ha cambiato lettera."""
        self._run(lambda c: c.execute("UPDATE disks SET root = ? WHERE cid = ?", (str(root), cid)))

    def load_others(self, exclude: str | None = None, places: dict[str, Path | None] | None = None) -> list[MovieFile]:
        """I film degli altri dischi (non quello aperto), pronti da mostrare. `places`: dove
        sono adesso i dischi (None = non collegato), se è già stato controllato."""
        places = places or {}
        limit = time.time() - CACHE_MAX_AGE

        def read(c: sqlite3.Connection):
            disks = {r[0]: (r[1], r[2]) for r in c.execute("SELECT cid, label, root FROM disks")}
            matches = {}
            for tid, data, fetched in c.execute("SELECT tmdb_id, data, fetched FROM tmdb WHERE fetched >= ?", (limit,)):
                try:
                    match = MovieMatch.from_dict(json.loads(data))
                    match.fetched = fetched
                    matches[tid] = match
                except (ValueError, TypeError):
                    continue
            items = c.execute("SELECT cid, data FROM items").fetchall()
            return disks, matches, items
        loaded = self._run(read)
        if not loaded:
            return []
        disks, matches, items = loaded
        out = []
        online: dict[str, bool] = {}
        for cid, data in items:
            if cid == exclude or cid not in disks:
                continue
            label, root = disks[cid]
            if cid in places:
                online[cid] = places[cid] is not None
                root = places[cid] or root
            elif cid not in online:  # una volta per disco, non per ogni film
                try:
                    online[cid] = Path(root).is_dir()
                except OSError:
                    online[cid] = False
            try:
                movie = _deserialize(json.loads(data), Path(root), label, matches)
            except (ValueError, TypeError, KeyError):
                continue
            movie.disk_online = online[cid]
            movie.disk_cid = cid
            out.append(movie)
        out.sort(key=lambda m: m.path.name.lower())
        return out

    def user_data(self, exclude: str | None = None) -> tuple[dict[str, list[str]], dict[str, tuple]]:
        """Liste e punto raggiunto degli altri dischi, uniti (per mostrarli a disco scollegato)."""
        rows = self._run(lambda c: c.execute("SELECT cid, data FROM user_data").fetchall()) or []
        lists: dict[str, list[str]] = {}
        progress: dict[str, tuple] = {}
        for cid, data in rows:
            if cid == exclude:
                continue
            try:
                d = json.loads(data)
            except ValueError:
                continue
            for name, items in (d.get("lists") or {}).items():
                merged = lists.setdefault(name, [])
                merged.extend(i for i in items if i not in merged)
            for key, entry in (d.get("progress") or {}).items():
                old = progress.get(key)
                if old is None or (entry[2] or 0) > (old[2] or 0):   # il più recente
                    progress[key] = tuple(entry)
        return lists, progress
