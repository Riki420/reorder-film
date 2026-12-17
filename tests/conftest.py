"""Strumenti comuni ai test: nessun test usa internet né tocca i dati veri dell'utente."""

from __future__ import annotations

import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from reorder_film.organizer import MovieFile  # noqa: E402
from reorder_film.parser import parse_filename  # noqa: E402
from reorder_film.tmdb import MovieMatch, _norm  # noqa: E402


@pytest.fixture(autouse=True)
def appdata_isolata(tmp_path_factory, monkeypatch):
    """Impostazioni, cache e registri per annullare in una cartella temporanea,
    mai in %APPDATA%\\ReorderFilm (e fuori dalla cartella dei film del test)."""
    folder = tmp_path_factory.mktemp("appdata")
    monkeypatch.setenv("APPDATA", str(folder))
    return folder


@pytest.fixture(autouse=True)
def niente_internet(monkeypatch):
    """Qualsiasi tentativo di chiamare TMDb fa fallire il test."""
    import requests

    def vietato(*_a, **_k):
        raise AssertionError("I test non devono usare internet")

    monkeypatch.setattr(requests.Session, "get", vietato)


def match(tmdb_id: int, title: str, year: int | None, genres: list[str], *,
          original: str | None = None, collection: tuple[int, str] | None = None,
          directors: list[str] | None = None, sport: bool = False) -> MovieMatch:
    m = MovieMatch(
        tmdb_id=tmdb_id, title=title, original_title=original or title, year=year,
        genre=genres[0] if genres else None, genres=list(genres), poster_path=f"/p{tmdb_id}.jpg",
        overview="", vote=7.0,
    )
    m.collection_id, m.collection = collection if collection else (None, None)
    m.collection_checked = True
    m.directors = directors or []
    m.sport = sport
    return m


def movie(path: Path, m: MovieMatch | None = None, **kwargs) -> MovieFile:
    mf = MovieFile(path=path, parsed=parse_filename(path.stem), **kwargs)
    mf.match = m
    mf.status = "Riconosciuto" if m else "Non trovato"
    return mf


def make_files(root: Path, names: list[str]) -> list[Path]:
    """Crea file finti di dimensione diversa (serve all'archivio per ritrovarli)."""
    paths = []
    for i, name in enumerate(names):
        p = root / name
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_bytes(b"x" * (100 + i))
        paths.append(p)
    return paths


class FakeTMDb:
    """TMDb finto: risponde solo ai titoli che conosce (confronto come quello vero)."""

    def __init__(self, films: dict[str, MovieMatch]):
        self.films = {_norm(k): v for k, v in films.items()}
        self.queries: list[str] = []

    def best_match(self, title: str, year: int | None):
        self.queries.append(title)
        return self.films.get(_norm(title))

    def cached_match(self, title: str, year: int | None):
        found = self.films.get(_norm(title))
        return (found is not None), found
