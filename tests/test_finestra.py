"""Prova d'avvio della finestra principale (senza schermo): verifica che le parti
in cui è divisa (window_ui, window_views, window_analysis, window_actions,
window_detail) stiano insieme e che i passaggi principali non vadano in errore."""

import os

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
QtWidgets = pytest.importorskip("PySide6.QtWidgets")

from conftest import make_files, match  # noqa: E402
from reorder_film.config import Settings  # noqa: E402
from reorder_film.organizer import mark_series, scan_folder  # noqa: E402


@pytest.fixture
def window(monkeypatch):
    # impostazioni finte: mai lette né scritte in %APPDATA%
    monkeypatch.setattr(Settings, "load", classmethod(lambda cls: cls(api_key="", last_folder="")))
    monkeypatch.setattr(Settings, "save", lambda self: None)
    from reorder_film.gui.main_window import MainWindow as _MW  # noqa: N814
    monkeypatch.setattr(_MW, "open_welcome", lambda self: False)  # niente finestra guidata
    app = QtWidgets.QApplication.instance() or QtWidgets.QApplication([])
    from reorder_film.gui.main_window import MainWindow
    win = MainWindow()
    yield win
    win.model.set_movies([], win.root)
    win.deleteLater()
    app.processEvents()


def test_finestra_con_film_e_serie(window, tmp_path):
    make_files(tmp_path, [
        "Inception (2010).mkv",
        "Serie TV/Dramma/Breaking Bad (2008)/Stagione 01/Breaking Bad - S01E01 - Pilota.mkv",
        "Serie TV/Dramma/Breaking Bad (2008)/Stagione 01/Breaking Bad - S01E02 - Il gatto.mkv",
    ])
    movies = scan_folder(tmp_path, recursive=True, should_stop=lambda: False)
    film = next(m for m in movies if m.kind == "film")
    film.match = match(27205, "Inception", 2010, ["Fantascienza"], directors=["Christopher Nolan"])
    film.status = "Riconosciuto"
    mark_series(movies)

    window.root = tmp_path
    window._on_scanned(movies)
    window._replan()
    for content in ("film", "tv", ""):
        window._set_content(content)
    for view in ("home", "grid", "list"):
        window._set_view(view, save=False)
    for mode in ("organize", "cinema"):
        window._set_mode(mode, save=False)
    window._refresh_genres()
    window._refresh_periods()
    window._refresh_directors()
    window._refresh_qualities()
    window.reset_filters()
    window._update_stats()
    for m in movies:
        window._show_detail(m)
    window._show_detail(None)
    assert window.model.rowCount() == len(movies)


def test_finestra_vuota(window):
    window._on_scanned([])
    window._update_stats()
    window._show_detail(None)
    assert window.model.rowCount() == 0


def test_film_scelto_come_episodio_si_unisce_alla_serie(window, tmp_path):
    make_files(tmp_path, [
        "Bravo Dooby Doo.avi",
        "Serie TV/Animazione/Johnny Bravo (1997)/Stagione 01/Johnny Bravo - S01E01 - Johnny e il bebè.mkv",
    ])
    movies = scan_folder(tmp_path, recursive=True, should_stop=lambda: False)
    show = match(1234, "Johnny Bravo", 1997, ["Animazione"])
    show.media = "tv"
    show.seasons = {"1": [[1, "Johnny e il bebè", ""], [8, "Bravo Dooby Doo", ""]]}
    episode = next(m for m in movies if m.kind == "episode")
    episode.match, episode.status = show, "Riconosciuto"
    film = next(m for m in movies if m.kind == "film")
    window.root = tmp_path
    window._on_scanned(movies)

    window._make_episode(film, show, 1, 8, "Bravo Dooby Doo")
    window._after_movie_edit([film])
    assert film.kind == "episode" and film.episode_title == "Bravo Dooby Doo"
    assert len(episode.series_group) == 2 and film in episode.series_group
    window._replan()
    assert film.target is not None
    assert film.target.name == "Johnny Bravo - S01E08 - Bravo Dooby Doo.avi"
    assert film.target.parent == tmp_path / "Serie TV" / "Animazione" / "Johnny Bravo (1997)" / "Stagione 01"
