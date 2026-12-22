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
import hashlib
import shutil
import threading
import time
import uuid
from dataclasses import dataclass
from pathlib import Path
from typing import Iterable

from .config import app_data_dir

from .organizer import FILM_DIR, MovieFile, apply_manual_kind, manual_kind_code, set_manual_kind_code
from .tmdb import CACHE_MAX_AGE, MovieMatch

_log = logging.getLogger(__name__)

LIBRARY_DIR = ".reorderfilm"
DB_NAME = "collezione.db"
SCHEMA_VERSION = 1
BACKUP_KEEP = 10  # copie di sicurezza conservate per ogni collezione


def backup_root() -> Path:
    return app_data_dir() / "backup"


@dataclass
class BackupInfo:
    path: Path
    collection_id: str
    created: float
    films: int
    root: str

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
    updated      REAL NOT NULL,
    manual_kind  TEXT                -- scelta a mano: "film" o "episode:stagione:episodio"
);
CREATE INDEX IF NOT EXISTS film_size ON film(size);
CREATE TABLE IF NOT EXISTS media (     -- letto dal file: qualità, durata, lingue (dati dell'utente)
    mkey TEXT PRIMARY KEY,              -- dimensione:data di modifica (resta uguale se si sposta)
    data TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS series_pref (   -- scelte dell'utente per una serie
    tv_id INTEGER PRIMARY KEY,
    ep_order TEXT NOT NULL                  -- "tmdb" o "ita" (numerazione italiana)
);
CREATE TABLE IF NOT EXISTS lists (         -- liste personali dell'utente («Preferiti», «Natale»…)
    name    TEXT PRIMARY KEY,
    created REAL NOT NULL
);
CREATE TABLE IF NOT EXISTS list_items (
    name  TEXT NOT NULL,                    -- la lista
    item  TEXT NOT NULL,                    -- "tmdb:680", "tmdb:-1396" (serie) o "file:percorso"
    added REAL NOT NULL,
    PRIMARY KEY (name, item)
);
CREATE TABLE IF NOT EXISTS progress (     -- lettore integrato: dove sei arrivato (dati dell'utente)
    mkey     TEXT PRIMARY KEY,              -- dimensione:data di modifica (resta uguale se si sposta)
    position INTEGER NOT NULL,              -- millisecondi
    duration INTEGER NOT NULL,
    updated  REAL NOT NULL,
    watched  INTEGER NOT NULL DEFAULT 0     -- 1 = visto fino in fondo
);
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


def db_id(match: MovieMatch) -> int:
    """Film e serie hanno numerazioni separate su TMDb: nell'archivio le serie sono
    salvate con l'ID negativo, così Breaking Bad (serie 1396) non si confonde con il film 1396."""
    return -match.tmdb_id if match.is_tv else match.tmdb_id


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
            new_db = not (self.dir / DB_NAME).exists()
            self.posters.mkdir(parents=True, exist_ok=True)
            if created:
                _hide(self.dir)
            conn = self._connect()
            if new_db:
                self._migrate_from_film_folder(conn)
            conn.execute("INSERT OR IGNORE INTO meta VALUES ('schema', ?)", (str(SCHEMA_VERSION),))
            # Impronta della collezione: lega le copie di sicurezza a questo disco
            conn.execute("INSERT OR IGNORE INTO meta VALUES ('collection_id', ?)", (uuid.uuid4().hex,))
            conn.commit()
            self._conn = conn
        except (sqlite3.Error, OSError) as exc:
            _log.warning("Archivio non disponibile in %s: %s", self.dir, exc)
            self._conn = None
            return False
        self.purge_expired()
        return True

    def _migrate_from_film_folder(self, conn: sqlite3.Connection) -> None:
        """Prima della 3.0 l'archivio stava nella cartella dei film (E:\\Film). Ora la
        collezione è la cartella che contiene «Film» e «Serie TV» (E:\\): si portano
        qui i dati, con i percorsi aggiornati, e anche le locandine."""
        old_dir = self.root / FILM_DIR / LIBRARY_DIR
        old_db = old_dir / DB_NAME
        if not old_db.is_file():
            return
        try:
            with sqlite3.connect(str(old_db)) as old:
                meta = old.execute("SELECT k, v FROM meta").fetchall()
                films = old.execute("SELECT key, path, size, tmdb_id, manual_title, manual_year, manual_genre, "
                                    "updated FROM film").fetchall()
                tmdb = old.execute("SELECT tmdb_id, data, fetched FROM tmdb").fetchall()
                try:
                    media = old.execute("SELECT mkey, data FROM media").fetchall()
                except sqlite3.Error:
                    media = []
            old.close()
            prefix = FILM_DIR + "/"
            conn.executemany("INSERT OR REPLACE INTO meta VALUES (?, ?)", meta)
            conn.executemany("INSERT OR REPLACE INTO film (key, path, size, tmdb_id, manual_title, manual_year, manual_genre, updated) VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
                             [((prefix + k).lower(), prefix + p, *rest) for k, p, *rest in films])
            conn.executemany("INSERT OR REPLACE INTO tmdb VALUES (?, ?, ?)", tmdb)
            conn.executemany("INSERT OR REPLACE INTO media VALUES (?, ?)", media)
            conn.commit()
            for poster in (old_dir / "posters").glob("*"):
                dest = self.posters / poster.name
                if not dest.exists():
                    shutil.copy2(poster, dest)
            _log.warning("Archivio trasferito da %s (%d film)", old_dir, len(films))
        except (sqlite3.Error, OSError) as exc:
            _log.warning("Trasferimento dell'archivio da %s non riuscito: %s", old_dir, exc)

    def _connect(self) -> sqlite3.Connection:
        path = self.dir / DB_NAME
        try:
            conn = sqlite3.connect(str(path), timeout=10, check_same_thread=False)
            conn.executescript(_SCHEMA)
            _add_missing_columns(conn)
            return conn
        except sqlite3.DatabaseError as exc:
            if "not a database" not in str(exc) and "malformed" not in str(exc):
                raise
        # Archivio rovinato: lo si mette da parte e se ne crea uno nuovo (poi si può
        # ripristinare una copia di sicurezza)
        _log.warning("Archivio rovinato in %s: messo da parte", path)
        try:
            conn.close()
        except (sqlite3.Error, UnboundLocalError):
            pass
        path.replace(path.with_name(f"collezione-rovinato-{time.strftime('%Y%m%d_%H%M%S')}.db"))
        conn = sqlite3.connect(str(path), timeout=10, check_same_thread=False)
        conn.executescript(_SCHEMA)
        _add_missing_columns(conn)
        return conn

    @property
    def collection_id(self) -> str | None:
        row = self._run(lambda c: c.execute("SELECT v FROM meta WHERE k = 'collection_id'").fetchone())
        return row[0] if row else None

    def is_empty(self) -> bool:
        return not self._run(lambda c: c.execute("SELECT COUNT(*) FROM film").fetchone()[0])

    # ------------------------------------------------------ copie di sicurezza
    def _film_rows(self) -> list[tuple]:
        return self._run(lambda c: c.execute(
            "SELECT key, path, size, tmdb_id, manual_title, manual_year, manual_genre, updated, manual_kind "
            "FROM film ORDER BY key").fetchall()) or []

    def _list_rows(self) -> tuple[list[tuple], list[tuple]]:
        got = self._run(lambda c: (c.execute("SELECT name, created FROM lists ORDER BY name").fetchall(),
                                   c.execute("SELECT name, item, added FROM list_items ORDER BY name, item").fetchall()))
        return got or ([], [])

    def _progress_rows(self) -> list[tuple]:
        return self._run(lambda c: c.execute(
            "SELECT mkey, position, duration, updated, watched FROM progress ORDER BY mkey").fetchall()) or []

    # ------------------------------------------------------- liste personali
    def list_key(self, movie: MovieFile) -> str | None:
        """Come si riconosce un titolo nelle liste: dall'ID di TMDb (resta uguale anche
        se il file viene rinominato o spostato), altrimenti dal percorso del file."""
        if movie.match:
            return f"tmdb:{db_id(movie.match)}"
        rel = self._rel(movie.path)
        return f"file:{rel.lower()}" if rel else None

    def lists(self) -> dict[str, list[str]]:
        """{lista: [titoli, dal più recente]}, le liste nell'ordine di creazione."""
        def read(c: sqlite3.Connection):
            out = {name: [] for (name,) in c.execute("SELECT name FROM lists ORDER BY created, name")}
            for name, item in c.execute("SELECT name, item FROM list_items ORDER BY added DESC"):
                out.setdefault(name, []).append(item)
            return out
        return self._run(read) or {}

    def create_list(self, name: str) -> None:
        self._run(lambda c: c.execute("INSERT OR IGNORE INTO lists VALUES (?, ?)", (name, time.time())))

    def delete_list(self, name: str) -> None:
        def write(c: sqlite3.Connection):
            c.execute("DELETE FROM lists WHERE name = ?", (name,))
            c.execute("DELETE FROM list_items WHERE name = ?", (name,))
        self._run(write)

    def rename_list(self, old: str, new: str) -> None:
        def write(c: sqlite3.Connection):
            c.execute("UPDATE lists SET name = ? WHERE name = ?", (new, old))
            c.execute("UPDATE OR REPLACE list_items SET name = ? WHERE name = ?", (new, old))
        self._run(write)

    def set_in_list(self, name: str, items: Iterable[str], present: bool) -> None:
        rows = [(name, item, time.time()) for item in items if item]

        def write(c: sqlite3.Connection):
            if present:
                c.execute("INSERT OR IGNORE INTO lists VALUES (?, ?)", (name, time.time()))
                c.executemany("INSERT OR IGNORE INTO list_items VALUES (?, ?, ?)", rows)
            else:
                c.executemany("DELETE FROM list_items WHERE name = ? AND item = ?", [r[:2] for r in rows])
        self._run(write)

    def backup(self) -> Path | None:
        """Copia sul PC i dati dell'utente (quali film sono i file, scelte manuali, liste,
        film visti e punto raggiunto nel lettore).

        Niente dati TMDb (si riscaricano dall'ID e scadono dopo 6 mesi), niente video.
        Una nuova copia solo se qualcosa è cambiato; si tengono le ultime BACKUP_KEEP.
        """
        cid = self.collection_id
        rows = self._film_rows()
        lists, items = self._list_rows()
        progress = self._progress_rows()
        if not cid or not (rows or items or progress):
            return None
        # il punto raggiunto conta al minuto: pochi secondi in più non fanno una copia nuova
        seen = [(k, p // 60000, d // 60000, w) for k, p, d, _u, w in progress]
        digest = hashlib.sha1(repr(([r[:7] + r[8:] for r in rows], lists, [i[:2] for i in items], seen))
                              .encode("utf-8")).hexdigest()
        folder = backup_root() / cid
        try:
            folder.mkdir(parents=True, exist_ok=True)
            existing = sorted(folder.glob("collezione-*.db"))
            if existing and _backup_digest(existing[-1]) == digest:
                return existing[-1]  # niente di nuovo da salvare
            # data e millisecondi: l'ordine alfabetico dei nomi è quello cronologico
            ms = int(time.time() * 1000)
            while True:
                stamp = time.strftime("%Y%m%d-%H%M%S", time.localtime(ms / 1000))
                dest = folder / f"collezione-{stamp}-{ms % 1000:03d}.db"
                if not dest.exists() and (not existing or dest.name > existing[-1].name):
                    break
                ms += 1
            with sqlite3.connect(str(dest)) as out:
                out.executescript(_SCHEMA)
                out.executemany("INSERT INTO meta VALUES (?, ?)", [
                    ("collection_id", cid), ("root", str(self.root)), ("created", str(time.time())),
                    ("digest", digest), ("schema", str(SCHEMA_VERSION)),
                ])
                out.executemany("INSERT INTO film VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)", rows)
                out.executemany("INSERT INTO lists VALUES (?, ?)", lists)
                out.executemany("INSERT INTO list_items VALUES (?, ?, ?)", items)
                out.executemany("INSERT INTO progress VALUES (?, ?, ?, ?, ?)", progress)
            out.close()
            for old in sorted(folder.glob("collezione-*.db"))[:-BACKUP_KEEP]:
                old.unlink(missing_ok=True)
            return dest
        except (sqlite3.Error, OSError) as exc:
            _log.warning("Copia di sicurezza non riuscita: %s", exc)
            return None

    def backups(self) -> list[BackupInfo]:
        """Le copie di questa collezione, dalla più recente."""
        cid = self.collection_id
        return [b for b in list_backups() if b.collection_id == cid] if cid else []

    def find_backup_for(self, movies: list[MovieFile]) -> BackupInfo | None:
        """Per un archivio nuovo o rovinato: la copia (di qualsiasi collezione) che
        conosce la maggior parte dei file presenti, se almeno metà."""
        present = {rel.lower() for m in movies if (rel := self._rel(m.path))}
        sizes = {m.size for m in movies}
        best, best_score = None, 0.0
        seen: set[str] = set()
        for info in list_backups():  # dalla più recente: per collezione basta la prima
            if info.collection_id in seen:
                continue
            seen.add(info.collection_id)
            try:
                with sqlite3.connect(str(info.path)) as con:
                    rows = con.execute("SELECT key, size FROM film").fetchall()
                con.close()
            except sqlite3.Error:
                continue
            if not rows:
                continue
            known = sum(1 for key, size in rows if key in present or size in sizes)
            score = known / len(rows)
            if known and score > best_score:
                best, best_score = info, score
        return best if best is not None and best_score >= 0.5 else None

    def restore(self, info: BackupInfo) -> int:
        """Rimette i dati dell'utente di una copia. Prima salva quelli attuali, così
        anche il ripristino si può annullare. Ritorna quanti film ha ripristinato."""
        self.backup()
        with sqlite3.connect(str(info.path)) as src:
            # le copie fatte prima della 3.4 non hanno la colonna manual_kind
            kind = "manual_kind" if _has_column(src, "film", "manual_kind") else "NULL"
            rows = src.execute(
                "SELECT key, path, size, tmdb_id, manual_title, manual_year, manual_genre, updated, "
                f"{kind} FROM film"
            ).fetchall()
            has_lists = _has_table(src, "lists")
            lists = src.execute("SELECT name, created FROM lists").fetchall() if has_lists else []
            items = src.execute("SELECT name, item, added FROM list_items").fetchall() if has_lists else []
            has_progress = _has_table(src, "progress")
            progress = src.execute("SELECT mkey, position, duration, updated, watched FROM progress").fetchall() \
                if has_progress else []
        src.close()

        def write(c: sqlite3.Connection):
            c.execute("DELETE FROM film")
            c.executemany("INSERT INTO film (key, path, size, tmdb_id, manual_title, manual_year, manual_genre, "
                          "updated, manual_kind) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)", rows)
            c.execute("INSERT OR REPLACE INTO meta VALUES ('collection_id', ?)", (info.collection_id,))
            if has_lists:  # le copie fatte prima della 3.5 non hanno le liste: si tengono quelle attuali
                c.execute("DELETE FROM lists")
                c.execute("DELETE FROM list_items")
                c.executemany("INSERT INTO lists VALUES (?, ?)", lists)
                c.executemany("INSERT INTO list_items VALUES (?, ?, ?)", items)
            if has_progress:  # le copie fatte prima della 4.10 non hanno i visti: si tengono quelli attuali
                c.execute("DELETE FROM progress")
                c.executemany("INSERT INTO progress VALUES (?, ?, ?, ?, ?)", progress)

        self._run(write)
        return len(rows)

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
                "SELECT key, path, size, tmdb_id, manual_title, manual_year, manual_genre, manual_kind FROM film")}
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
            if key is None or getattr(movie, "local", False):
                # i corti riconosciuti dal nome non prendono abbinamenti salvati prima (spesso
                # sbagliati: «Mm 03 05» era diventato «M3GAN 2.0»)
                continue
            row = films.get(key)
            if row is None:
                candidates = [r for r in orphans_by_size.get(movie.size, []) if r[0] not in claimed]
                if len(candidates) != 1:
                    continue
                row = candidates[0]
                claimed.add(row[0])
            _, _, _, tmdb_id, m_title, m_year, m_genre, m_kind = row
            if not (movie.manual_title or movie.manual_genre):
                movie.manual_title, movie.manual_year, movie.manual_genre = m_title, m_year, m_genre
            if movie.manual_kind is None and m_kind:
                set_manual_kind_code(movie, m_kind)
                apply_manual_kind(movie)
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
        rows, tmdb_rows, current, dropped = [], [], set(), []
        for m in movies:
            rel = self._rel(m.path)
            if rel is None:
                continue
            current.add(rel.lower())
            if getattr(m, "local", False):
                dropped.append((rel.lower(),))  # i corti: via le voci vecchie (abbinamenti sbagliati)
                continue
            kind = manual_kind_code(m)
            if m.short_set and not (m.match or m.is_manual or kind):
                dropped.append((rel.lower(),))  # corto non trovato: via l'abbinamento sbagliato di prima
                continue
            if not (m.match or m.is_manual or kind):
                continue
            rows.append((rel.lower(), rel, m.size, db_id(m.match) if m.match else None,
                         m.manual_title, m.manual_year, m.manual_genre, now, kind))
            if m.match:
                fetched = m.match.fetched or now
                data = {k: v for k, v in m.match.to_dict().items() if k != "fetched"}
                tmdb_rows.append((db_id(m.match), json.dumps(data, ensure_ascii=False), fetched))

        def write(c: sqlite3.Connection):
            # Le voci rimaste al vecchio percorso dopo uno spostamento
            if prune_missing:
                stale = [k for (k,) in c.execute("SELECT key FROM film") if k not in current]
            else:
                stale = [k for k, p in c.execute("SELECT key, path FROM film")
                         if k not in current and not (self.root / p).exists()]
            c.executemany("DELETE FROM film WHERE key = ?", [(k,) for k in stale])
            c.executemany("DELETE FROM film WHERE key = ?", dropped)
            c.executemany(
                "INSERT OR REPLACE INTO film (key, path, size, tmdb_id, manual_title, manual_year, "
                "manual_genre, updated, manual_kind) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)", rows)
            # Si tiene la data di scaricamento più recente (mai allungata artificialmente)
            c.executemany(
                "INSERT INTO tmdb (tmdb_id, data, fetched) VALUES (?, ?, ?) "
                "ON CONFLICT(tmdb_id) DO UPDATE SET data = excluded.data, fetched = excluded.fetched "
                "WHERE excluded.fetched >= tmdb.fetched", tmdb_rows)
            c.execute("DELETE FROM tmdb WHERE tmdb_id NOT IN (SELECT tmdb_id FROM film WHERE tmdb_id IS NOT NULL)")

        self._run(write)

    def forget(self, movies: Iterable[MovieFile]) -> None:
        """Toglie dall'archivio i film non più riconosciuti né scelti a mano."""
        keys = [(rel.lower(),) for m in movies if not (m.match or m.is_manual or m.manual_kind) and (rel := self._rel(m.path))]
        if keys:
            self._run(lambda c: c.executemany("DELETE FROM film WHERE key = ?", keys))

    # ----------------------------------------------------- qualità e lingue
    def get_media(self, keys: Iterable[str]) -> dict[str, dict]:
        wanted = list(set(keys))
        def read(c: sqlite3.Connection):
            found = {}
            for i in range(0, len(wanted), 500):
                chunk = wanted[i:i + 500]
                marks = ",".join("?" * len(chunk))
                found.update({k: json.loads(d) for k, d in c.execute(
                    f"SELECT mkey, data FROM media WHERE mkey IN ({marks})", chunk)})
            return found
        return self._run(read) or {}

    def save_media(self, items: dict[str, dict]) -> None:
        if items:
            self._run(lambda c: c.executemany("INSERT OR REPLACE INTO media VALUES (?, ?)",
                                              [(k, json.dumps(v)) for k, v in items.items()]))

    # ------------------------------------------------- lettore: punto raggiunto
    def progress(self) -> dict[str, tuple[int, int, float, bool]]:
        """{chiave del file: (posizione, durata, quando, visto)}."""
        rows = self._run(lambda c: c.execute(
            "SELECT mkey, position, duration, updated, watched FROM progress").fetchall()) or []
        return {k: (int(p), int(d), float(u), bool(w)) for k, p, d, u, w in rows}

    def set_progress(self, mkey: str, position: int, duration: int, watched: bool) -> None:
        self._run(lambda c: c.execute("INSERT OR REPLACE INTO progress VALUES (?, ?, ?, ?, ?)",
                                      (mkey, int(position), int(duration), time.time(), int(watched))))

    def clear_progress(self, keys: Iterable[str]) -> None:
        rows = [(k,) for k in keys]
        self._run(lambda c: c.executemany("DELETE FROM progress WHERE mkey = ?", rows))

    def series_prefs(self) -> dict[int, str]:
        return dict(self._run(lambda c: c.execute("SELECT tv_id, ep_order FROM series_pref").fetchall()) or [])

    def set_series_pref(self, tv_id: int, order: str) -> None:
        self._run(lambda c: c.execute("INSERT OR REPLACE INTO series_pref VALUES (?, ?)", (tv_id, order)))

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


def _has_table(conn: sqlite3.Connection, table: str) -> bool:
    return conn.execute("SELECT 1 FROM sqlite_master WHERE type = 'table' AND name = ?", (table,)).fetchone() is not None


def _has_column(conn: sqlite3.Connection, table: str, column: str) -> bool:
    return any(row[1] == column for row in conn.execute(f"PRAGMA table_info({table})"))


def _add_missing_columns(conn: sqlite3.Connection) -> None:
    """Archivi creati da versioni precedenti: si aggiungono le colonne nuove."""
    if not _has_column(conn, "film", "manual_kind"):
        conn.execute("ALTER TABLE film ADD COLUMN manual_kind TEXT")
        conn.commit()


def _backup_digest(path: Path) -> str | None:
    try:
        with sqlite3.connect(str(path)) as con:
            row = con.execute("SELECT v FROM meta WHERE k = 'digest'").fetchone()
        con.close()
        return row[0] if row else None
    except sqlite3.Error:
        return None


def list_backups() -> list[BackupInfo]:
    """Tutte le copie di sicurezza sul PC, dalla più recente."""
    result = []
    for path in backup_root().glob("*/collezione-*.db"):
        try:
            with sqlite3.connect(str(path)) as con:
                meta = dict(con.execute("SELECT k, v FROM meta").fetchall())
                films = con.execute("SELECT COUNT(*) FROM film").fetchone()[0]
            con.close()
            result.append(BackupInfo(path=path, collection_id=meta.get("collection_id", path.parent.name),
                                     created=float(meta.get("created", path.stat().st_mtime)),
                                     films=films, root=meta.get("root", "")))
        except (sqlite3.Error, OSError, ValueError):
            continue
    result.sort(key=lambda b: b.created, reverse=True)
    return result
