"""Ricerca del film: parti nel titolo, lettere camuffate, titolo scritto a mano, offline."""

from conftest import FakeTMDb, match, movie

from reorder_film.gui.workers import lookup_movie

HP1 = match(12444, "Harry Potter e i Doni della Morte - Parte 1", 2010, ["Avventura"])
HP2 = match(12445, "Harry Potter e i Doni della Morte - Parte 2", 2011, ["Avventura"])
TITANIC = match(597, "Titanic", 1997, ["Dramma"])
GARFIELD = match(137116, "Garfield - Il film", 2004, ["Commedia"])
MISTER = match(456740, "Mister Felicità", 2017, ["Commedia"])


def test_parte_nel_titolo_trova_il_film_giusto(tmp_path):
    # TMDb senza parte risponderebbe "Parte 2": era il bug di Harry Potter
    tmdb = FakeTMDb({"Harry Potter e i doni della morte Parte 1": HP1,
                     "Harry Potter e i doni della morte": HP2})
    m = movie(tmp_path / "Harry Potter e i doni della morte parte 1.mp4")
    assert lookup_movie(tmdb, m) is HP1


def test_parte_che_non_e_nel_titolo_cerca_senza(tmp_path):
    tmdb = FakeTMDb({"Titanic Parte 1": TITANIC, "Titanic": TITANIC})
    m = movie(tmp_path / "Titanic Part 1 1997.mp4")
    assert lookup_movie(tmdb, m) is TITANIC  # Titanic non ha "Parte 1" nel titolo: è un pezzo


def test_lettere_camuffate(tmp_path):
    tmdb = FakeTMDb({"Garfield": GARFIELD})
    m = movie(tmp_path / "G4rf1eld.mp4")
    assert lookup_movie(tmdb, m) is GARFIELD
    assert tmdb.queries == ["G4rf1eld", "Garfield"]  # prima il nome com'è


def test_titolo_scritto_a_mano(tmp_path):
    tmdb = FakeTMDb({"Mister Felicità": MISTER})
    m = movie(tmp_path / "xyz_qwe_1080p.mp4", manual_title="Mister Felicità")
    assert lookup_movie(tmdb, m) is MISTER


def test_offline_usa_solo_la_cache(tmp_path):
    tmdb = FakeTMDb({"Garfield": GARFIELD})
    found, m = lookup_movie(tmdb, movie(tmp_path / "G4rf1eld.mp4"), offline=True)
    assert found and m is GARFIELD
    found, m = lookup_movie(tmdb, movie(tmp_path / "Sconosciuto.mp4"), offline=True)
    assert not found and m is None
