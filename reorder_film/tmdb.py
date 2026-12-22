"""Client minimale per The Movie Database (TMDb), con titoli e generi in italiano."""

from __future__ import annotations

import datetime
import json
import os
import re
import shutil
import threading
import time
import unicodedata
from concurrent.futures import ThreadPoolExecutor
from dataclasses import asdict, dataclass, fields
from difflib import SequenceMatcher
from pathlib import Path

import requests

from . import APP_NAME, APP_VERSION
from .config import cache_dir

API_BASE = "https://api.themoviedb.org/3"
IMAGE_BASE = "https://image.tmdb.org/t/p/"
# Versione delle regole di ricerca: le ricerche senza risultato fatte con regole più vecchie
# si rifanno (una volta), così i miglioramenti valgono anche per i file già analizzati
SEARCH_RULES = 2
LANGUAGE = "it-IT"
# I termini d'uso dell'API TMDb (par. 1.C) vietano di conservare i loro dati per più di
# 6 mesi: riconoscimenti e locandine salvati scadono e vengono riscaricati se servono.
CACHE_MAX_AGE = 180 * 24 * 3600
USER_AGENT = f"{APP_NAME.replace(' ', '')}/{APP_VERSION} (organizzatore di film personale)"


class TMDbError(Exception):
    pass


class OfflineError(TMDbError):
    """TMDb non raggiungibile (niente internet)."""


class InvalidKeyError(TMDbError):
    pass


@dataclass
class MovieMatch:
    tmdb_id: int
    title: str
    original_title: str
    year: int | None
    genre: str | None
    genres: list[str]
    poster_path: str | None
    overview: str
    vote: float
    fetched: float | None = None  # quando è stato scaricato da TMDb (scadenza 6 mesi)
    # Saga di appartenenza (es. "Il Signore degli Anelli - Collezione")
    collection_id: int | None = None
    collection: str | None = None
    collection_checked: bool = False
    directors: list[str] | None = None  # None = non ancora scaricati
    sport: bool | None = None           # film sportivo secondo le parole chiave di TMDb
    similar: list[dict] | None = None   # consigliati da TMDb: [{"id", "title", "year"}]
    trailer: str | None = None          # video YouTube ("" = nessun trailer, None = non ancora cercato)
    trailer_lang: str | None = None
    media: str = "movie"                # "movie" film, "tv" serie TV
    # Solo serie: episodi per stagione {"1": 7, ...} e titoli {"1": [[numero, titolo, data], ...]}
    season_counts: dict | None = None
    seasons: dict | None = None
    # Immagine di scena orizzontale (sfondo della scheda): "" = nessuna, None = non ancora cercata
    backdrop_path: str | None = None
    logo_path: str | None = None    # logo del titolo (PNG trasparente): None = non cercato, "" = nessuno
    runtime: int | None = None      # durata in minuti: None = non ancora scaricata, 0 = TMDb non la sa
    studio: str = ""                # solo per i corti: «Corti Disney», «Looney Tunes e Merrie Melodies»…

    @property
    def is_short(self) -> bool:
        """Un cortometraggio: per TMDb è un film come gli altri, lo dice solo la durata."""
        return not self.is_tv and 0 < (self.runtime or 0) <= SHORT_MAX_MINUTES

    @property
    def complete(self) -> bool:
        """C'è già tutto quello che dà la scheda di TMDb (saga, regia, trailer, durata…)."""
        return (self.collection_checked and None not in (
            self.directors, self.sport, self.similar, self.trailer, self.backdrop_path, self.logo_path, self.runtime))

    @property
    def is_tv(self) -> bool:
        return self.media == "tv"

    def to_dict(self) -> dict:
        return asdict(self)

    @classmethod
    def from_dict(cls, data: dict) -> "MovieMatch":
        known = {f.name for f in fields(cls)}
        return cls(**{k: v for k, v in data.items() if k in known})


def _norm(text: str) -> str:
    text = unicodedata.normalize("NFKD", text)
    text = "".join(c for c in text if not unicodedata.combining(c))
    text = re.sub(r"[^\w\s]", " ", text.lower())
    return re.sub(r"\s+", " ", text).strip()


def _similarity(a: str, b: str) -> float:
    return SequenceMatcher(None, _norm(a), _norm(b)).ratio()


def title_likeness(query: str, match) -> float:
    """Quanto il titolo trovato somiglia a quello cercato (0–1), contando anche i titoli
    che lo contengono («La vendetta divina» → «Dragon Ball Z - La vendetta divina»)."""
    q = _norm(query)
    best = 0.0
    for t in (match.title, match.original_title):
        if not t:
            continue
        nt = _norm(t)
        sim = SequenceMatcher(None, q, nt).ratio()
        if len(q) >= 6 and (q in nt or nt.startswith(q + " ")):
            sim = max(sim, 0.75)
        best = max(best, sim)
    return best


# Generi delle serie: TMDb ne lascia alcuni in inglese
TV_GENRE_NAMES = {
    "Action & Adventure": "Azione e avventura", "Sci-Fi & Fantasy": "Fantascienza e fantasy",
    "War & Politics": "Guerra e politica", "Kids": "Bambini", "News": "Notiziari", "Talk": "Talk show",
}

# TMDb non ha un genere "sportivo": lo si ricava dalle parole chiave dei film
SPORT_GENRE = "Sportivo"
SPORT_KEYWORDS = {
    "sports", "sport", "boxing", "boxer", "american football", "football (soccer)", "soccer", "basketball",
    "baseball", "ice hockey", "hockey", "tennis", "golf", "rugby", "volleyball", "cycling", "motorsport",
    "formula one (f1)", "olympic games", "surfing", "skateboarding", "marathon", "wrestling",
}


# TMDb non ha un genere «corti»: si ricava dalla durata (il limite è quello degli Oscar)
SHORT_GENRE = "Corti"
SHORT_MAX_MINUTES = 40
LOONEY = "Looney Tunes e Merrie Melodies"
OTHER_SHORTS = "Altri corti"
SHORT_FILTERS = (SHORT_GENRE, LOONEY, "Corti Disney", "Corti Pixar", OTHER_SHORTS)
ANIMATION_ID = 16
# Case di produzione dei Looney Tunes su TMDb: Warner Bros. Pictures, Warner Bros. Cartoons (due), Leon Schlesinger
LOONEY_COMPANIES = "174|8298|305605|134798"
# Titoli del doppiaggio che TMDb non conosce, verificati sul cartello iniziale del cartone
LOONEY_TITLES = {
    "mi piace cantare": 83797,               # I Love to Singa
    "uno strano concerto": 34712,            # A Corny Concerto
    "il cavaliere bugs": 106927,             # Knighty Knight Bugs
    "un maritozzo scarlatto": 88766,         # The Scarlet Pumpernickel
    "fur of the flying": 48741,              # Fur of Flying (2010)
}


def looney_alias(title: str) -> int | None:
    """L'ID di un Looney Tunes con un titolo italiano che TMDb non conosce."""
    return LOONEY_TITLES.get(_norm(title))


def short_studio(companies: list[str], animation: bool, year: int | None) -> str:
    """Di chi è un corto: Pixar, Disney, oppure i Looney Tunes e Merrie Melodies, cioè i
    cartoni della Warner usciti al cinema fra il 1930 e il 1969."""
    names = [c.lower() for c in companies]
    if any("pixar" in n for n in names):
        return "Corti Pixar"
    if any("disney" in n for n in names):
        return "Corti Disney"
    if animation and year and 1930 <= year <= 1969 and any(
            n.startswith(("warner bros", "leon schlesinger")) for n in names):
        return LOONEY
    return OTHER_SHORTS


_KEY_RE = re.compile(r"\b[0-9a-f]{32}\b")
_TOKEN_RE = re.compile(r"\beyJ[A-Za-z0-9_\-]{10,}\.[A-Za-z0-9_\-]{20,}\.[A-Za-z0-9_\-]{10,}")


def find_api_key(text: str | None) -> str | None:
    """Una chiave TMDb in un testo copiato: la «Chiave API» (32 cifre esadecimali) o il
    «Token di accesso in lettura» (lungo, comincia con eyJ). None se non c'è."""
    if not text or len(text) > 5000:
        return None
    token = _TOKEN_RE.search(text)
    if token:
        return token.group(0)
    key = _KEY_RE.search(text.strip().lower())
    return key.group(0) if key else None


def best_logo(logos: list[dict]) -> str:
    """Il logo del titolo da mostrare: italiano, poi inglese, poi senza lingua; fra quelli
    della stessa lingua il più votato. Solo PNG (gli SVG Qt li disegnerebbe male)."""
    rank = {"it": 0, "en": 1, None: 2, "": 2}
    best = None
    for logo in logos or []:
        path = logo.get("file_path") or ""
        lang = logo.get("iso_639_1")
        if not path.lower().endswith(".png") or lang not in rank:
            continue
        key = (rank[lang], -float(logo.get("vote_average") or 0), -int(logo.get("width") or 0))
        if best is None or key < best[0]:
            best = (key, path)
    return best[1] if best else ""


def best_trailer(videos: list[dict]) -> tuple[str, str | None]:
    """Il trailer migliore su YouTube: prima in italiano, poi in inglese; i trailer
    prima dei teaser, gli ufficiali prima degli altri. ("", None) se non ce n'è."""
    best, best_score = None, 0
    for v in videos:
        if v.get("site") != "YouTube" or not v.get("key") or v.get("type") not in ("Trailer", "Teaser"):
            continue
        score = {"it": 10, "en": 5}.get(v.get("iso_639_1"), 1)
        score += 3 if v.get("type") == "Trailer" else 1
        score += 1 if v.get("official") else 0
        if score > best_score:
            best, best_score = v, score
    if best is None:
        return "", None
    return best["key"], best.get("iso_639_1")


def apply_sport_genre(match: MovieMatch) -> None:
    """Mette "Sportivo" fra i generi: come principale (quindi cartella), tranne per i
    film d'animazione come Cars, dove resta il secondo genere."""
    genres = [g for g in match.genres if g != SPORT_GENRE]
    if match.sport:
        if "Animazione" in genres:
            genres.insert(1, SPORT_GENRE)
        else:
            genres.insert(0, SPORT_GENRE)
    match.genres = genres
    match.genre = genres[0] if genres else None


class TMDbClient:
    """Thread-safe (una Session per thread) con cache su disco e gestione del rate limit."""

    def __init__(self, api_key: str):
        self.api_key = api_key.strip()
        self._local = threading.local()
        self._genres: dict[int, str] | None = None
        self._cache_lock = threading.Lock()
        self._cache_path = cache_dir() / "matches.json"
        self._cache: dict[str, dict | None] = self._load_cache()
        # Cartella locandine dell'archivio sull'hard disk (vedi library.py), se c'è
        self.library_posters: Path | None = None
        self.catalog_posters: Path | None = None   # le locandine del catalogo di tutti i dischi
        # Saghe: {tmdb_id: {"t": data, "id": id_saga | None, "name": nome | None}}
        self._coll_path = cache_dir() / "saghe.json"
        self._collections: dict[str, dict] = self._load_collections()
        self._tv_genres: dict[int, str] | None = None
        self._seasons_path = cache_dir() / "stagioni.json"
        self._seasons: dict[str, dict] = self._load_json_cache(self._seasons_path)
        # Tutti i Looney Tunes di TMDb (vedi looney_index), scaricati solo se servono
        self._looney_path = cache_dir() / "looney.json"
        self._looney: list[dict] | None = None

    # ------------------------------------------------------------------ HTTP
    @property
    def _is_bearer(self) -> bool:
        # Il "Token di accesso in lettura" (v4) è un JWT molto lungo che inizia con eyJ
        return self.api_key.startswith("eyJ") and len(self.api_key) > 60

    def _session(self) -> requests.Session:
        session = getattr(self._local, "session", None)
        if session is None:
            session = requests.Session()
            session.headers["Accept"] = "application/json"
            # Termini TMDb par. 1.C: l'applicazione non deve nascondere la propria identità
            session.headers["User-Agent"] = USER_AGENT
            if self._is_bearer:
                session.headers["Authorization"] = f"Bearer {self.api_key}"
            self._local.session = session
        return session

    def _get(self, path: str, _attempts: int = 5, **params) -> dict:
        if not self._is_bearer:
            params["api_key"] = self.api_key
        for attempt in range(_attempts):
            try:
                resp = self._session().get(f"{API_BASE}{path}", params=params, timeout=15)
            except requests.RequestException as exc:
                if attempt == _attempts - 1:
                    if isinstance(exc, requests.ConnectionError):
                        raise OfflineError("TMDb non raggiungibile: sei offline?") from exc
                    raise TMDbError(f"Errore di rete: {exc}") from exc
                time.sleep(1.5 * (attempt + 1))
                continue
            if resp.status_code == 401:
                raise InvalidKeyError("Chiave API TMDb non valida.")
            if resp.status_code == 429:
                time.sleep(float(resp.headers.get("Retry-After", 2)))
                continue
            if resp.status_code >= 500:
                time.sleep(1.5 * (attempt + 1))
                continue
            if not resp.ok:
                raise TMDbError(f"TMDb ha risposto {resp.status_code}")
            return resp.json()
        raise TMDbError("TMDb non risponde, riprova più tardi.")

    # ----------------------------------------------------------------- Cache
    def _load_cache(self) -> dict:
        """Carica i riconoscimenti salvati scartando quelli più vecchi di 6 mesi.

        Formato: {chiave: {"t": secondi_epoch, "v": dati_film_o_null}}. Le voci del
        vecchio formato (senza data) vengono datate adesso: risalgono a pochi giorni fa.
        """
        try:
            raw = json.loads(self._cache_path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return {}
        now = time.time()
        fresh: dict[str, dict] = {}
        for key, entry in raw.items():
            if not (isinstance(entry, dict) and "t" in entry and "v" in entry):
                entry = {"t": now, "v": entry}
            if now - float(entry["t"]) < CACHE_MAX_AGE:
                fresh[key] = entry
        return fresh

    @staticmethod
    def _load_json_cache(path: Path) -> dict:
        try:
            raw = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return {}
        now = time.time()
        return {k: v for k, v in raw.items() if isinstance(v, dict) and now - float(v.get("t", 0)) < CACHE_MAX_AGE}

    def _load_collections(self) -> dict:
        try:
            raw = json.loads(self._coll_path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return {}
        now = time.time()
        return {k: v for k, v in raw.items() if isinstance(v, dict) and now - float(v.get("t", 0)) < CACHE_MAX_AGE}

    @staticmethod
    def _extra_info(item: dict) -> dict:
        coll = item.get("belongs_to_collection") or {}
        crew = (item.get("credits") or {}).get("crew", [])
        directors = list(dict.fromkeys(p["name"] for p in crew if p.get("job") == "Director" and p.get("name")))
        if "created_by" in item:  # serie: gli ideatori al posto della regia
            directors = [p["name"] for p in item.get("created_by", []) if p.get("name")] or directors[:3]
        kw = item.get("keywords") or {}
        keywords = {k.get("name", "").lower() for k in kw.get("keywords", kw.get("results", []))}
        similar = []
        for rec in (item.get("recommendations") or {}).get("results", [])[:20]:
            date = rec.get("release_date") or rec.get("first_air_date") or ""
            similar.append({"id": rec.get("id"),
                            "title": rec.get("title") or rec.get("name") or rec.get("original_title") or "",
                            "year": int(date[:4]) if date[:4].isdigit() else None})
        trailer, lang = best_trailer((item.get("videos") or {}).get("results", []))
        counts = {str(s["season_number"]): s.get("episode_count") or 0
                  for s in item.get("seasons", []) if s.get("season_number") is not None}
        return {"t": time.time(), "id": coll.get("id"), "name": coll.get("name"), "dirs": directors,
                "sport": bool(keywords & SPORT_KEYWORDS), "sim": similar, "trl": trailer, "trl_lang": lang,
                "seasons_n": counts or None, "bd": item.get("backdrop_path") or "",
                "lg": best_logo((item.get("images") or {}).get("logos", [])),
                "rt": 0 if "created_by" in item else int(item.get("runtime") or 0),
                "st": short_studio([c.get("name") or "" for c in item.get("production_companies") or []],
                                   any(g.get("id") == ANIMATION_ID for g in item.get("genres") or []),
                                   int(date[:4]) if (date := item.get("release_date") or "")[:4].isdigit() else None)}

    @staticmethod
    def _apply_extra(match: MovieMatch, info: dict) -> None:
        match.collection_id, match.collection = info.get("id"), info.get("name")
        match.collection_checked = True
        match.directors = list(info.get("dirs") or [])
        match.sport = bool(info.get("sport"))
        match.similar = list(info.get("sim") or [])
        match.trailer = info.get("trl") or ""
        match.trailer_lang = info.get("trl_lang")
        if "bd" in info:
            match.backdrop_path = info.get("bd") or ""
        if "lg" in info:
            match.logo_path = info.get("lg") or ""
        if "rt" in info:
            match.runtime = info.get("rt") or 0
            match.studio = (info.get("st") or OTHER_SHORTS) if match.is_short else ""
        if match.is_tv:
            match.season_counts = info.get("seasons_n") or {}
        apply_sport_genre(match)

    def fill_collection(self, match: MovieMatch, offline: bool = False) -> bool:
        """Aggiunge al film saga e regia (dalla cache o, se online, da TMDb: una chiamata)."""
        if match.complete:
            return True
        key = f"tv{match.tmdb_id}" if match.is_tv else str(match.tmdb_id)
        with self._cache_lock:
            info = self._collections.get(key)
        usable = info is not None and "trl" in info  # voci vecchie: mancano regia, sport, simili o trailer
        # (prima della 3.5 mancava lo sfondo, prima della 4.15 il logo, prima della 4.38 la durata)
        if not usable or "bd" not in info or "lg" not in info or "rt" not in info:
            if offline:
                if usable:
                    self._apply_extra(match, info)  # senza internet: tutto quello che c'è già
                return usable
            try:
                kind = "tv" if match.is_tv else "movie"
                item = self._get(f"/{kind}/{int(match.tmdb_id)}", _attempts=3, language=LANGUAGE,
                                 append_to_response="credits,keywords,recommendations,videos,images",
                                 include_image_language="it,en,null",
                                 include_video_language="it,en,null")
            except InvalidKeyError:
                raise
            except TMDbError:
                return False
            info = self._extra_info(item)
            with self._cache_lock:
                self._collections[key] = info
        self._apply_extra(match, info)
        return True

    def collection_info(self, collection_id: int, offline: bool = False) -> dict | None:
        """Tutta la saga secondo TMDb: nome, trama, immagine di scena e i film in ordine
        di uscita (anche quelli che non hai). Dalla cache se c'è (scade dopo 6 mesi)."""
        key = f"saga{int(collection_id)}"
        with self._cache_lock:
            info = self._collections.get(key)
        if info is not None or offline:
            return info
        try:
            item = self._get(f"/collection/{int(collection_id)}", _attempts=3, language=LANGUAGE)
        except InvalidKeyError:
            raise
        except TMDbError:
            return None
        parts = []
        for part in item.get("parts", []):
            date = part.get("release_date") or ""
            parts.append({"id": part.get("id"), "title": part.get("title") or part.get("original_title") or "",
                          "year": int(date[:4]) if date[:4].isdigit() else None, "date": date,
                          "poster": part.get("poster_path") or "", "vote": float(part.get("vote_average") or 0)})
        # in ordine di uscita; quelli senza data (annunciati) in fondo
        parts.sort(key=lambda p: (not p["date"], p["date"], p["title"].lower()))
        info = {"t": time.time(), "name": item.get("name") or "", "overview": item.get("overview") or "",
                "bd": item.get("backdrop_path") or "", "poster": item.get("poster_path") or "", "parts": parts}
        with self._cache_lock:
            self._collections[key] = info
        return info

    # ---------------------------------------------------------------- Serie TV
    def tv_genres(self, attempts: int = 5) -> dict[int, str]:
        if self._tv_genres is None:
            data = self._get("/genre/tv/list", _attempts=attempts, language=LANGUAGE)
            self._tv_genres = {g["id"]: TV_GENRE_NAMES.get(g["name"], g["name"][:1].upper() + g["name"][1:])
                               for g in data.get("genres", [])}
        return self._tv_genres

    def _to_tv_match(self, item: dict) -> MovieMatch:
        names = [self.tv_genres().get(gid) for gid in item.get("genre_ids", [])]
        names = [g for g in names if g]
        date = item.get("first_air_date") or ""
        return MovieMatch(
            tmdb_id=item["id"], title=item.get("name") or item.get("original_name") or "",
            original_title=item.get("original_name") or "", year=int(date[:4]) if date[:4].isdigit() else None,
            genre=names[0] if names else None, genres=names, poster_path=item.get("poster_path"),
            overview=item.get("overview") or "", vote=float(item.get("vote_average") or 0), media="tv",
        )

    def search_tv(self, query: str, year: int | None = None) -> list[MovieMatch]:
        params = {"query": query, "language": LANGUAGE, "include_adult": "false"}
        if year:
            params["first_air_date_year"] = year
        data = self._get("/search/tv", **params)
        return [self._to_tv_match(item) for item in data.get("results", [])]

    def tv_details(self, tmdb_id: int) -> MovieMatch | None:
        """Riscarica una serie già riconosciuta tramite l'ID (dati scaduti dopo 6 mesi)."""
        try:
            item = self._get(f"/tv/{int(tmdb_id)}", _attempts=3, language=LANGUAGE,
                             append_to_response="credits,keywords,recommendations,videos,images",
                                 include_image_language="it,en,null",
                             include_video_language="it,en,null")
        except InvalidKeyError:
            raise
        except TMDbError:
            return None
        names = [TV_GENRE_NAMES.get(g.get("name", ""), g.get("name", "")) for g in item.get("genres", [])]
        item["genre_ids"] = []
        match = self._to_tv_match(item)
        match.genres = [n[:1].upper() + n[1:] for n in names if n]
        match.genre = match.genres[0] if match.genres else None
        match.fetched = time.time()
        info = self._extra_info(item)
        info["t"] = match.fetched
        self._apply_extra(match, info)
        with self._cache_lock:
            self._collections[f"tv{match.tmdb_id}"] = info
        return match

    def season_episodes(self, match: MovieMatch, season: int, offline: bool = False) -> list | None:
        """Titoli italiani degli episodi di una stagione: [[numero, titolo, data], ...].
        Restano anche nel film/serie (e quindi nell'archivio sull'hard disk)."""
        if match.seasons and str(season) in match.seasons:
            return match.seasons[str(season)]
        key = f"{match.tmdb_id}:{season}"
        with self._cache_lock:
            entry = self._seasons.get(key)
        if entry is None:
            if offline:
                return None
            try:
                data = self._get(f"/tv/{int(match.tmdb_id)}/season/{int(season)}", _attempts=3, language=LANGUAGE)
            except InvalidKeyError:
                raise
            except TMDbError:
                return None
            eps = [[e.get("episode_number"), e.get("name") or "", e.get("air_date") or ""]
                   for e in data.get("episodes", []) if e.get("episode_number") is not None]
            entry = {"t": time.time(), "eps": eps}
            with self._cache_lock:
                self._seasons[key] = entry
        if match.seasons is None:
            match.seasons = {}
        match.seasons[str(season)] = entry["eps"]
        return entry["eps"]

    @staticmethod
    def purge_expired_posters() -> int:
        """Cancella le locandine scaricate da più di 6 mesi. Ritorna quante."""
        limit = time.time() - CACHE_MAX_AGE
        removed = 0
        try:
            with os.scandir(cache_dir() / "posters") as entries:
                for entry in entries:
                    try:
                        if entry.is_file() and entry.stat().st_mtime < limit:
                            os.remove(entry.path)
                            removed += 1
                    except OSError:
                        pass
        except OSError:
            pass
        return removed

    def save_cache(self) -> None:
        with self._cache_lock:
            data = json.dumps(self._cache, ensure_ascii=False)
            colls = json.dumps(self._collections, ensure_ascii=False)
            seasons = json.dumps(self._seasons, ensure_ascii=False)
        try:
            self._cache_path.write_text(data, encoding="utf-8")
            self._coll_path.write_text(colls, encoding="utf-8")
            self._seasons_path.write_text(seasons, encoding="utf-8")
        except OSError:
            pass

    # ------------------------------------------------------------------- API
    def validate(self) -> None:
        """Solleva InvalidKeyError se la chiave non funziona."""
        self._genres = None
        self.genres()

    def genres(self, attempts: int = 5) -> dict[int, str]:
        if self._genres is None:
            data = self._get("/genre/movie/list", _attempts=attempts, language=LANGUAGE)
            self._genres = {
                g["id"]: g["name"][:1].upper() + g["name"][1:] for g in data.get("genres", [])
            }
        return self._genres

    def _to_match(self, item: dict) -> MovieMatch:
        genre_names = [self.genres().get(gid) for gid in item.get("genre_ids", [])]
        genre_names = [g for g in genre_names if g]
        date = item.get("release_date") or ""
        return MovieMatch(
            tmdb_id=item["id"],
            title=item.get("title") or item.get("original_title") or "",
            original_title=item.get("original_title") or "",
            year=int(date[:4]) if date[:4].isdigit() else None,
            genre=genre_names[0] if genre_names else None,
            genres=genre_names,
            poster_path=item.get("poster_path"),
            overview=item.get("overview") or "",
            vote=float(item.get("vote_average") or 0),
        )

    def details(self, tmdb_id: int) -> MovieMatch | None:
        """Riscarica un film già riconosciuto tramite il suo ID (dati scaduti dopo 6 mesi)."""
        try:
            item = self._get(f"/movie/{int(tmdb_id)}", _attempts=3, language=LANGUAGE,
                             append_to_response="credits,keywords,recommendations,videos,images",
                                 include_image_language="it,en,null",
                                 include_video_language="it,en,null")
        except InvalidKeyError:
            raise
        except TMDbError:
            return None
        names = [g.get("name") or "" for g in item.get("genres", [])]
        item["genre_ids"] = []
        match = self._to_match(item)
        match.genres = [n[:1].upper() + n[1:] for n in names if n]
        match.genre = match.genres[0] if match.genres else None
        match.fetched = time.time()
        info = self._extra_info(item)
        info["t"] = match.fetched
        self._apply_extra(match, info)
        with self._cache_lock:
            self._collections[str(match.tmdb_id)] = info
        return match

    def search(self, query: str, year: int | None = None) -> list[MovieMatch]:
        params = {"query": query, "language": LANGUAGE, "include_adult": "false"}
        if year:
            params["year"] = year
        data = self._get("/search/movie", **params)
        return [self._to_match(item) for item in data.get("results", [])]

    # ---------------------------------------------------------- cortometraggi
    def short_match(self, title: str, original: str, date: tuple[int, int, int],
                    offline: bool = False) -> tuple[bool, MovieMatch | None]:
        """Un corto di cui il nome del file dice il giorno di uscita: (trovato in cache, film).
        Vale solo un cartone uscito proprio quel giorno (±2), o quell'anno con lo stesso titolo."""
        day = datetime.date(*date)
        key = f"corto|{_norm(title)}|{day.isoformat()}"
        with self._cache_lock:
            entry = self._cache.get(key)
        if self._usable(entry):
            match = MovieMatch.from_dict(entry["v"]) if entry["v"] else None
            if match:
                match.fetched = entry["t"]
            return True, match
        if offline:
            return False, None
        # il titolo intero, quello inglese, poi le parole più lunghe (i titoli italiani cambiano)
        words = sorted({w for w in _norm(f"{title} {original}").split() if len(w) >= 5}, key=lambda w: (-len(w), w))
        found = None
        for query in dict.fromkeys(q for q in (title, original, *words[:3]) if q):
            exact, similar = None, None
            for item in self._get("/search/movie", query=query, year=day.year, language=LANGUAGE,
                                  include_adult="false").get("results", []):
                if ANIMATION_ID not in (item.get("genre_ids") or []):
                    continue
                try:
                    released = datetime.date.fromisoformat(item.get("release_date") or "")
                except ValueError:
                    continue
                if exact is None and abs((released - day).days) <= 2:
                    exact = item
                elif similar is None and released.year == day.year and max(
                        _similarity(title, item.get("title") or ""),
                        _similarity(original or title, item.get("original_title") or "")) >= 0.8:
                    similar = item
            if exact or similar:
                found = self._to_match(exact or similar)
                found.fetched = time.time()
                break
        with self._cache_lock:
            self._cache[key] = {"t": time.time(), "v": found.to_dict() if found else None, "rv": SEARCH_RULES}
        return True, found

    def looney_index(self, offline: bool = False) -> list[dict]:
        """Tutti i Looney Tunes e Merrie Melodies del cinema secondo TMDb (circa mille): cercare
        fra questi non può dare per sbaglio la locandina di un altro film."""
        if self._looney is not None:
            return self._looney
        saved = self._load_json_cache(self._looney_path).get("looney")
        if saved and saved.get("v"):
            self._looney = saved["v"]
            return self._looney
        if offline:
            return []
        params = {"with_companies": LOONEY_COMPANIES, "with_genres": ANIMATION_ID, "language": LANGUAGE,
                  "primary_release_date.gte": "1930-01-01", "primary_release_date.lte": "1969-12-31",
                  "with_runtime.lte": SHORT_MAX_MINUTES, "sort_by": "primary_release_date.asc"}
        first = self._get("/discover/movie", page=1, **params)
        pages = min(int(first.get("total_pages") or 1), 100)
        with ThreadPoolExecutor(max_workers=8) as pool:
            rest = list(pool.map(lambda n: self._get("/discover/movie", page=n, **params), range(2, pages + 1)))
        items = list({i["id"]: i for page in (first, *rest) for i in page.get("results", [])}.values())
        self._looney = items
        try:
            self._looney_path.write_text(json.dumps({"looney": {"t": time.time(), "v": items}}, ensure_ascii=False),
                                         encoding="utf-8")
        except OSError:
            pass
        return items

    def looney_short(self, title: str, offline: bool = False) -> MovieMatch | None:
        """Il Looney Tunes con quel titolo italiano, anche scritto un po' diverso («Cerco padrone»
        è «Cercasi padrone»). Se nessuno somiglia abbastanza: None, meglio niente che uno a caso."""
        wanted = looney_alias(title)
        items = {i["id"]: i for i in self.looney_index(offline)}
        if wanted and wanted not in items:
            return None if offline else self.details(wanted)
        best = items.get(wanted)
        if best is None and items:
            ranked = sorted(((max(_similarity(title, i.get("title") or ""),
                                  _similarity(title, i.get("original_title") or "")), i)
                             for i in items.values()), key=lambda pair: -pair[0])
            if ranked[0][0] >= 0.75:
                best = ranked[0][1]
        if best is None and items and not offline:
            # TMDb cerca anche fra i titoli alternativi: vale solo se indica un Looney Tunes soltanto
            query = re.sub(r"^(?:il|lo|la|i|gli|le|un|uno|una|l)[ '’]\s*", "", title, flags=re.I)
            hits = [i for i in self._get("/search/movie", query=query, language=LANGUAGE,
                                         include_adult="false").get("results", []) if i["id"] in items]
            best = hits[0] if len(hits) == 1 else None
        if best is None:
            return None
        match = self._to_match(best)
        match.fetched = time.time()
        self.fill_collection(match, offline=offline)
        return match

    def studio_short(self, title: str, studio: str) -> MovieMatch | None:
        """Il corto di quello studio con quel titolo, anche se il più famoso con lo stesso
        titolo è un altro film («Pazzo di te») o il nome è scritto male («Duck Dogers…»)."""
        words = title.split()
        queries = [title] + ([" ".join(words[-3:]), " ".join(words[:3]), " ".join(words[-2:])] if len(words) > 3 else [])
        tried: set[int] = set()
        for query in dict.fromkeys(queries):
            items = [i for i in self._get("/search/movie", query=query, language=LANGUAGE,
                                          include_adult="false").get("results", [])
                     if ANIMATION_ID in (i.get("genre_ids") or []) and i["id"] not in tried]
            ranked = sorted((self._to_match(i) for i in items), key=lambda m: -title_likeness(title, m))
            for cand in ranked[:3]:
                tried.add(cand.tmdb_id)
                if title_likeness(title, cand) < 0.6:
                    break
                full = self.details(cand.tmdb_id)
                if full is not None and full.is_short and full.studio == studio:
                    return full
        return None

    @staticmethod
    def _key(title: str, year: int | None, media: str) -> str:
        key = f"{_norm(title)}|{year or ''}"
        return f"tv|{key}" if media == "tv" else key

    @staticmethod
    def _usable(entry: dict | None) -> bool:
        """Una ricerca salvata vale per 6 mesi; una ricerca SENZA risultato solo se fatta
        con le regole attuali (con regole nuove si riprova: «Greystoke» ora si trova)."""
        if entry is None or time.time() - entry["t"] >= CACHE_MAX_AGE:
            return False
        return bool(entry["v"]) or entry.get("rv") == SEARCH_RULES

    def cached_match(self, title: str, year: int | None, media: str = "movie",
                     hint: str | None = None) -> tuple[bool, MovieMatch | None]:
        """Solo dalla cache su disco, senza internet: (trovato in cache, film)."""
        key = self._key(title, year, media) + (f"|in:{hint}" if hint else "")
        with self._cache_lock:
            entry = self._cache.get(key)
            if not self._usable(entry):
                return False, None
            cached = entry["v"]
            fetched = entry["t"]
        if not cached:
            return True, None
        match = MovieMatch.from_dict(cached)
        match.fetched = fetched
        return True, match

    def remember_alias(self, old: tuple[str, int | None], new: tuple[str, int | None]) -> None:
        """Dopo una rinomina il nuovo nome del file punta allo stesso riconoscimento, così
        all'analisi successiva (anche offline) non serve cercarlo di nuovo. La data resta
        quella originale: la scadenza dei 6 mesi non si allunga."""
        old_key = f"{_norm(old[0])}|{old[1] or ''}"
        new_key = f"{_norm(new[0])}|{new[1] or ''}"
        with self._cache_lock:
            entry = self._cache.get(old_key)
            if entry is not None and new_key not in self._cache:
                self._cache[new_key] = dict(entry)

    def best_match(self, title: str, year: int | None, media: str = "movie",
                   hint: str | None = None) -> MovieMatch | None:
        """Il titolo più probabile. `hint` (il nome della cartella, senza spazi) premia i
        risultati che lo contengono: «dragonball» sceglie «Dragon Ball Z - Il più forte del
        mondo» fra i tanti «Il più forte del mondo»."""
        key = self._key(title, year, media) + (f"|in:{hint}" if hint else "")
        with self._cache_lock:
            entry = self._cache.get(key)
            if self._usable(entry):
                cached = entry["v"]
                if not cached:
                    return None
                match = MovieMatch.from_dict(cached)
                match.fetched = entry["t"]
                return match

        result = self._find(title, year, self.search_tv if media == "tv" else self.search, hint)
        if result:
            result.fetched = time.time()
        with self._cache_lock:
            self._cache[key] = {"t": time.time(), "v": result.to_dict() if result else None, "rv": SEARCH_RULES}
        return result

    def _find(self, title: str, year: int | None, search=None, hint: str | None = None) -> MovieMatch | None:
        search = search or self.search
        candidates: list[MovieMatch] = []
        if year:
            candidates = search(title, year)
        if not candidates:
            # Senza filtro anno: le date di uscita italiane possono differire di un anno
            candidates = search(title)
            if year:
                near = [m for m in candidates if m.year and abs(m.year - year) <= 1]
                candidates = near or candidates
        shortened = False
        if not candidates:
            # Ultimo tentativo: togliamo l'ultima parola (spesso residuo del gruppo)
            words = title.split()
            if len(words) > 2:
                candidates = search(" ".join(words[:-1]), year)
                shortened = True
        if not candidates:
            return None

        query = _norm(title)

        def likeness(m: MovieMatch) -> float:
            sim = max(_similarity(title, m.title), _similarity(title, m.original_title))
            # «La vendetta divina» dentro «Dragon Ball Z - La vendetta divina»: è lui
            if len(query) >= 10 and (query in _norm(m.title) or query in _norm(m.original_title)):
                sim = max(sim, 0.75)
            # «Greystoke» → «Greystoke - La leggenda di Tarzan…»: il titolo comincia così
            elif len(query) >= 6 and any(_norm(t).startswith(query + " ") for t in (m.title, m.original_title)):
                sim = max(sim, 0.7)
            return sim

        def in_folder(m: MovieMatch) -> bool:
            return bool(hint) and any(hint in _norm(t).replace(" ", "") for t in (m.title, m.original_title))

        def score(m: MovieMatch) -> float:
            s = likeness(m) * 3
            if year and m.year:
                s += 1.5 if m.year == year else (0.8 if abs(m.year - year) == 1 else -1)
            if in_folder(m):
                s += 1.5
            return s

        ranked = sorted(candidates[:10], key=score, reverse=True)
        best = ranked[0]
        sim = likeness(best)
        if in_folder(best):
            sim = max(sim, 0.6)
        # Se non c'è anno e la somiglianza è bassa, meglio "da verificare" che sbagliare
        if sim < 0.45 and not (year and best.year == year):
            return None
        # trovato solo togliendo una parola: deve somigliare davvero («Lillo e…» non è «Lillo e Greg»)
        if shortened and sim < 0.6 and not (year and best.year == year):
            return None
        return best

    # ---------------------------------------------------------------- Poster
    def poster(self, poster_path: str | None, size: str = "w342") -> Path | None:
        if not poster_path:
            return None
        name = f"{size}_{poster_path.strip('/')}"
        # Prima l'archivio sull'hard disk (viaggia con i film), poi la cache del PC;
        # le miniature della ricerca manuale (w92) restano solo sul PC
        folders = [cache_dir() / "posters"]
        if self.library_posters is not None and size != "w92":
            folders.insert(0, self.library_posters)
        if self.catalog_posters is not None and size != "w92":
            # il catalogo di tutti i dischi: si legge e basta (non si copia sul disco aperto)
            try:
                st = (self.catalog_posters / name).stat()
                if st.st_size > 0 and time.time() - st.st_mtime < CACHE_MAX_AGE \
                        and not any((f / name).exists() for f in folders):
                    return self.catalog_posters / name
            except OSError:
                pass
        for folder in folders:
            try:
                st = (folder / name).stat()
                if st.st_size > 0 and time.time() - st.st_mtime < CACHE_MAX_AGE:
                    if folder is not folders[0]:
                        # già scaricata su questo PC: se ne mette una copia sull'hard disk
                        # (copy2 conserva la data, quindi la scadenza non si allunga)
                        try:
                            shutil.copy2(folder / name, folders[0] / name)
                        except OSError:
                            pass
                    return folder / name
            except OSError:
                pass
        try:
            resp = self._session().get(f"{IMAGE_BASE}{size}{poster_path}", timeout=20)
            if not resp.ok:
                return None
        except requests.RequestException:
            return None
        for folder in folders:
            try:
                (folder / name).write_bytes(resp.content)
                return folder / name
            except OSError:
                continue
        return None
