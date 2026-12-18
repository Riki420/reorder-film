"""Cerca → Film / Serie TV: un file non riconosciuto come episodio («Bravo Dooby Doo»)
diventa l'episodio scelto a mano, e la scelta resta (anche dopo una nuova analisi)."""

import os
import sqlite3
from pathlib import Path

import pytest
from conftest import make_files, match

from reorder_film import organizer
from reorder_film.library import DB_NAME, LIBRARY_DIR, Library
from reorder_film.organizer import MovieFile, apply, plan, scan_folder
from reorder_film.parser import parse_filename


def johnny():
    show = match(1234, "Johnny Bravo", 1997, ["Animazione"])
    show.media = "tv"
    show.season_counts = {"1": 13, "2": 13}
    show.seasons = {"1": [[n, f"Titolo {n}", "1997-07-14"] for n in range(1, 14)]}
    show.seasons["1"][7][1] = "Bravo Dooby Doo"
    return show


def make_episode(movie, show, season=1, number=8):
    movie.match = show
    movie.status = "Riconosciuto"
    movie.manual_kind, movie.manual_season, movie.manual_episode = "episode", season, number
    movie.manual_title, movie.manual_year = show.title, show.year
    organizer.apply_manual_kind(movie)
    organizer.assign_episode_titles([movie])


def test_codice_della_scelta():
    m = MovieFile(path=Path("x.mkv"), parsed=parse_filename("x"))
    organizer.set_manual_kind_code(m, "episode:2:14")
    assert (m.manual_kind, m.manual_season, m.manual_episode) == ("episode", 2, 14)
    assert organizer.manual_kind_code(m) == "episode:2:14"
    organizer.set_manual_kind_code(m, "film")
    assert organizer.manual_kind_code(m) == "film"
    organizer.set_manual_kind_code(m, "episode:x:0")  # testo non valido: nessun cambiamento
    assert organizer.manual_kind_code(m) == "film"


def test_film_diventa_episodio_e_va_nella_serie(tmp_path):
    make_files(tmp_path, ["Bravo Dooby Doo.avi"])
    movies = scan_folder(tmp_path)
    assert movies[0].kind == "film"
    make_episode(movies[0], johnny())
    m = movies[0]
    assert m.kind == "episode" and m.episode.code == "S01E08"
    assert m.episode_title == "Bravo Dooby Doo"
    organizer.mark_series(movies)
    plan(movies, tmp_path, rename=True, organize=True, unmatched_folder=True)
    expected = (r"Serie TV\Animazione\Johnny Bravo (1997)\Stagione 01"
                r"\Johnny Bravo - S01E08 - Bravo Dooby Doo.avi")
    assert str(m.target.relative_to(tmp_path)) == expected
    apply(movies, tmp_path)
    assert (tmp_path / expected).exists()


def test_la_scelta_resta_dopo_una_nuova_analisi(tmp_path):
    make_files(tmp_path, ["Bravo Dooby Doo.avi"])
    movies = scan_folder(tmp_path)
    make_episode(movies[0], johnny())
    organizer.remember_manual(movies)  # scelte sul PC (senza archivio)

    again = scan_folder(tmp_path)[0]
    assert again.kind == "episode"
    assert again.episode.code == "S01E08"
    assert again.parsed.title == "Johnny Bravo"  # si cerca la serie, non «Bravo Dooby Doo»


def test_la_scelta_resta_nell_archivio(tmp_path):
    make_files(tmp_path, ["Bravo Dooby Doo.avi"])
    movies = scan_folder(tmp_path)
    make_episode(movies[0], johnny())
    lib = Library(tmp_path)
    assert lib.open()
    lib.save(movies)
    lib.close()
    # sull'altro PC: niente scelte in %APPDATA%, solo l'archivio sull'hard disk
    organizer._manual_path().unlink(missing_ok=True)

    again = scan_folder(tmp_path)
    assert again[0].kind == "film"
    lib = Library(tmp_path)
    lib.open()
    loaded, _ = lib.load_into(again)
    m = again[0]
    assert loaded == [0]
    assert m.kind == "episode" and m.episode.code == "S01E08"
    assert m.match.title == "Johnny Bravo" and m.match.is_tv
    lib.close()


def test_episodio_diventa_film(tmp_path):
    make_files(tmp_path, ["Serie TV/Animazione/Scooby (2000)/Stagione 01/Scooby S01E01.mkv"])
    movies = scan_folder(tmp_path)
    m = movies[0]
    assert m.kind == "episode"
    m.manual_kind = "film"
    organizer.apply_manual_kind(m)
    m.match = match(99, "Scooby-Doo", 2002, ["Commedia"])
    assert m.kind == "film" and m.episode is None
    organizer.remember_manual(movies)
    assert scan_folder(tmp_path)[0].kind == "film"


def test_archivio_vecchio_senza_colonna(tmp_path):
    """Un archivio creato prima della 3.4 riceve la colonna nuova senza perdere niente."""
    folder = tmp_path / LIBRARY_DIR
    folder.mkdir()
    with sqlite3.connect(str(folder / DB_NAME)) as c:
        c.execute("CREATE TABLE film (key TEXT PRIMARY KEY, path TEXT NOT NULL, size INTEGER, tmdb_id INTEGER, "
                  "manual_title TEXT, manual_year INTEGER, manual_genre TEXT, updated REAL NOT NULL)")
        c.execute("INSERT INTO film VALUES ('a.mkv', 'a.mkv', 1, NULL, 'Vacanze', NULL, 'Documentario', 1)")
    c.close()
    make_files(tmp_path, ["a.mkv"])
    movies = scan_folder(tmp_path)
    lib = Library(tmp_path)
    assert lib.open()
    lib.load_into(movies)
    assert movies[0].manual_genre == "Documentario"
    make_files(tmp_path, ["b.avi"])
    movies = scan_folder(tmp_path)
    make_episode(next(m for m in movies if m.path.name == "b.avi"), johnny())
    lib.save(movies)
    # copia di sicurezza e ripristino portano anche la scelta
    backup = lib.backup()
    assert backup is not None
    info = lib.backups()[0]
    assert lib.restore(info) == 2
    organizer._manual_path().unlink(missing_ok=True)
    again = scan_folder(tmp_path)
    lib.load_into(again)
    assert next(m for m in again if m.path.name == "b.avi").episode.code == "S01E08"
    lib.close()


# ------------------------------------------------------------- finestra Cerca
QtWidgets = pytest.importorskip("PySide6.QtWidgets")


class FakeClient:
    def __init__(self):
        self.show = johnny()
        self.show.season_counts = None  # come dalla ricerca: le stagioni arrivano dai dettagli
        self.show.seasons = None

    def search(self, q, year=None):
        return [match(5, "Un film", 2000, ["Commedia"])]

    def search_tv(self, q, year=None):
        return [self.show]

    def tv_details(self, tmdb_id):
        return johnny()

    def season_episodes(self, show, season, offline=False):
        show.seasons = show.seasons or {}
        show.seasons[str(season)] = johnny().seasons.get(str(season), [])
        return show.seasons[str(season)]


def _wait(app, cond, ms=3000):
    from PySide6.QtCore import QElapsedTimer
    t = QElapsedTimer()
    t.start()
    while not cond() and t.elapsed() < ms:
        app.processEvents()
    assert cond()


def test_finestra_cerca_sceglie_l_episodio(tmp_path):
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    app = QtWidgets.QApplication.instance() or QtWidgets.QApplication([])
    from reorder_film.gui.dialogs import ManualSearchDialog
    from reorder_film.gui.workers import PosterLoader

    make_files(tmp_path, ["Bravo Dooby Doo.avi"])
    movie = scan_folder(tmp_path)[0]
    loader = PosterLoader()
    loader.request = lambda *a, **k: None
    dlg = ManualSearchDialog(movie, FakeClient(), loader)
    _wait(app, lambda: dlg.results.count() == 1)
    assert dlg.ok_btn.text() == "Usa questo film"

    dlg.media_btns["tv"].click()
    _wait(app, lambda: dlg.results.count() == 1 and "Johnny" in dlg.results.item(0).text())
    assert "episodio" in dlg.ok_btn.text()
    dlg.ok_btn.click()  # → stagione ed episodio
    assert dlg.pages.currentIndex() == 1
    _wait(app, lambda: dlg.episodes.count() == 13)
    assert dlg.season_combo.count() == 2
    assert "Bravo Dooby Doo" in dlg.episodes.item(7).text()
    dlg.episodes.setCurrentRow(7)
    dlg.ok_btn.click()
    assert dlg.result() == QtWidgets.QDialog.DialogCode.Accepted
    assert (dlg.media, dlg.season, dlg.episode_num) == ("tv", 1, 8)
    assert dlg.chosen.title == "Johnny Bravo"
