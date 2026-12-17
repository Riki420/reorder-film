"""Archivio della collezione sull'hard disk dei film: <radice>\\.reorderfilm\\collezione.db

Viaggia con il disco: attaccato a un altro PC, la collezione si apre subito, anche offline.

Due tipi di dati, tenuti separati per rispettare i termini d'uso di TMDb (par. 1.C:
niente dati TMDb conservati per più di 6 mesi):
  - tabella `film`: dati dell'utente, conservati per sempre. Percorso del file, dimensione,
    ID TMDb e le scelte fatte a mano (titolo, anno, genere).
  - tabella `tmdb` e cartella `posters`: copia dei dati TMDb (titolo, trama, generi, voto,
    locandina) con la data di scaricamento. Scaduti i 6 mesi vengono cancellati; l'app li
    riscarica tramite l'ID appena è online, senza dover riconoscere di nuovo il film.

Ogni errore (disco protetto, in sola lettura, staccato) viene ignorato: l'archivio è un
aiuto, l'app deve funzionare anche senza.
"""

from __future__ import annotations

import json
import logging
import os
import sqlite3
import sys
import threading
import time
from pathlib import Path
from typing import Iterable

from .organizer import MovieFile
from .tmdb import CACHE_MAX_AGE, MovieMatch

_log = logging.getLogger(__name__)

LIBRARY_DIR = ".reorderfilm"
DB_NAME = "collezione.db"
SCHEMA_VERSION = 1

_SCHEMA = """
CREATE TABLE IF NOT EXISTS meta (k TEXT PRIMARY KEY, v TEXT);
CREATE TABLE IF NOT EXISTS film (
    key          TEXT PRIMARY KEY,   -- percorso relativo, minuscolo (Windows non distingue)
    path         TEXT NOT NULL,      -- percorso relativo alla radice, separatore '/'
    size         INTEGER,
    tmdb_id      INTEGER,
    manual_title TEXT,
    manual_year  INTEGER,
    manual_genre TEXT,
    updated      REAL NOT NULL
);
CREATE INDEX IF NOT EXISTS film_size ON film(size);
CREATE TABLE IF NOT EXISTS tmdb (
    tmdb_id INTEGER PRIMARY KEY,
    data    TEXT NOT NULL,
    fetched REAL NOT NULL               -- quando è stato scaricato da TMDb
);
"""


def _hide(path: Path) -> None:
    if sys.platform == "win32":
        try:
            import ctypes

            ctypes.windll.kernel32.SetFileAttributesW(str(path), 0x02)  # FILE_ATTRIBUTE_HIDDEN
        except (AttributeError, OSError):
            pass


class Library:
    def __init__(self, root: Path):
        self.root = root
        self.dir = root / LIBRARY_DIR
        self.posters = self.dir / "posters"
        self._conn: sqlite3.Connection | None = None
        self._lock = threading.Lock()

    # ------------------------------------------------------------- apertura
    @property
    def available(self) -> bool:
        return self._conn is not None

    def open(self) -> bool:
        """Apre (o crea) l'archivio. False se il disco non lo permette."""
        if self._conn is not None:
            return True
        try:
            created = not self.dir.exists()
            self.posters.mkdir(parents=True, exist_ok=True)
            if created:
                _hide(self.dir)
            conn = sqlite3.connect(str(self.dir / DB_NAME), timeout=10, check_same_thread=False)
            conn.executescript(_SCHEMA)
            conn.execute("INSERT OR IGNORE INTO meta VALUES ('schema', ?)", (str(SCHEMA_VERSION),))
            conn.commit()
            self._conn = conn
        except (sqlite3.Error, OSError) as exc:
            _log.warning("Archivio non disponibile in %s: %s", self.dir, exc)
            self._conn = None
            return False
        self.purge_expired()
        return True

    def close(self) -> None:
        with self._lock:
            if self._conn is not None:
                try:
                    self._conn.close()
                except sqlite3.Error:
                    pass
                self._conn = None

    def _run(self, fn):
        """Esegue fn(conn) sotto lock; un errore del disco non deve fermare l'app."""
        if self._conn is None:
            return None
        with self._lock:
            try:
                result = fn(self._conn)
                self._conn.commit()
                return result
            except (sqlite3.Error, OSError) as exc:
                _log.warning("Archivio: %s", exc)
                try:
                    self._conn.rollback()
                except sqlite3.Error:
                    pass
                return None

    # --------------------------------------------------------------- percorsi
    def _rel(self, path: Path) -> str | None:
        try:
            return path.relative_to(self.root).as_posix()
        except ValueError:
            return None

    # ------------------------------------------------------------------ TMDb
    def purge_expired(self) -> None:
        """Termini TMDb: via i dati e le locandine scaricati da più di 6 mesi."""
        limit = time.time() - CACHE_MAX_AGE
        self._run(lambda c: c.execute("DELETE FROM tmdb WHERE fetched < ?", (limit,)))
        try:
            with os.scandir(self.posters) as entries:
                for entry in entries:
                    try:
                        if entry.is_file() and entry.stat().st_mtime < limit:
                            os.remove(entry.path)
                    except OSError:
                        pass
        except OSError:
            pass

    # ------------------------------------------------------------- lettura
    def load_into(self, movies: list[MovieFile]) -> tuple[list[int], dict[int, int]]:
        """Riempie i film con quanto salvato.

        Ritorna (indici dei film completati dall'archivio, {indice: tmdb_id} dei film
        di cui si conosce l'ID ma i dati TMDb sono scaduti e vanno riscaricati).
        """
        def read(c: sqlite3.Connection):
            films = {row[0]: row for row in c.execute(
                "SELECT key, path, size, tmdb_id, manual_title, manual_year, manual_genre FROM film")}
            limit = time.time() - CACHE_MAX_AGE
            data = {row[0]: (row[1], row[2]) for row in c.execute(
                "SELECT tmdb_id, data, fetched FROM tmdb WHERE fetched >= ?", (limit,))}
            return films, data

        loaded = self._run(read)
        if not loaded:
            return [], {}
        films, data = loaded

        # Un file spostato o rinominato fuori dall'app (o con «Annulla») si ritrova
        # dalla dimensione, se è unica fra le voci rimaste senza file.
        claimed: set[str] = set()
        keys = {}
        for i, m in enumerate(movies):
            rel = self._rel(m.path)
            if rel is not None:
                keys[i] = rel.lower()
        present = set(keys.values())
        orphans_by_size: dict[int, list] = {}
        for key, row in films.items():
            if key not in present and row[2]:
                orphans_by_size.setdefault(row[2], []).append(row)

        done: list[int] = []
        stale: dict[int, int] = {}
        for i, movie in enumerate(movies):
            key = keys.get(i)
            if key is None:
                continue
            row = films.get(key)
            if row is None:
                candidates = [r for r in orphans_by_size.get(movie.size, []) if r[0] not in claimed]
                if len(candidates) != 1:
                    continue
                row = candidates[0]
                claimed.add(row[0])
            _, _, _, tmdb_id, m_title, m_year, m_genre = row
            if not (movie.manual_title or movie.manual_genre):
                movie.manual_title, movie.manual_year, movie.manual_genre = m_title, m_year, m_genre
            if tmdb_id:
                cached = data.get(tmdb_id)
                if cached:
                    match = MovieMatch.from_dict(json.loads(cached[0]))
                    match.fetched = cached[1]
                    movie.match = match
                    movie.status = "Riconosciuto"
                    done.append(i)
                else:
                    stale[i] = tmdb_id
        return done, stale

    # ------------------------------------------------------------- scrittura
    def save(self, movies: Iterable[MovieFile], prune_missing: bool = False) -> None:
        """Salva i film riconosciuti o con scelte manuali ai loro percorsi attuali.

        prune_missing: dopo un'analisi completa della radice, toglie le voci dei file
        che non esistono più (cancellati o portati altrove).
        """
        now = time.time()
        rows, tmdb_rows, current = [], [], set()
        for m in movies:
            rel = self._rel(m.path)
            if rel is None:
                continue
            current.add(rel.lower())
            if not (m.match or m.is_manual):
                continue
            rows.append((rel.lower(), rel, m.size, m.match.tmdb_id if m.match else None,
                         m.manual_title, m.manual_year, m.manual_genre, now))
            if m.match:
                fetched = m.match.fetched or now
                data = {k: v for k, v in m.match.to_dict().items() if k != "fetched"}
                tmdb_rows.append((m.match.tmdb_id, json.dumps(data, ensure_ascii=False), fetched))

        def write(c: sqlite3.Connection):
            # Le voci rimaste al vecchio percorso dopo uno spostamento
            if prune_missing:
                stale = [k for (k,) in c.execute("SELECT key FROM film") if k not in current]
            else:
                stale = [k for k, p in c.execute("SELECT key, path FROM film")
                         if k not in current and not (self.root / p).exists()]
            c.executemany("DELETE FROM film WHERE key = ?", [(k,) for k in stale])
            c.executemany(
                "INSERT OR REPLACE INTO film (key, path, size, tmdb_id, manual_title, manual_year, "
                "manual_genre, updated) VALUES (?, ?, ?, ?, ?, ?, ?, ?)", rows)
            # Si tiene la data di scaricamento più recente (mai allungata artificialmente)
            c.executemany(
                "INSERT INTO tmdb (tmdb_id, data, fetched) VALUES (?, ?, ?) "
                "ON CONFLICT(tmdb_id) DO UPDATE SET data = excluded.data, fetched = excluded.fetched "
                "WHERE excluded.fetched >= tmdb.fetched", tmdb_rows)
            c.execute("DELETE FROM tmdb WHERE tmdb_id NOT IN (SELECT tmdb_id FROM film WHERE tmdb_id IS NOT NULL)")

        self._run(write)

    def forget(self, movies: Iterable[MovieFile]) -> None:
        """Toglie dall'archivio i film non più riconosciuti né scelti a mano."""
        keys = [(rel.lower(),) for m in movies if not (m.match or m.is_manual) and (rel := self._rel(m.path))]
        if keys:
            self._run(lambda c: c.executemany("DELETE FROM film WHERE key = ?", keys))

    def remove(self, paths: Iterable[Path]) -> None:
        """Toglie dall'archivio i file eliminati."""
        keys = [(rel.lower(),) for p in paths if (rel := self._rel(p))]
        if keys:
            self._run(lambda c: c.executemany("DELETE FROM film WHERE key = ?", keys))

    def stats(self) -> dict[str, int]:
        result = self._run(lambda c: {
            "film": c.execute("SELECT COUNT(*) FROM film").fetchone()[0],
            "tmdb": c.execute("SELECT COUNT(*) FROM tmdb").fetchone()[0],
        })
        return result or {"film": 0, "tmdb": 0}
