"""Operazioni lunghe in background (analisi, applicazione, annullamento, locandine)."""

from __future__ import annotations

import threading
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path
from typing import Any, Callable

from PySide6.QtCore import QObject, QRunnable, QThread, QThreadPool, QTimer, Signal
from PySide6.QtGui import QImage

from .. import organizer
from ..library import Library
from ..organizer import OFFLINE_STATUS, SHORT_STATUS, MovieFile, numbered_shorts, set_title
from ..parser import (deleet_variants, folder_hint, loose_fallbacks, parse_filename, parse_short, title_fallbacks,
                      title_has_part)
from ..videoinfo import VideoInfo, read_video_info
from ..tmdb import LOONEY, InvalidKeyError, OfflineError, TMDbClient, looney_alias, title_likeness

# Riferimenti a tutti i thread avviati. Un QThread distrutto mentre gira ancora fa
# chiudere di colpo l'intera applicazione (qFatal), quindi li teniamo vivi qui finché
# non hanno davvero finito, invece di affidarci a self.worker = None.
_THREADS: list[QThread] = []


def start_thread(thread: QThread) -> QThread:
    _THREADS[:] = [t for t in _THREADS if not t.isFinished()]
    _THREADS.append(thread)
    thread.start()
    return thread


class _Throttle:
    """Lascia passare un aggiornamento ogni `interval` secondi (e sempre l'ultimo)."""

    def __init__(self, interval: float = 0.08):
        self.interval = interval
        self._last = 0.0

    def ready(self, done: int, total: int) -> bool:
        now = time.monotonic()
        if done >= total or now - self._last >= self.interval:
            self._last = now
            return True
        return False


def wait_all_threads(timeout_ms: int = 20000) -> None:
    for t in list(_THREADS):
        if isinstance(t, AnalyzeWorker):
            t.stop()
    for t in list(_THREADS):
        t.wait(timeout_ms)


def lookup_movie(client: TMDbClient, movie: MovieFile, offline: bool = False):
    """Cerca il film su TMDb (o, offline, solo nella cache: ritorna allora (trovato, film)).

    Con "Parte/Part/Pt N" nel nome si prova prima il titolo con la parte: se esiste un
    film che si chiama così (es. "… - Parte 1") è quello giusto, non un pezzo di file.
    """
    p = movie.parsed
    if movie.kind == "episode":
        return _lookup_series(client, movie, offline)
    if movie.local and movie.short_date:  # i corti con il giorno di uscita nel nome
        info = parse_short(movie.path.stem)
        found, match = client.short_match(p.title, info.original if info else "", movie.short_date, offline)
        return (found, match) if offline else match
    if p.ambiguous_part:
        if offline:
            found, match = client.cached_match(p.title_with_part, p.year)
        else:
            found, match = True, client.best_match(p.title_with_part, p.year)
        if found and match and (title_has_part(match.title, p.part) or title_has_part(match.original_title, p.part)):
            return (True, match) if offline else match
    # Ultimi tentativi: lettere camuffate ("G4rf1eld"), il titolo letto in altri modi
    # (senza numero d'ordine o parole in testa, le metà intorno a « - »…) e il titolo
    # scritto a mano dall'utente (così si scopre anche l'anno che nel nome manca)
    hint = folder_hint(movie.path)
    fallbacks = [(alt, p.year) for alt in deleet_variants(p.title)]
    try:
        folder_name = parse_filename(movie.path.parent.name).title
    except (AttributeError, ValueError):
        folder_name = None
    for alt in title_fallbacks(p.title, p.year, folder_name):
        fallbacks.append((alt, p.year))
        fallbacks += [(leet, p.year) for leet in deleet_variants(alt)]  # «Gr4v1ty 72» → «Gravity»
    if movie.manual_title and movie.manual_title.strip().lower() != p.title.lower():
        fallbacks.append((movie.manual_title.strip(), movie.manual_year))
    # la cartella conta subito per i file numerati di una raccolta («dragonball movies\05 …»)
    first_hint = hint if p.indexed else None
    if offline:
        found, match = client.cached_match(p.title, p.year, hint=first_hint)
        if match is None:
            for title, year in fallbacks:
                alt_found, alt_match = client.cached_match(title, year, hint=hint)
                alt_match = _plausible(_same_year(alt_match, p.year), title)
                if alt_match:
                    return alt_found, alt_match
        return found, match
    match = client.best_match(p.title, p.year, hint=first_hint)
    for title, year in fallbacks:
        if match is not None:
            break
        match = _plausible(_same_year(client.best_match(title, year, hint=hint), p.year), title)
    # l'inizio del titolo senza anno: solo se il risultato è quasi identico («Melissa P.»)
    for title in loose_fallbacks(p.title):
        if match is not None:
            break
        match = _plausible(_same_year(client.best_match(title, p.year, hint=hint), p.year), title, 0.85)
    # ultima prova: una miniserie TV («I Langolieri», 1995), solo se è proprio lei
    if match is None and p.title and len(p.title) >= 4:
        tv = client.best_match(p.title, p.year, media="tv")
        match = _plausible(_same_year(tv, p.year), p.title, 0.85) if p.year or len(p.title) >= 10 else None
    return match


def _status(movie: MovieFile) -> str:
    return "Riconosciuto" if movie.match else SHORT_STATUS if movie.local else "Non trovato"


def _plausible(match, query: str, minimum: float = 0.5):
    """Trovato con un tentativo di riserva: il titolo deve somigliare davvero a quello
    cercato (l'anno uguale da solo non basta: «mm The» non è «M.C. Escher»)."""
    if match is not None and title_likeness(query, match) < minimum:
        return None
    return match


def _same_year(match, year: int | None):
    """Trovato con un tentativo di riserva: se il file dice l'anno, deve tornare (±1).
    «Grano rosso sangue Runaway (2018)» non è «Grano rosso sangue» del 1984."""
    if match is not None and year and match.year and abs(match.year - year) > 1:
        return None
    return match


def _lookup_series(client: TMDbClient, movie: MovieFile, offline: bool):
    """La serie di un episodio: nome dal file o dalle cartelle, poi senza anno, lettere
    camuffate e infine il nome scritto a mano."""
    p = movie.parsed
    tries = []
    if p.title:
        tries.append((p.title, p.year))
        if p.year:
            tries.append((p.title, None))
        tries += [(alt, p.year) for alt in deleet_variants(p.title)]
    if movie.manual_title and movie.manual_title.strip().lower() != (p.title or "").lower():
        tries.append((movie.manual_title.strip(), movie.manual_year))
    found_any = False
    for title, year in tries:
        if offline:
            found, match = client.cached_match(title, year, media="tv")
            found_any = found_any or found
        else:
            match = client.best_match(title, year, media="tv")
        if match is not None:
            return (True, match) if offline else match
    return (found_any, None) if offline else None


class AnalyzeWorker(QThread):
    scanned = Signal(list)              # list[MovieFile]
    movie_updated = Signal(int)         # indice
    progress = Signal(int, int, str)
    failed = Signal(str)
    offline = Signal(int)               # film senza dati salvati
    write_blocked = Signal(str)         # "denied" / "readonly": i film non si potranno spostare
    backup_available = Signal(object)   # BackupInfo: archivio nuovo/rovinato, ma c'è una copia sul PC
    episodes_found = Signal(int)        # episodi di serie TV trovati e lasciati intatti
    done = Signal()

    def __init__(self, client: TMDbClient, root: Path, recursive: bool, existing: list[MovieFile] | None = None,
                 library: Library | None = None):
        super().__init__()
        self.client = client
        self.root = root
        self.recursive = recursive
        self.existing = existing  # se presente, ripete solo la ricerca
        self.orphans: list[Path] = []  # sottotitoli senza il loro video, da abbinare dopo
        self.library = library    # archivio sull'hard disk
        self._stop = threading.Event()

    def stop(self) -> None:
        self._stop.set()

    def run(self) -> None:
        try:
            if self.existing is None:
                self.progress.emit(0, 0, "Scansione della cartella…")
                episodes: list[Path] = []
                movies = organizer.scan_folder(self.root, self.recursive, self._stop.is_set, episodes,
                                               orphans=self.orphans)
                self.episodes_found.emit(len(episodes))
                for m in movies:
                    m.status = "Ricerca…"
                self.scanned.emit(movies)
                blocked = organizer.check_writable(self.root)
                if blocked:
                    self.write_blocked.emit(blocked)
            else:
                movies = self.existing
            if not movies or self._stop.is_set():
                return              # «done» parte dal finally, una volta sola

            # 1) l'archivio sull'hard disk: i film già noti compaiono subito, senza internet
            known: set[int] = set()
            stale: dict[int, int] = {}
            lib = self.library
            if lib is not None:
                self.progress.emit(0, 0, "Apro l'archivio della collezione…")
                lib.open()
                self.client.library_posters = lib.posters if lib.available else None
                if self.existing is None and lib.available:
                    if lib.is_empty():
                        found = lib.find_backup_for(movies)
                        if found is not None:
                            self.backup_available.emit(found)
                    loaded, stale = lib.load_into(movies)
                    known = set(loaded)
                    for i in loaded:
                        self.movie_updated.emit(i)

            try:
                self.client.genres(attempts=2)  # verifica la chiave prima di partire
            except OfflineError:
                self._run_offline(movies, known)
                self._unify_series(movies)
                self._fill_collections(movies, offline=True)
                self._fix_shorts(movies, offline=True)
                self._episode_titles(movies, offline=True)
                self._save_library(movies)
                self._read_video(movies)
                return
            TMDbClient.purge_expired_posters()  # termini TMDb: niente dati più vecchi di 6 mesi
            total = len(movies)
            completed = 0
            throttle = _Throttle()
            completed = len(known)
            with ThreadPoolExecutor(max_workers=8) as pool:
                futures = {
                    (pool.submit(self._refresh, m, stale[i]) if i in stale else pool.submit(self._lookup, m)): i
                    for i, m in enumerate(movies) if i not in known and not self._stop.is_set()
                }
                for fut in as_completed(futures):
                    idx = futures[fut]
                    try:
                        fut.result()
                    except InvalidKeyError as exc:
                        self._stop.set()
                        self.failed.emit(str(exc))
                        pool.shutdown(cancel_futures=True)
                        break
                    except Exception as exc:  # noqa: BLE001 - un film non deve fermare gli altri
                        movies[idx].status = "Errore"
                        movies[idx].error = str(exc) or exc.__class__.__name__
                    completed += 1
                    self.movie_updated.emit(idx)
                    if throttle.ready(completed, total):
                        self.progress.emit(completed, total, f"Riconoscimento film {completed}/{total}")
                    if completed % 250 == 0:
                        self.client.save_cache()  # un'analisi interrotta non perde il lavoro fatto
            self._unify_series(movies)
            self._fill_collections(movies)
            self._fix_shorts(movies)
            self._episode_titles(movies)
            self.client.save_cache()
            self._save_library(movies)
            self._read_video(movies)
            self._fetch_posters(movies)
        except Exception as exc:  # noqa: BLE001 - l'interfaccia deve sempre sbloccarsi
            self.failed.emit(str(exc) or exc.__class__.__name__)
        finally:
            self.done.emit()

    @staticmethod
    def _unify_series(movies: list[MovieFile]) -> None:
        """Tutti gli episodi di una serie condividono gli stessi dati (una chiamata a TMDb
        per serie, non per episodio), unendo le stagioni già note."""
        shows: dict[int, object] = {}
        for m in movies:
            if m.kind != "episode" or not m.match:
                continue
            canon = shows.setdefault(m.match.tmdb_id, m.match)
            if canon is not m.match:
                if m.match.seasons:
                    canon.seasons = {**(m.match.seasons or {}), **(canon.seasons or {})}
                if m.match.similar is not None and canon.similar is None:
                    canon.directors, canon.similar, canon.trailer = m.match.directors, m.match.similar, m.match.trailer
                    canon.trailer_lang, canon.sport = m.match.trailer_lang, m.match.sport
                    canon.collection_checked, canon.season_counts = True, m.match.season_counts
                m.match = canon

    def _episode_titles(self, movies: list[MovieFile], offline: bool = False) -> None:
        """Titoli italiani degli episodi: una richiesta per stagione, poi salvati."""
        needed: dict[tuple[int, int], list[MovieFile]] = {}
        for m in movies:
            if m.kind == "episode" and m.match and m.episode and m.episode.season is not None and m.episode.episodes:
                needed.setdefault((m.match.tmdb_id, m.episode.season), []).append(m)
        if not needed or self._stop.is_set():
            return
        throttle = _Throttle()
        for n, ((_, season), eps) in enumerate(needed.items(), 1):
            if self._stop.is_set():
                break
            try:
                listing = self.client.season_episodes(eps[0].match, season, offline=offline)
            except InvalidKeyError:
                break
            if listing is not None:
                titles = {num: name for num, name, _ in listing}
                for m in eps:
                    m.episode_title = titles.get(m.episode.episodes[0])
            if throttle.ready(n, len(needed)):
                self.progress.emit(n, len(needed), f"Titoli degli episodi {n}/{len(needed)}")

    def _fill_collections(self, movies: list[MovieFile], offline: bool = False) -> None:
        """Saghe: una chiamata a TMDb per film, una volta sola (poi resta in cache/archivio)."""
        todo = [m for m in movies if m.match and not m.match.complete]
        if not todo or self._stop.is_set():
            return
        if offline:
            for m in todo:
                self.client.fill_collection(m.match, offline=True)
            return
        throttle = _Throttle()
        with ThreadPoolExecutor(max_workers=8) as pool:
            futures = [pool.submit(self.client.fill_collection, m.match) for m in todo]
            for n, fut in enumerate(as_completed(futures), 1):
                if self._stop.is_set():
                    pool.shutdown(cancel_futures=True)
                    break
                try:
                    fut.result()
                except InvalidKeyError:
                    pool.shutdown(cancel_futures=True)
                    break
                except Exception:  # noqa: BLE001 - la saga è un di più
                    pass
                if throttle.ready(n, len(todo)):
                    self.progress.emit(n, len(todo), f"Cerco saghe e registi {n}/{len(todo)}")

    def _fix_shorts(self, movies: list[MovieFile], offline: bool = False) -> None:
        """In una raccolta numerata di corti («1_01 Il coniglio di Siviglia», «1_02 …») ogni file è
        un corto dello stesso studio: chi ha preso un altro film si cerca solo fra quelli. Se non
        si trova resta senza locandina, invece di averne una a caso."""
        for studio, members in numbered_shorts(movies):
            for movie in members:
                if self._stop.is_set():
                    return
                before = movie.match
                movie.short_set = studio
                title = set_title(movie)
                right = before is not None and before.is_short and before.studio == studio
                if right and looney_alias(title) in (None, before.tmdb_id):
                    continue
                try:
                    match = (self.client.looney_short(title, offline) if studio == LOONEY
                             else None if offline else self.client.studio_short(title, studio))
                except InvalidKeyError:
                    return
                except Exception:  # noqa: BLE001 - rete assente: resta il riconoscimento di prima
                    continue
                if match is None and (offline or right or (
                        before is not None and before.is_short and title_likeness(title, before) >= 0.9)):
                    continue  # un corto di un altro studio con proprio quel titolo
                movie.match = match
                movie.status = "Riconosciuto" if match else "Non trovato"
                self.movie_updated.emit(movies.index(movie))

    def _read_video(self, movies: list[MovieFile]) -> None:
        """Qualità, durata e lingue dal file video: dall'archivio se già lette (anche
        dopo una rinomina), altrimenti lette ora, qualche file alla volta."""
        lib = self.library if self.library is not None and self.library.available else None
        cached = lib.get_media(m.media_key for m in movies) if lib else {}
        todo = []
        for idx, m in enumerate(movies):
            data = cached.get(m.media_key)
            if data is not None:
                m.video = VideoInfo.from_dict(data)
                self.movie_updated.emit(idx)
            else:
                todo.append(idx)
        if not todo or self._stop.is_set():
            return
        throttle = _Throttle()
        fresh: dict[str, dict] = {}
        with ThreadPoolExecutor(max_workers=4) as pool:
            futures = {pool.submit(read_video_info, movies[i].path): i for i in todo}
            for n, fut in enumerate(as_completed(futures), 1):
                if self._stop.is_set():
                    pool.shutdown(cancel_futures=True)
                    break
                idx = futures[fut]
                info = fut.result()
                if info is not None:
                    movies[idx].video = info
                    fresh[movies[idx].media_key] = info.to_dict()
                    self.movie_updated.emit(idx)
                if throttle.ready(n, len(todo)):
                    self.progress.emit(n, len(todo), f"Leggo qualità e audio dei file {n}/{len(todo)}")
                if lib and len(fresh) >= 50:
                    lib.save_media(fresh)
                    fresh = {}
        if lib:
            lib.save_media(fresh)

    def _save_library(self, movies: list[MovieFile]) -> None:
        if self.library is not None and self.library.available and not self._stop.is_set():
            self.progress.emit(0, 0, "Salvo l'archivio della collezione…")
            self.library.save(movies, prune_missing=self.recursive and self.existing is None)
            self.library.backup()  # copia dei dati dell'utente sul PC (solo se è cambiato qualcosa)

    def _fetch_posters(self, movies: list[MovieFile]) -> None:
        """Copia le locandine nell'archivio sull'hard disk, per vederle anche offline."""
        if self.library is None or not self.library.available:
            return
        paths = list(dict.fromkeys(m.match.poster_path for m in movies if m.match and m.match.poster_path))
        if not paths:
            return
        throttle = _Throttle()
        with ThreadPoolExecutor(max_workers=6) as pool:
            futures = [pool.submit(self.client.poster, p, "w342") for p in paths]
            for n, _ in enumerate(as_completed(futures), 1):
                if self._stop.is_set():
                    pool.shutdown(cancel_futures=True)
                    break
                if throttle.ready(n, len(paths)):
                    self.progress.emit(n, len(paths), f"Locandine sull'hard disk {n}/{len(paths)}")

    def _refresh(self, movie: MovieFile, tmdb_id: int) -> None:
        """Film già riconosciuto in passato: si riscaricano i dati tramite l'ID."""
        if self._stop.is_set():
            return
        match = self.client.tv_details(-tmdb_id) if tmdb_id < 0 else self.client.details(tmdb_id)
        if match is None:
            self._lookup(movie)
            return
        movie.match = match
        movie.status = "Riconosciuto"

    def _run_offline(self, movies: list[MovieFile], known: set[int] = frozenset()) -> None:
        """Senza internet: solo i riconoscimenti già salvati; gli altri film non si toccano."""
        for idx, movie in enumerate(movies):
            if idx in known:
                continue
            found, match = lookup_movie(self.client, movie, offline=True)
            if found:
                movie.match = match
                movie.status = _status(movie)
            elif movie.local:
                movie.status = SHORT_STATUS
            else:
                movie.status = OFFLINE_STATUS
            self.movie_updated.emit(idx)
        self.offline.emit(sum(1 for m in movies if m.status == OFFLINE_STATUS))

    def _lookup(self, movie: MovieFile) -> None:
        if self._stop.is_set():
            return
        movie.match = lookup_movie(self.client, movie)
        movie.status = _status(movie)


class ApplyWorker(QThread):
    progress = Signal(int, int, str)
    finished_with = Signal(object, int)  # log path, errori

    def __init__(self, movies: list[MovieFile], root: Path):
        super().__init__()
        self.movies = movies
        self.root = root

    def run(self) -> None:
        throttle = _Throttle()

        def cb(i: int, total: int, movie: MovieFile) -> None:
            if throttle.ready(i, total):
                self.progress.emit(i, total, f"Si gira… {i}/{total}  {movie.target.name if movie.target else ''}")

        log = None
        try:
            log = organizer.apply(self.movies, self.root, cb)
        except Exception as exc:  # noqa: BLE001
            import logging

            logging.getLogger(__name__).exception("Errore durante l'applicazione")
            for m in self.movies:
                if m.status not in ("Fatto", "Errore") and m.target and m.target != m.path and m.selected:
                    m.status, m.error = "Errore", str(exc)
        errors = sum(1 for m in self.movies if m.status == "Errore")
        self.finished_with.emit(log, errors)


class UndoWorker(QThread):
    progress = Signal(int, int, str)
    finished_with = Signal(int, list)

    def __init__(self, log_path: Path):
        super().__init__()
        self.log_path = log_path

    def run(self) -> None:
        throttle = _Throttle()

        def cb(i: int, total: int) -> None:
            if throttle.ready(i, total):
                self.progress.emit(i, total, f"Riavvolgo il nastro… {i}/{total}")

        try:
            restored, errors = organizer.undo(self.log_path, cb)
        except Exception as exc:  # noqa: BLE001
            restored, errors = 0, [str(exc) or exc.__class__.__name__]
        self.finished_with.emit(restored, errors)


class CallWorker(QThread):
    """Esegue una funzione qualsiasi in background."""

    result = Signal(object)
    error = Signal(str)

    def __init__(self, fn: Callable[[], Any]):
        super().__init__()
        self.fn = fn

    def run(self) -> None:
        try:
            self.result.emit(self.fn())
        except Exception as exc:  # noqa: BLE001 - mostriamo l'errore all'utente
            self.error.emit(str(exc) or exc.__class__.__name__)


# ------------------------------------------------------------------ Locandine
class _PosterSignals(QObject):
    loaded = Signal(str, QImage)


class _PosterTask(QRunnable):
    def __init__(self, client: TMDbClient, poster_path: str, size: str, signals: _PosterSignals):
        super().__init__()
        self.client, self.poster_path, self.size, self.signals = client, poster_path, size, signals

    def run(self) -> None:
        file = self.client.poster(self.poster_path, self.size)
        image = QImage(str(file)) if file else QImage()
        self.signals.loaded.emit(f"{self.size}{self.poster_path}", image)


class PosterLoader(QObject):
    """Scarica le locandine una volta sola; emette loaded(chiave, immagine)."""

    loaded = Signal(str, QImage)

    def __init__(self, parent: QObject | None = None):
        super().__init__(parent)
        self.client: TMDbClient | None = None
        self.pool = QThreadPool()
        self.pool.setMaxThreadCount(6)
        self._pending: set[str] = set()
        self._images: dict[str, QImage] = {}
        self._signals = _PosterSignals()
        self._signals.loaded.connect(self._on_loaded)

    def request(self, poster_path: str, size: str = "w342") -> None:
        key = f"{size}{poster_path}"
        if not self.client:
            return
        if key in self._images:
            image = self._images[key]
            QTimer.singleShot(0, lambda: self.loaded.emit(key, image))
            return
        if key in self._pending:
            return
        self._pending.add(key)
        self.pool.start(_PosterTask(self.client, poster_path, size, self._signals))

    def _on_loaded(self, key: str, image: QImage) -> None:
        self._pending.discard(key)
        if key.startswith("w92"):
            self._images[key] = image  # le miniature servono di nuovo nella ricerca manuale
        self.loaded.emit(key, image)
