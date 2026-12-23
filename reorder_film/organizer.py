"""Scansione della cartella, piano di rinomina/spostamento, esecuzione e annullamento."""

from __future__ import annotations

import json
import logging
import os
import re
import shutil
import time
from collections import Counter
from dataclasses import dataclass, field
from pathlib import Path
from typing import Callable, Iterable

from .config import app_data_dir, undo_dir
from .parser import (
    SIDECAR_EXTENSIONS, VIDEO_EXTENSIONS, EpisodeInfo, ParsedName, is_extra, is_tv_episode,
    parse_episode, parse_filename, parse_path, parse_short,
    safe_filename, title_has_part,
)
from .tmdb import LOONEY, OTHER_SHORTS, SHORT_FILTERS, SHORT_GENRE, SHORT_MAX_MINUTES, MovieMatch
from .videoinfo import VideoInfo, media_key

_log = logging.getLogger(__name__)

UNMATCHED_FOLDER = "Da verificare"
# Le due cartelle principali della collezione
FILM_DIR = "Film"
SERIES_DIR = "Serie TV"
# Analizzato senza internet e mai riconosciuto prima: resta dov'è finché non si torna online
OFFLINE_STATUS = "Offline"
SHORT_STATUS = "Cortometraggio"   # riconosciuto dal nome del file, anche senza TMDb
SAMPLE_MAX_BYTES = 150 * 1024 * 1024


@dataclass
class MovieFile:
    path: Path
    parsed: ParsedName
    sidecars: list[Path] = field(default_factory=list)
    # sottotitoli trovati da soli in una cartella (nome del download) e abbinati a questo film
    extra_subs: list[Path] = field(default_factory=list)
    match: MovieMatch | None = None
    selected: bool = True
    status: str = "In attesa"
    error: str | None = None
    # scelte manuali dell'utente (titolo/anno valgono solo se TMDb non l'ha riconosciuto)
    manual_title: str | None = None
    manual_year: int | None = None
    manual_genre: str | None = None
    # Scelto a mano dalla ricerca: "episode" (con stagione ed episodio) o "film". Vale
    # anche quando il nome del file direbbe altro (es. «Bravo Dooby Doo» senza S01E08)
    manual_kind: str | None = None
    manual_season: int | None = None
    manual_episode: int | None = None
    # "Film parte 1" e "Film parte 2" nella stessa cartella: forse un film diviso in due file
    has_sibling_part: bool = False
    # Quante copie dello stesso film ci sono nella collezione (2+ = doppione)
    copies: int = 1
    # "film" oppure "episode" (episodio di una serie TV: match è la serie)
    kind: str = "film"
    episode: EpisodeInfo | None = None
    episode_title: str | None = None  # titolo italiano da TMDb (None = non noto)
    # Nell'app una serie è una sola locandina: quella del primo episodio ("rappresentante")
    series_rep: bool = False
    series_group: list = field(default_factory=list, repr=False, compare=False)
    # Dal file: quando è arrivato sul disco, data di modifica, qualità/durata/lingue
    added: float = 0.0
    mtime: float = 0.0
    video: VideoInfo | None = None
    # Un corto riconosciuto dal nome del file (Looney Tunes «LT_02_11_1946_…»): resta dov'è
    local: bool = False
    short_date: tuple | None = None   # (anno, mese, giorno) di uscita
    # La raccolta di corti in cui sta il file, capita dagli altri file: vale anche se TMDb non lo trova
    short_set: str | None = None
    # Dal catalogo: il film sta su un altro disco (il suo nome); None = disco aperto
    elsewhere: str | None = None
    disk_cid: str | None = None       # l'impronta di quel disco (la lettera può cambiare)
    known_size: int = 0               # dimensione ricordata, per quando il file non è raggiungibile
    disk_online: bool = False         # quel disco è collegato adesso (il film si può guardare)
    # calcolati dal piano
    target: Path | None = None

    @property
    def media_key(self) -> str:
        return media_key(self.size, self.mtime)

    @property
    def size(self) -> int:
        try:
            return self.path.stat().st_size
        except OSError:
            return self.known_size

    def display_title(self) -> str:
        if self.match:
            return self.match.title
        return self.manual_title or (set_title(self) if self.short_set else self.parsed.title)

    def display_year(self) -> int | None:
        if self.match and self.match.year:
            return self.match.year
        if self.manual_title:
            return self.manual_year
        return self.parsed.year

    def genre(self) -> str | None:
        """Genere principale: decide la cartella sull'hard disk."""
        if self.manual_genre:
            return self.manual_genre
        if self._short_by_nature():
            return SHORT_GENRE
        return self.match.genre if self.match else None

    def _short_by_nature(self) -> bool:
        """Un corto secondo il nome del file o la durata di TMDb. Se però il file dura molto di
        più, l'abbinamento è sbagliato: non è un corto."""
        if self.kind != "film":
            return False
        if self.local or (self.short_set and self.match is None and not self.manual_title):
            return True
        too_long = self.video is not None and self.video.duration_ms > SHORT_MAX_MINUTES * 1.5 * 60_000
        return self.match is not None and self.match.is_short and not too_long

    @property
    def is_short(self) -> bool:
        """Sta fra i Corti (anche perché l'utente ha scelto a mano il genere «Corti»)."""
        return self.kind == "film" and self.genre() == SHORT_GENRE

    @property
    def content(self) -> str:
        """La scheda del Cineportale in cui sta: "film", "short" (Corti) o "tv"."""
        return "tv" if self.kind == "episode" else "short" if self.is_short else "film"

    def short_group(self) -> str:
        """La raccolta di un corto: Looney Tunes, Disney, Pixar o gli altri."""
        if self.local:
            return LOONEY
        studio = self.match.studio if self.match else ""
        return studio if studio and studio != OTHER_SHORTS else self.short_set or OTHER_SHORTS

    def genres(self) -> list[str]:
        """I due generi del film (principale + secondario), usati dai filtri.

        Il file sta solo nella cartella del principale: niente doppioni sul disco.
        """
        if self.is_short:  # la categoria e la raccolta: così si filtra per «Corti Disney»
            return [SHORT_GENRE, self.short_group()]
        found = list(self.match.genres) if self.match else []
        if self.manual_genre:
            found = [self.manual_genre] + [g for g in found if g != self.manual_genre]
        return found[:2]

    @property
    def is_manual(self) -> bool:
        return bool(self.manual_genre or (self.manual_title and not self.match))

    @property
    def identified(self) -> bool:
        """Sappiamo cos'è: riconosciuto da TMDb, indicato a mano o un corto riconosciuto dal nome."""
        return self.match is not None or bool(self.manual_title) or self.local

    @property
    def needs_review(self) -> bool:
        return (not self.identified and not self.manual_genre and self.status in ("Non trovato", "Errore")
                and not self.elsewhere)  # i film degli altri dischi si sistemano dal loro disco


# ------------------------------------------------------------------ Scansione
def _is_sample(path: Path) -> bool:
    if is_extra(path.stem):
        return True  # «bonus 1.avi»: contenuti speciali, non film
    name = path.stem.lower()
    if "sample" in name or "trailer" in name:
        try:
            return path.stat().st_size < SAMPLE_MAX_BYTES
        except OSError:
            return True
    return False


def is_collection_root(root: Path) -> bool:
    """La cartella contiene già «Film» o «Serie TV»: è la radice della collezione."""
    try:
        return (root / FILM_DIR).is_dir() or (root / SERIES_DIR).is_dir()
    except OSError:
        return False


def _walk(root: Path, recursive: bool):
    """Le cartelle da esaminare. Nella radice di una collezione (per esempio un intero
    disco con «Film» e «Serie TV») solo quelle due più i file sciolti nella radice:
    le altre cartelle del disco (programmi, giochi…) non si toccano."""
    if not recursive:
        yield str(root), [], [e.name for e in os.scandir(root) if e.is_file()]
        return
    if not is_collection_root(root):
        yield from os.walk(root)
        return
    yield str(root), [], [e.name for e in os.scandir(root) if e.is_file()]
    for name in (FILM_DIR, SERIES_DIR):
        if (root / name).is_dir():
            yield from os.walk(root / name)


def scan_folder(root: Path, recursive: bool = True, should_stop: Callable[[], bool] = lambda: False,
                episodes: list[Path] | None = None, orphans: list[Path] | None = None) -> list[MovieFile]:
    """Film ed episodi di serie TV della cartella. Se si passa una lista in `episodes`,
    vi vengono elencati gli episodi trovati; in `orphans` i sottotitoli che non hanno un
    video con lo stesso nome nella loro cartella (da abbinare con adopt_orphan_subtitles)."""
    movies: list[MovieFile] = []
    for dirpath, dirnames, filenames in _walk(root, recursive):
        if should_stop():
            break
        # Le cartelle nascoste/di sistema non ci interessano
        dirnames[:] = [d for d in dirnames if not d.startswith((".", "$")) and d.lower() != "system volume information"]
        directory = Path(dirpath)
        videos: dict[str, MovieFile] = {}  # stem minuscolo -> film
        sidecar_names: list[str] = []
        for fname in filenames:
            ext = os.path.splitext(fname)[1].lower()
            if ext in SIDECAR_EXTENSIONS:
                sidecar_names.append(fname)
                continue
            if ext not in VIDEO_EXTENSIONS:
                continue
            path = directory / fname
            if _is_sample(path):
                continue
            short = parse_short(path.stem)
            info = None if short else parse_episode(path, root)
            if short is not None:
                # corto Looney Tunes / Merrie Melodies: titolo e giorno di uscita sono nel nome
                movie = MovieFile(path=path, parsed=ParsedName(title=short.title, year=short.year, part=None),
                                  local=True, status=SHORT_STATUS,
                                  short_date=(short.year, short.month, short.day))
            elif info is not None:
                if episodes is not None:
                    episodes.append(path)
                movie = MovieFile(path=path, parsed=ParsedName(title=info.series, year=info.year, part=None),
                                  kind="episode", episode=info)
            else:
                movie = MovieFile(path=path, parsed=parse_path(path))
            try:
                st = path.stat()
                # su Windows st_ctime è la data di creazione: quando il file è stato copiato qui
                movie.added, movie.mtime = st.st_ctime, st.st_mtime
            except OSError:
                pass
            videos[path.stem.lower()] = movie
            movies.append(movie)
        # "Film pt1" + "Film pt2" nella stessa cartella: candidati a essere un film in due file
        by_title: dict[str, set[int]] = {}
        for movie in videos.values():
            if movie.parsed.ambiguous_part:
                by_title.setdefault(movie.parsed.title.lower(), set()).add(movie.parsed.part)
        for movie in videos.values():
            if movie.parsed.ambiguous_part and len(by_title[movie.parsed.title.lower()]) > 1:
                movie.has_sibling_part = True
        # "Film.ita.srt" / "Film.forced.ita.srt" appartengono a "Film.mkv": si prova ogni
        # prefisso del nome fino a un punto (un dizionario, non un confronto con tutti i file)
        for fname in sidecar_names:
            low = fname.lower()
            cut = len(low)
            owner = None
            while owner is None:
                cut = low.rfind(".", 0, cut)
                if cut <= 0:
                    break
                owner = videos.get(low[:cut])
            if owner is not None:
                owner.sidecars.append(directory / fname)
            elif orphans is not None and os.path.splitext(low)[1] in SUBTITLE_EXTENSIONS:
                orphans.append(directory / fname)  # nessun video con lo stesso nome qui
    movies.sort(key=lambda m: m.path.name.lower())
    restore_manual(movies)
    return movies


# --------------------------------------------------------- Raccolte di corti
_NUMBERED = re.compile(r"^\d{1,2}[._ -]+\d{2}[._ -]+(?=[^\W\d])")
_BONUS = re.compile(r"[._ -]+bonus\s?\d*(?=[._ -]|$)", re.I)
_SHORT_MAX_BYTES = 700 * 1024 ** 2     # un corto non pesa di più: oltre è un film vero


def in_numbered_set(movie: MovieFile) -> bool:
    """Il nome è quello di una raccolta: «1_01_Titolo…», «2.04.Titolo…» o «Titolo.BONUS1…»."""
    return bool(_NUMBERED.match(movie.path.stem) or _BONUS.search(movie.path.stem))


def set_title(movie: MovieFile) -> str:
    """Il titolo senza i numeri della raccolta: «2 02 Un maritozzo» → «Un maritozzo»."""
    return re.sub(r"\s+bonus\s?\d*$", "", re.sub(r"^\d{1,2}\s+\d{2}\s+", "", movie.parsed.title), flags=re.I)


def short_folder(path: Path) -> str | None:
    """La raccolta secondo la cartella: «Film\\Corti\\Corti Disney\\…» → «Corti Disney»."""
    if path.parent.parent.name.lower() != SHORT_GENRE.lower():
        return None
    return next((name for name in SHORT_FILTERS[1:] if name.lower() == path.parent.name.lower()), None)


def numbered_shorts(movies: list[MovieFile]) -> list[tuple[str, list[MovieFile]]]:
    """Le raccolte numerate («1_01 …», «2_01 …» nella stessa cartella) fatte per almeno metà di
    corti di uno studio, e i file già nella cartella di una raccolta («Corti\\Corti Disney»):
    [(studio, file da controllare)]. Le scelte dell'utente non si toccano."""
    def ours(m: MovieFile) -> bool:
        return (not m.is_manual and not m.manual_title and not m.manual_kind and m.size <= _SHORT_MAX_BYTES)

    placed: dict[str, list[MovieFile]] = {}
    groups: dict[Path, list[MovieFile]] = {}
    for m in movies:
        if m.kind != "film" or m.elsewhere or m.local:
            continue
        folder = short_folder(m.path)
        if folder:
            # la cartella l'ha scelta l'app o l'utente: un corto di un altro studio però si sposta
            known = m.match.studio if m.match and m.match.is_short else ""
            if folder != OTHER_SHORTS and ours(m) and known in ("", OTHER_SHORTS, folder):
                placed.setdefault(folder, []).append(m)
        elif in_numbered_set(m):
            groups.setdefault(m.path.parent, []).append(m)
    result = list(placed.items())
    for members in groups.values():
        numbered = [m for m in members if _NUMBERED.match(m.path.stem)]
        studios = Counter(m.match.studio for m in numbered if m.match and m.match.is_short)
        studios.pop(OTHER_SHORTS, None)
        studio, n = studios.most_common(1)[0] if studios else ("", 0)
        if n < 5 or n < len(numbered) * 0.5:
            continue
        others = set(studios) - {studio}   # nella stessa cartella c'è anche una raccolta Disney
        result.append((studio, [m for m in members if ours(m) and not (m.match and m.match.is_short and m.match.studio in others)]))
    return result


# ------------------------------------------------------------ Scelte manuali
def _manual_path() -> Path:
    return app_data_dir() / "scelte_manuali.json"


def _load_manual() -> dict[str, dict]:
    try:
        return json.loads(_manual_path().read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def _save_manual(store: dict[str, dict]) -> None:
    try:
        _manual_path().write_text(json.dumps(store, ensure_ascii=False, indent=1), encoding="utf-8")
    except OSError:
        pass


def _manual_record(movie: MovieFile) -> dict | None:
    kind = manual_kind_code(movie)
    if not (movie.is_manual or kind):
        return None
    record = {"title": movie.manual_title, "year": movie.manual_year, "genre": movie.manual_genre}
    if kind:
        record["kind"] = kind
    return record


def manual_kind_code(movie: MovieFile) -> str | None:
    """La scelta film/episodio come testo da salvare: "film" o "episode:1:8"."""
    if movie.manual_kind == "episode" and movie.manual_season is not None and movie.manual_episode:
        return f"episode:{movie.manual_season}:{movie.manual_episode}"
    if movie.manual_kind == "film":
        return "film"
    return None


def set_manual_kind_code(movie: MovieFile, code: str | None) -> None:
    """Il contrario di manual_kind_code (un testo non valido non cambia nulla)."""
    if not code:
        return
    if code == "film":
        movie.manual_kind, movie.manual_season, movie.manual_episode = "film", None, None
        return
    parts = code.split(":")
    if len(parts) == 3 and parts[0] == "episode" and parts[1].isdigit() and parts[2].isdigit() and int(parts[2]) > 0:
        movie.manual_kind, movie.manual_season, movie.manual_episode = "episode", int(parts[1]), int(parts[2])


def apply_manual_kind(movie: MovieFile) -> None:
    """Applica la scelta fatta a mano: il file diventa un episodio (serie, stagione,
    episodio) oppure un film, qualunque cosa dica il nome."""
    if movie.manual_kind == "episode" and movie.manual_season is not None and movie.manual_episode:
        if movie.manual_title:
            series, year = movie.manual_title, movie.manual_year
        elif movie.match is not None and movie.match.is_tv:
            series, year = movie.match.title, movie.match.year
        else:
            series, year = movie.parsed.title, movie.parsed.year
        movie.kind = "episode"
        movie.episode = EpisodeInfo(series, year, movie.manual_season, [movie.manual_episode])
        movie.parsed = ParsedName(title=series, year=year, part=None)
        movie.has_sibling_part = False
    elif movie.manual_kind == "film" and movie.kind == "episode":
        movie.kind = "film"
        movie.episode = None
        movie.episode_title = None
        movie.parsed = parse_path(movie.path)


def remember_manual(movies: Iterable[MovieFile], extra_paths: dict[int, Path] | None = None) -> None:
    """Salva (o cancella) le scelte manuali, indicizzate per percorso del file."""
    store = _load_manual()
    for movie in movies:
        record = _manual_record(movie)
        paths = [movie.path] + ([extra_paths[id(movie)]] if extra_paths and id(movie) in extra_paths else [])
        for p in paths:
            key = str(p).lower()
            if record:
                store[key] = record
            else:
                store.pop(key, None)
    _save_manual(store)


def restore_manual(movies: Iterable[MovieFile]) -> None:
    store = _load_manual()
    if not store:
        return
    for movie in movies:
        record = store.get(str(movie.path).lower())
        if record:
            movie.manual_title = record.get("title")
            movie.manual_year = record.get("year")
            movie.manual_genre = record.get("genre")
            set_manual_kind_code(movie, record.get("kind"))
            apply_manual_kind(movie)


# ---------------------------------------------------------------------- Piano
def _exists(path: Path) -> bool:
    """Come Path.exists, ma un errore di accesso (disco di rete, permessi) conta come 'occupato'."""
    try:
        return path.exists()
    except OSError:
        return True


def split_part(movie: MovieFile) -> int | None:
    """Numero del pezzo se il film è diviso in più file, altrimenti None.

    CD/DVD/Disc sono sempre pezzi di file. "Parte/Part/Pt N" lo è solo se il film
    riconosciuto non ha quella parte nel titolo (come "Harry Potter e i Doni della
    Morte - Parte 1") e nella stessa cartella c'è l'altro pezzo.
    """
    p = movie.parsed
    if not p.part:
        return None
    if not p.ambiguous_part:
        return p.part
    if movie.match and (title_has_part(movie.match.title, p.part)
                        or title_has_part(movie.match.original_title, p.part)):
        return None
    if movie.manual_title and title_has_part(movie.manual_title, p.part):
        return None
    return p.part if movie.has_sibling_part else None


def film_name(movie: MovieFile) -> str:
    """"Titolo (Anno)", valido come nome di file o cartella."""
    title = movie.display_title()
    year = movie.display_year()
    return safe_filename(f"{title} ({year})" if year else title)


def new_base_name(movie: MovieFile) -> str:
    name = film_name(movie)
    part = split_part(movie)
    if part:
        name += f" - CD{part}"
    return safe_filename(name)


_SAGA_SUFFIX = re.compile(r"\s*[-–:]?\s*(?:la\s+)?(?:collezione|collection|saga|trilogia)\s*$", re.IGNORECASE)
_SAGA_PREFIX = re.compile(r"^\s*(?:collezione|saga)\s+(?:di\s+|del\s+|dei\s+)?", re.IGNORECASE)


def saga_folder_name(name: str) -> str:
    """"Il Signore degli Anelli - Collezione" -> "Il Signore degli Anelli"."""
    clean = _SAGA_PREFIX.sub("", _SAGA_SUFFIX.sub("", name)).strip(" -–:")
    return safe_filename(clean or name)


def _sagas(movies: list[MovieFile]) -> dict[int, tuple[str, str]]:
    """{id saga: (cartella genere, cartella saga)} per le saghe con almeno 2 film presenti.

    Tutta la saga va nello stesso genere: quello scelto a mano per uno dei suoi film,
    altrimenti quello del primo film uscito. Così una trilogia non si divide mai.
    """
    groups: dict[int, list[MovieFile]] = {}
    for m in movies:
        if m.kind == "film" and m.match and m.match.collection_id and m.match.collection and not m.is_short:
            groups.setdefault(m.match.collection_id, []).append(m)
    result: dict[int, tuple[str, str]] = {}
    for cid, members in groups.items():
        if len({m.match.tmdb_id for m in members}) < 2:
            continue  # un solo film della saga (anche se in più file): niente cartella
        ordered = sorted(members, key=lambda m: (m.display_year() or 9999, m.display_title().lower()))
        genre = (next((m.manual_genre for m in ordered if m.manual_genre), None)
                 or next((m.genre() for m in ordered if m.genre()), None)
                 or "Altro")
        result[cid] = (safe_filename(genre), saga_folder_name(members[0].match.collection))
    return result


def _plan_film(movie: MovieFile, root: Path, rename: bool, organize: bool, unmatched_folder: bool,
               known: set[str], sagas: dict) -> tuple[Path, str]:
    """Film: <radice>\\Film\\<Genere>[\\<Saga>][\\<Titolo (Anno)> se in più file]\\Titolo (Anno).ext
    Corti: <radice>\\Film\\Corti\\<Raccolta>\\Titolo (Anno).ext"""
    films = root / FILM_DIR
    do_rename = rename and movie.identified
    base = new_base_name(movie) if do_rename else movie.path.stem
    genre = movie.genre()
    parent = movie.path.parent
    already_sorted = parent.parent in (root, films) and parent.name.lower() in known
    saga = (sagas.get(movie.match.collection_id)
            if movie.match and movie.match.collection_id and not movie.is_short else None)
    if not organize:
        folder = parent
    elif saga:
        folder = films / saga[0] / saga[1]
    elif movie.is_short:
        folder = films / SHORT_GENRE / movie.short_group()
    elif genre:
        folder = films / safe_filename(genre)
    elif movie.identified:
        folder = films / "Altro"
    elif already_sorted:
        folder = parent
    elif unmatched_folder:
        folder = films / UNMATCHED_FOLDER
    else:
        folder = parent
    # Film diviso in più file: tutti i pezzi in una cartella propria
    # (Fantascienza\Avatar (2009)\Avatar (2009) - CD1.avi, … - CD2.avi)
    if split_part(movie) and movie.identified:
        own_folder = film_name(movie)
        if folder.name.lower() != own_folder.lower():
            folder = folder / own_folder
    return folder, base


_GENERIC_EPISODE_TITLE = re.compile(r"^(?:episodio|episode|puntata)\s*\d+$", re.IGNORECASE)


def season_folder_name(season: int) -> str:
    return "Speciali" if season == 0 else (str(season) if season >= 1900 else f"Stagione {season:02d}")


def episode_base_name(movie: MovieFile) -> str | None:
    """"Breaking Bad - S01E01 - Questione di chimica"; None se mancano i numeri."""
    info = movie.episode
    if info is None or not info.code:
        return None
    base = f"{movie.display_title()} - {info.code}"
    title = (movie.episode_title or "").strip()
    if title and not _GENERIC_EPISODE_TITLE.match(title):
        base += f" - {title}"
    name = safe_filename(base)
    return name[:150].rstrip(" .-") if len(name) > 150 else name


def _plan_episode(movie: MovieFile, root: Path, rename: bool, organize: bool) -> tuple[Path, str] | None:
    """Episodio: <radice>\\Serie TV\\<Genere>\\<Serie (Anno)>\\Stagione 01\\Serie - S01E01 - Titolo.ext"""
    info = movie.episode
    if info is None or info.season is None or not info.episodes or not movie.identified:
        return None
    base = movie.path.stem
    if rename:
        wanted = episode_base_name(movie)
        current = movie.path.stem
        # Titolo dell'episodio non noto (per esempio offline): non si toglie quello già nel nome
        if movie.episode_title is None and current.lower().startswith(f"{movie.display_title()} - {info.code}".lower()):
            wanted = current
        base = wanted or base
    if not organize:
        return movie.path.parent, base
    genre = movie.genre() or "Altro"
    show = film_name(movie)
    return root / SERIES_DIR / safe_filename(genre) / show / season_folder_name(info.season), base


def plan(
    movies: list[MovieFile], root: Path, rename: bool, organize: bool, unmatched_folder: bool,
    known_genres: set[str] | None = None, group_sagas: bool = True,
) -> None:
    """Calcola movie.target per ogni film selezionato, evitando collisioni.

    known_genres: nomi (minuscoli) delle cartelle-genere; un film non riconosciuto che si
    trova già in una di queste resta dov'è invece di finire in «Da verificare».
    """
    known = {g.lower() for g in (known_genres or set())}
    taken: set[str] = set()
    sources = {str(m.path).lower() for m in movies}
    listings: dict[str, set[str] | None] = {}
    sagas = _sagas(movies) if organize and group_sagas else {}

    def occupied(candidate: Path) -> bool:
        # Una lettura per cartella invece di un controllo su disco per ogni film
        folder_key = str(candidate.parent).lower()
        if folder_key not in listings:
            try:
                listings[folder_key] = {n.lower() for n in os.listdir(candidate.parent)}
            except FileNotFoundError:
                listings[folder_key] = set()
            except OSError:
                listings[folder_key] = None  # illeggibile: si controlla file per file
        names = listings[folder_key]
        return _exists(candidate) if names is None else candidate.name.lower() in names
    for movie in movies:
        movie.target = None
        if not movie.selected or (movie.status == OFFLINE_STATUS and not movie.is_manual):
            continue
        if movie.local or movie.elsewhere:
            continue  # i corti (Looney Tunes) e i film degli altri dischi restano dove sono
        if movie.kind == "episode" or is_tv_episode(movie.path, root):
            planned = _plan_episode(movie, root, rename, organize)
            if planned is None:
                continue  # serie non riconosciuta o numeri mancanti: resta dov'è
            folder, base = planned
        else:
            folder, base = _plan_film(movie, root, rename, organize, unmatched_folder, known, sagas)


        do_rename = rename and movie.identified
        ext = movie.path.suffix.lower() if do_rename else movie.path.suffix
        candidate = folder / f"{base}{ext}"
        counter = 2
        while True:
            key = str(candidate).lower()
            own = key == str(movie.path).lower()
            conflict = key in taken or (not own and (key in sources or occupied(candidate)))
            if not conflict:
                break
            candidate = folder / f"{base} [{counter}]{ext}"
            counter += 1
        taken.add(str(candidate).lower())
        movie.target = candidate


def pending_changes(movies: list[MovieFile]) -> list[MovieFile]:
    return [m for m in movies if m.selected and m.target and str(m.target) != str(m.path)]


# ---------------------------------------------------------------- Esecuzione
class FileInUseError(OSError):
    pass


class AccessDeniedError(OSError):
    pass


# Testi cercati dalla finestra dei risultati per spiegare il motivo all'utente
IN_USE_TEXT = "in uso"
DENIED_TEXT = "accesso negato"

# Errori Windows: 32/33 file aperto da un altro processo; 5 accesso negato
_IN_USE_WINERRORS = {32, 33}
_RETRY_DELAYS = (0.2, 0.5, 1.0, 1.5)


def _denied(path: Path, exc: BaseException) -> AccessDeniedError:
    return AccessDeniedError(
        f"Windows o l'antivirus hanno negato la modifica ({DENIED_TEXT}): {path.name}"
    )


def _with_retry(action: Callable[[], None], path: Path) -> None:
    """Riprova se il file è temporaneamente occupato (anteprime di Esplora file, antivirus…)."""
    for delay in (*_RETRY_DELAYS, None):
        try:
            action()
            return
        except PermissionError as exc:
            if delay is not None:
                time.sleep(delay)
                continue
            if getattr(exc, "winerror", None) in _IN_USE_WINERRORS:
                raise FileInUseError(
                    f"File {IN_USE_TEXT} da un altro programma (Esplora file, lettore video…): {path.name}"
                ) from exc
            # Accesso negato persistente: di solito una protezione anti-ransomware
            # (Avast, Accesso alle cartelle controllato di Windows…) o permessi mancanti
            raise _denied(path, exc) from exc


def _same_volume(src: Path, dst_dir: Path) -> bool:
    try:
        return os.stat(src).st_dev == os.stat(dst_dir).st_dev
    except OSError:
        return os.path.splitdrive(str(src))[0].lower() == os.path.splitdrive(str(dst_dir))[0].lower()


def _move(src: Path, dst: Path) -> None:
    """Sposta/rinomina src in dst.

    Sullo stesso disco è SEMPRE una rinomina istantanea: mai una copia. Se il file è
    occupato si riprova per qualche secondo e poi si rinuncia lasciandolo dov'è.
    """
    try:
        dst.parent.mkdir(parents=True, exist_ok=True)
    except PermissionError as exc:
        raise _denied(dst.parent, exc) from exc
    case_only = str(src).lower() == str(dst).lower()
    if not case_only and dst.exists():
        raise FileExistsError(f"Esiste già: {dst.name}")

    if case_only:
        # Cambia solo maiuscole/minuscole: rinomina in due passi
        tmp = src.with_name(src.name + ".rftmp")
        _with_retry(lambda: os.rename(src, tmp), src)
        try:
            os.rename(tmp, dst)
        except OSError:
            os.rename(tmp, src)
            raise
    elif _same_volume(src, dst.parent):
        _with_retry(lambda: os.rename(src, dst), src)
    else:
        _copy_then_delete(src, dst)


def _copy_then_delete(src: Path, dst: Path) -> None:
    """Solo tra dischi diversi. Non lascia mai due copie: se l'originale non si può
    cancellare, la copia appena fatta viene rimossa."""
    part = dst.with_name(dst.name + ".rfpart")
    try:
        shutil.copy2(str(src), str(part))
        if part.stat().st_size != src.stat().st_size:
            raise OSError(f"Copia incompleta: {src.name}")
        os.rename(part, dst)
    except BaseException:
        part.unlink(missing_ok=True)
        raise
    try:
        _with_retry(lambda: os.remove(src), src)
    except OSError:
        dst.unlink(missing_ok=True)
        raise


_LANG_CODES = {
    "it": "ita", "ita": "ita", "italian": "ita", "italiano": "ita",
    "en": "eng", "eng": "eng", "english": "eng", "inglese": "eng",
    "es": "spa", "spa": "spa", "spanish": "spa", "spagnolo": "spa",
    "fr": "fre", "fre": "fre", "fra": "fre", "french": "fre", "francese": "fre",
    "de": "ger", "ger": "ger", "deu": "ger", "german": "ger", "tedesco": "ger",
    "pt": "por", "por": "por", "portuguese": "por", "ja": "jpn", "jpn": "jpn", "japanese": "jpn",
}
_SUB_FLAGS = {"forced": "forced", "forzati": "forced", "sdh": "sdh", "cc": "cc", "hi": "sdh", "default": "default"}


def standard_sidecar_suffix(suffix: str) -> str:
    """".ITA.Forced.SRT" -> ".ita.forced.srt": lingua (codice a 3 lettere), poi
    forced/sdh, poi l'estensione. È il formato che Kodi, Jellyfin, VLC e i lettori
    delle TV riconoscono da soli."""
    parts = [p for p in suffix.split(".") if p]
    if not parts:
        return suffix
    ext = parts[-1].lower()
    langs, flags, other = [], [], []
    for p in parts[:-1]:
        low = p.lower().strip(" -_")
        if low in _LANG_CODES:
            langs.append(_LANG_CODES[low])
        elif low in _SUB_FLAGS:
            flags.append(_SUB_FLAGS[low])
        elif low:
            other.append(p)
    tokens = list(dict.fromkeys(langs)) + list(dict.fromkeys(flags)) + other
    return "".join(f".{t}" for t in tokens) + f".{ext}"


# ------------------------------------------------- sottotitoli senza il loro video
SUBTITLE_EXTENSIONS = {".srt", ".ass", ".ssa", ".vtt", ".smi"}


def _title_key(text: str | None) -> str:
    """«The Greatest Showman», «the.greatest.showman» → «thegreatestshowman»."""
    import unicodedata
    text = unicodedata.normalize("NFKD", text or "").encode("ascii", "ignore").decode().lower()
    text = re.sub(r"^(the|il|lo|la|i|gli|le|l)\s+", "", text)
    # «Star Wars - Episodio II» e «Star Wars II» sono lo stesso titolo
    text = re.sub(r"\b(episodio|episode|ep|parte|part|capitolo|chapter)\b", " ", text)
    return re.sub(r"[^a-z0-9]+", "", text)


def subtitle_suffix(sub: Path) -> str:
    """Dal nome del download («…YIFY-it.srt», «…English-it.srt») la lingua e i flag, nel
    formato che i lettori capiscono: «.ita.srt», «.ita.forced.srt». L'ultima lingua
    citata vince (in «English-it» la traduzione è quella italiana)."""
    words = [w for w in re.split(r"[.\s_\-\[\]()]+", sub.stem.lower()) if w]
    lang = None
    flags = []
    for w in words:
        if w in _LANG_CODES and len(w) >= 2:
            lang = _LANG_CODES[w]
        elif w in _SUB_FLAGS and w not in ("cc", "default"):
            flags.append(_SUB_FLAGS[w])
    tokens = ([lang] if lang else []) + list(dict.fromkeys(flags))
    return "".join(f".{t}" for t in tokens) + sub.suffix.lower()


def adopt_orphan_subtitles(movies: list[MovieFile], orphans: list[Path]) -> int:
    """Abbina ogni sottotitolo «orfano» al film con lo stesso titolo e anno (dal nome del
    download, es. «Shrek.2001.1080p.BluRay…-it.srt» → Shrek, 2001). Solo se il film è uno
    solo: nel dubbio il sottotitolo resta dov'è. Ritorna quanti ne ha abbinati."""
    films: dict[str, list[MovieFile]] = {}
    for m in movies:
        if m.kind != "film" or (split_part(m) or 1) > 1:
            continue
        keys = {_title_key(m.parsed.title), _title_key(m.display_title())}
        if m.match:
            keys |= {_title_key(m.match.title), _title_key(m.match.original_title)}
        for key in keys - {""}:
            films.setdefault(key, []).append(m)
    adopted = 0
    for sub in orphans:
        # prima il nome del file; se non basta (es. «jks3.5.srt»), quello della cartella
        owner = _owner_by_name(films, sub.stem) or _owner_by_name(films, sub.parent.name)
        if owner is not None and sub not in owner.extra_subs:
            owner.extra_subs.append(sub)
            adopted += 1
    return adopted


_SUB_WORDS = {"sottotitoli", "sottotitolo", "subtitles", "subtitle", "subs", "sub", "srt", "forced", "forzati",
              "sdh", "ita", "eng", "it", "en", "italian", "english", "italiano", "inglese"}


def _owner_by_name(films: dict[str, list[MovieFile]], name: str) -> MovieFile | None:
    """Il film con quel titolo (e anno, se c'è), solo se è uno solo."""
    parsed = parse_filename(name)
    words = re.split(r"[\s\-_.]+", parsed.title.strip())
    while words and words[-1].lower() in _SUB_WORDS:   # «… - Sottotitoli Ita» → «…»
        words.pop()
    key = _title_key(" ".join(words))
    if not key:
        return None

    def only(candidates: list[MovieFile]) -> MovieFile | None:
        if parsed.year:
            candidates = [m for m in candidates if m.display_year() in (parsed.year, None)]
        unique = list({id(m): m for m in candidates}.values())
        return unique[0] if len(unique) == 1 else None

    exact = only(films.get(key, []))
    if exact is not None or len(key) < 8:
        return exact
    # «Jackass 3.5» → «Jackass 3.5 Il film uncut»: l'inizio del titolo di un solo film
    return only([m for k, ms in films.items() if k.startswith(key) for m in ms])


def orphan_target(movie: MovieFile, sub: Path, video: Path | None = None) -> Path:
    """Dove va un sottotitolo abbinato: accanto al video, con il suo nome e la lingua."""
    video = video or movie.target or movie.path
    return video.with_name(video.stem + subtitle_suffix(sub))


def pending_subtitles(movies: list[MovieFile]) -> list[tuple[MovieFile, Path, Path]]:
    """(film, sottotitolo, dove andrà) per i sottotitoli abbinati ancora da sistemare."""
    out = []
    for m in movies:
        if not m.selected:
            continue
        for sub in m.extra_subs:
            dst = orphan_target(m, sub)
            if str(dst).lower() != str(sub).lower():
                out.append((m, sub, dst))
    return out


def _move_orphan_subtitles(movies: list[MovieFile], record) -> int:
    """Dopo i film: i sottotitoli abbinati accanto al loro video (anche se il video non si
    è mosso). Se lì c'è già un file con quel nome, il sottotitolo resta dov'è."""
    moved = 0
    for m in movies:
        if not m.selected or not m.extra_subs:
            continue
        left = []
        for sub in m.extra_subs:
            dst = orphan_target(m, sub, m.path)
            try:
                if sub.exists() and not dst.exists():
                    _move(sub, dst)
                    record(sub, dst)
                    m.sidecars.append(dst)
                    moved += 1
                    continue
            except OSError as exc:
                _log.warning("Sottotitolo non spostato %s: %s", sub, exc)
            left.append(sub)
        m.extra_subs = left
    return moved


def _sidecar_target(sidecar: Path, video_src: Path, video_dst: Path) -> Path:
    # "Film.ITA.srt" -> "<nuovo nome>.ita.srt"
    suffix = sidecar.name[len(video_src.stem):]
    if video_src.stem != video_dst.stem:
        suffix = standard_sidecar_suffix(suffix)
    return video_dst.with_name(video_dst.stem + suffix)


# ------------------------------------------------------------------- Doppioni
def mark_duplicates(movies: list[MovieFile]) -> int:
    """Imposta movie.copies; ritorna quanti film hanno più di una copia.

    I pezzi di un film diviso (CD1 + CD2) sono una copia sola; CD1 + CD2 più un file
    intero dello stesso film sono due copie.
    """
    groups: dict[tuple, list[MovieFile]] = {}
    for m in movies:
        m.copies = 1
        if m.kind == "episode":
            # lo stesso episodio della stessa serie
            if not (m.episode and m.episode.code):
                continue
            show = ("tv", m.match.tmdb_id) if m.match else ("serie", m.display_title().lower())
            key = (*show, m.episode.season, tuple(m.episode.episodes))
        elif m.match:
            key = ("tmdb", m.match.tmdb_id)
        elif m.manual_title:
            key = ("manuale", m.manual_title.strip().lower(), m.manual_year)
        else:
            continue
        groups.setdefault(key, []).append(m)
    duplicated = 0
    for members in groups.values():
        if len(members) < 2:
            continue
        whole = sum(1 for m in members if not split_part(m))
        per_part: dict[int, int] = {}
        for m in members:
            part = split_part(m)
            if part:
                per_part[part] = per_part.get(part, 0) + 1
        copies = whole + (max(per_part.values()) if per_part else 0)
        if copies > 1:
            duplicated += 1
            for m in members:
                m.copies = copies
    return duplicated


def duplicates_of(movie: MovieFile, movies: list[MovieFile]) -> list[MovieFile]:
    """Gli altri file dello stesso film (per mostrarli nella scheda)."""
    if movie.copies < 2:
        return []
    if movie.kind == "episode":
        code = movie.episode.code if movie.episode else None
        return [m for m in movies if m is not movie and m.kind == "episode" and m.episode
                and m.episode.code == code and m.display_title().lower() == movie.display_title().lower()]
    def same(m: MovieFile) -> bool:
        if movie.match and m.match:
            return m.match.tmdb_id == movie.match.tmdb_id
        return (not movie.match and not m.match and bool(movie.manual_title) and m.manual_title is not None
                and m.manual_title.strip().lower() == movie.manual_title.strip().lower()
                and m.manual_year == movie.manual_year)
    return [m for m in movies if m is not movie and same(m)]


# ------------------------------------------------------- Permessi della cartella
def check_writable(root: Path) -> str | None:
    """Prova a creare, rinominare e cancellare un file nella cartella dei film.

    Ritorna None se va tutto bene, "denied" se Windows o l'antivirus negano l'accesso,
    "readonly" se il disco è in sola lettura.
    """
    probe = root / ".reorderfilm_prova.tmp"
    moved = root / ".reorderfilm_prova2.tmp"
    try:
        probe.write_bytes(b"ok")
        os.rename(probe, moved)
        os.remove(moved)
        return None
    except PermissionError:
        result = "denied"
    except OSError as exc:
        result = "readonly" if getattr(exc, "winerror", None) == 19 or exc.errno == 30 else "denied"
    for p in (probe, moved):
        try:
            p.unlink(missing_ok=True)
        except OSError:
            pass
    return result


def _remove_empty_dirs(start: Path, stop_at: Path) -> None:
    """Rimuove le cartelle rimaste completamente vuote (mai file)."""
    current = start
    try:
        stop = stop_at.resolve()
        while current.resolve() != stop and stop in current.resolve().parents:
            if any(current.iterdir()):
                break
            current.rmdir()
            current = current.parent
    except OSError:
        pass


def _apply_moves(changes, root, record, old_paths, progress) -> None:
    for i, movie in enumerate(changes, 1):
        old_paths[id(movie)] = movie.path
        src, dst = movie.path, movie.target
        assert dst is not None
        try:
            _move(src, dst)
        except OSError as exc:
            movie.status = "Errore"
            movie.error = str(exc)
            _log.warning("Non spostato %s -> %s: %s", src, dst, exc)
        else:
            record(src, dst)
            movie.path = dst
            movie.status = "Fatto"
            movie.error = None
            # Sottotitoli: un errore qui non deve far risultare fallito il film
            moved_sidecars = []
            for sidecar in movie.sidecars:
                s_dst = _sidecar_target(sidecar, src, dst)
                try:
                    if sidecar.exists() and not s_dst.exists():
                        _move(sidecar, s_dst)
                        record(sidecar, s_dst)
                        moved_sidecars.append(s_dst)
                    else:
                        moved_sidecars.append(sidecar)
                except OSError as exc:
                    _log.warning("Sottotitolo non spostato %s: %s", sidecar, exc)
                    moved_sidecars.append(sidecar)
            movie.sidecars = moved_sidecars
            if src.parent != dst.parent and src.parent != root:
                _remove_empty_dirs(src.parent, root)
        if progress:
            progress(i, len(changes), movie)


def apply(movies: list[MovieFile], root: Path, progress: Callable[[int, int, MovieFile], None] | None = None) -> Path | None:
    """Esegue il piano. Ritorna il percorso del registro per annullare."""
    changes = pending_changes(movies)
    log: list[dict] = []
    stamp = time.strftime("%Y%m%d_%H%M%S")
    log_path = undo_dir() / f"undo_{stamp}.json"
    n = 2
    while log_path.exists() or log_path.with_suffix(".jsonl").exists():
        log_path = undo_dir() / f"undo_{stamp}_{n}.json"
        n += 1
    # Diario: una riga per spostamento, scritta subito. Se il programma si chiudesse a
    # metà lavoro, l'annullamento funziona lo stesso leggendo questo file.
    journal_path = log_path.with_suffix(".jsonl")
    journal = None

    def record(src: Path, dst: Path) -> None:
        nonlocal journal
        entry = {"from": str(src), "to": str(dst)}
        log.append(entry)
        try:
            if journal is None:
                journal = open(journal_path, "a", encoding="utf-8")  # noqa: SIM115
                journal.write(json.dumps({"root": str(root)}, ensure_ascii=False) + "\n")
            journal.write(json.dumps(entry, ensure_ascii=False) + "\n")
            journal.flush()
        except OSError:
            _log.exception("Diario di annullamento non scrivibile")

    old_paths: dict[int, Path] = {}
    try:
        _apply_moves(changes, root, record, old_paths, progress)
        _move_orphan_subtitles(movies, record)
    finally:
        if journal is not None:
            journal.close()

    # Le scelte manuali seguono il file: valgono sia per il nuovo percorso sia per il
    # vecchio (utile se si annulla l'operazione e si rianalizza).
    manual = [m for m in changes if m.is_manual or m.manual_kind]
    if manual:
        remember_manual(manual, old_paths)

    if not log:
        journal_path.unlink(missing_ok=True)
        return None
    try:
        log_path.write_text(json.dumps({"root": str(root), "moves": log}, ensure_ascii=False, indent=1), encoding="utf-8")
        journal_path.unlink(missing_ok=True)
    except OSError:
        _log.exception("Registro di annullamento non scritto: resta il diario")
        return journal_path
    return log_path


def latest_undo() -> Path | None:
    logs = [*undo_dir().glob("undo_*.json"), *undo_dir().glob("undo_*.jsonl")]
    logs.sort(key=lambda p: p.stem)
    return logs[-1] if logs else None


def _read_log(log_path: Path) -> tuple[Path, list[dict]]:
    if log_path.suffix == ".jsonl":
        root, moves = None, []
        for line in log_path.read_text(encoding="utf-8").splitlines():
            try:
                item = json.loads(line)
            except ValueError:
                continue  # ultima riga troncata da una chiusura improvvisa
            if "root" in item:
                root = Path(item["root"])
            elif "from" in item and "to" in item:
                moves.append(item)
        if root is None:
            raise ValueError("Registro di annullamento illeggibile")
        return root, moves
    data = json.loads(log_path.read_text(encoding="utf-8"))
    return Path(data["root"]), data["moves"]


def undo(log_path: Path, progress: Callable[[int, int], None] | None = None) -> tuple[int, list[str]]:
    root, moves = _read_log(log_path)
    moves = list(reversed(moves))
    errors: list[str] = []
    restored = 0
    touched_dirs: set[Path] = set()
    for i, mv in enumerate(moves, 1):
        src, dst = Path(mv["to"]), Path(mv["from"])
        try:
            if src.exists():
                _move(src, dst)
                restored += 1
                touched_dirs.add(src.parent)
            else:
                errors.append(f"Non trovato: {src}")
        except OSError as exc:
            errors.append(f"{src.name}: {exc}")
        if progress:
            progress(i, len(moves))
    for d in sorted(touched_dirs, key=lambda p: len(p.parts), reverse=True):
        _remove_empty_dirs(d, root)  # anche «Film\\Thriller» e poi «Film», se rimaste vuote
    log_path.rename(log_path.with_suffix(".done"))
    return restored, errors


# ------------------------------------------------------------------ Serie TV
def series_key(movie: MovieFile):
    """Chiave della serie di un episodio (None per i film)."""
    if movie.kind != "episode":
        return None
    if movie.match:
        return ("tv", movie.match.tmdb_id)
    return ("serie", (movie.manual_title or movie.parsed.title or str(movie.path.parent)).strip().lower())


def mark_series(movies: list[MovieFile]) -> dict:
    """Raggruppa gli episodi per serie: ognuno conosce il suo gruppo e il primo episodio
    (per stagione ed episodio) fa da locandina della serie."""
    groups: dict = {}
    for m in movies:
        m.series_rep = False
        m.series_group = []
        key = series_key(m)
        if key is not None:
            groups.setdefault(key, []).append(m)

    def order(m: MovieFile):
        e = m.episode
        return (e.season if e and e.season is not None else 999, e.episodes[0] if e and e.episodes else 999,
                m.path.name.lower())

    for members in groups.values():
        members.sort(key=order)
        members[0].series_rep = True
        for m in members:
            m.series_group = members
    return groups


def season_summary(group: list[MovieFile], today: str | None = None) -> list[dict]:
    """Per ogni stagione: episodi presenti, episodi usciti secondo TMDb e quelli che mancano.

    [{"season": 1, "present": [1, 2, 3], "total": 7, "missing": [4, 5, 6, 7]}, ...]
    Le stagioni di cui non c'è nessun episodio compaiono con present = [].
    """
    today = today or time.strftime("%Y-%m-%d")
    present: dict[int, set[int]] = {}
    for m in group:
        if m.episode and m.episode.season is not None:
            present.setdefault(m.episode.season, set()).update(m.episode.episodes)
    show = group[0].match if group and group[0].match else None
    counts = (show.season_counts or {}) if show else {}
    seasons = set(present) | {int(s) for s in counts if int(s) > 0}
    result = []
    for season in sorted(seasons):
        listing = season_listing(show, season)
        if listing is not None:
            aired = [num for num, _name, date in listing if date and date <= today]
        else:
            aired = list(range(1, int(counts.get(str(season), 0)) + 1))
        have = sorted(present.get(season, set()))
        missing = [n for n in aired if n not in present.get(season, set())]
        result.append({"season": season, "present": have, "total": len(aired) or len(have), "missing": missing})
    return result


# --------------------------------------------------- numerazione degli episodi
def is_generic_title(title: str | None) -> bool:
    """«Episodio 3»: TMDb non ha il titolo italiano di quell'episodio."""
    return not (title or "").strip() or bool(_GENERIC_EPISODE_TITLE.match(title.strip()))


def episode_order(show) -> str:
    """"tmdb" (come TMDb) oppure "ita" (numerazione italiana, scelta per la serie)."""
    return getattr(show, "episode_order", "tmdb") or "tmdb"


def season_listing(show, season: int) -> list | None:
    """Gli episodi di una stagione [[numero, titolo, data], ...] nella numerazione scelta.

    Numerazione italiana: si saltano gli episodi senza titolo italiano (per esempio i
    segmenti di «Io sono Donnola» dentro «Mucca e Pollo», mai trasmessi così in Italia)
    e si rinumera 1, 2, 3… come nelle uscite italiane.
    """
    listing = (show.seasons or {}).get(str(season)) if show is not None and show.seasons else None
    if listing is None:
        return None
    if episode_order(show) == "ita":
        kept = [e for e in listing if not is_generic_title(e[1])]
        return [[i, name, date] for i, (_num, name, date) in enumerate(kept, 1)]
    return listing


def italian_order_suggested(show) -> bool:
    """Una stagione mescola episodi con e senza titolo italiano, con i secondi a intervalli
    regolari: probabile che in Italia siano usciti con un'altra numerazione."""
    for listing in (show.seasons or {}).values() if show is not None and show.seasons else []:
        names = [name for _num, name, _date in listing]
        generic = sum(1 for n in names if is_generic_title(n))
        titled = len(names) - generic
        if generic >= 2 and titled >= generic:
            return True
    return False


def assign_episode_titles(group: list[MovieFile]) -> None:
    """Titoli degli episodi dalla numerazione scelta (senza internet: dai dati già scaricati)."""
    show = group[0].match if group and group[0].match else None
    if show is None:
        return
    for m in group:
        if not (m.episode and m.episode.season is not None and m.episode.episodes):
            continue
        listing = season_listing(show, m.episode.season)
        if listing is not None:
            m.episode_title = {num: name for num, name, _ in listing}.get(m.episode.episodes[0])

