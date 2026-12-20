"""Strumenti comuni ai test: nessun test usa internet né tocca i dati veri dell'utente."""

from __future__ import annotations

import os
import sys
from pathlib import Path

os.environ.setdefault("REORDERFILM_TEMA", "scuro")   # i test non dipendono dal tema scelto sul PC

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from reorder_film.organizer import MovieFile  # noqa: E402
from reorder_film.parser import parse_filename  # noqa: E402
from reorder_film.tmdb import MovieMatch, _norm  # noqa: E402


_QT_APP = None  # l'applicazione Qt della sessione: deve vivere fino alla fine dei test


@pytest.fixture(autouse=True, scope="session")
def qt_app():
    """Una sola QApplication per tutti i test, tenuta da parte: se la si crea e la si butta
    via mentre esistono ancora finestre, Qt va in crash all'uscita di Python."""
    global _QT_APP
    import os
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    try:
        from PySide6.QtWidgets import QApplication
    except ImportError:  # senza PySide6 i test della finestra si saltano da soli
        yield None
        return
    _QT_APP = QApplication.instance() or QApplication([])
    yield _QT_APP
    # fine dei test: finestre e immagini via finché l'applicazione c'è ancora (le finestre
    # di prova senza «genitore» altrimenti verrebbero distrutte dopo, e Qt andrebbe in crash)
    import gc
    from reorder_film.gui import icons
    from PySide6.QtCore import QEvent
    gc.collect()               # le finestre di prova rimaste solo per riferimenti circolari
    for widget in QApplication.topLevelWidgets():
        widget.deleteLater()   # senza chiuderle: niente codice di chiusura da far girare
    QApplication.sendPostedEvents(None, QEvent.Type.DeferredDelete)
    QApplication.processEvents()
    gc.collect()
    icons.clear_cache()


@pytest.fixture(autouse=True)
def appdata_isolata(tmp_path_factory, monkeypatch):
    """Impostazioni, cache e registri per annullare in una cartella temporanea,
    mai in %APPDATA%\\ReorderFilm (e fuori dalla cartella dei film del test)."""
    folder = tmp_path_factory.mktemp("appdata")
    monkeypatch.setenv("APPDATA", str(folder))
    return folder


@pytest.fixture(autouse=True)
def niente_powershell(monkeypatch):
    """La salute del disco chiede a PowerShell: nei test una risposta immediata."""
    from reorder_film import diskhealth
    monkeypatch.setattr(diskhealth, "check", lambda root, timeout=20: None)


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

    def best_match(self, title: str, year: int | None, hint: str | None = None):
        self.queries.append(title)
        return self.films.get(_norm(title))

    def cached_match(self, title: str, year: int | None, hint: str | None = None):
        found = self.films.get(_norm(title))
        return (found is not None), found
