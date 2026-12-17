"""Archivio sull'hard disk: salvataggio, ritrovamento, scadenza dei dati TMDb."""

import sqlite3
import time

from conftest import make_files, match

from reorder_film.library import DB_NAME, LIBRARY_DIR, Library
from reorder_film.organizer import scan_folder

PULP = match(680, "Pulp Fiction", 1994, ["Thriller", "Crime"], directors=["Quentin Tarantino"],
             collection=None)


def _saved(root, names):
    make_files(root, names)
    movies = scan_folder(root)
    lib = Library(root)
    assert lib.open()
    return lib, movies


def test_salva_e_ricarica(tmp_path):
    lib, movies = _saved(tmp_path, ["pulp.mkv", "filmino.mp4"])
    by_name = {m.path.name: m for m in movies}
    by_name["filmino.mp4"].manual_title = "Vacanze 2019"
    by_name["filmino.mp4"].manual_genre = "Documentario"
    by_name["pulp.mkv"].match = PULP
    lib.save(movies)
    lib.close()

    again = scan_folder(tmp_path)
    lib = Library(tmp_path)
    lib.open()
    loaded, stale = lib.load_into(again)
    by_name = {m.path.name: m for m in again}
    assert stale == {}
    assert by_name["pulp.mkv"].match.title == "Pulp Fiction"
    assert by_name["pulp.mkv"].match.directors == ["Quentin Tarantino"]
    assert by_name["filmino.mp4"].manual_genre == "Documentario"
    lib.close()


def test_cartella_nascosta_e_ignorata_dalla_scansione(tmp_path):
    lib, _ = _saved(tmp_path, ["pulp.mkv"])
    assert (tmp_path / LIBRARY_DIR / DB_NAME).is_file()
    assert [m.path.name for m in scan_folder(tmp_path)] == ["pulp.mkv"]
    lib.close()


def test_file_rinominato_fuori_dall_app_si_ritrova(tmp_path):
    lib, movies = _saved(tmp_path, ["pulp.mkv"])
    movies[0].match = PULP
    lib.save(movies)
    (tmp_path / "pulp.mkv").rename(tmp_path / "rinominato a mano.mkv")
    again = scan_folder(tmp_path)
    loaded, _ = lib.load_into(again)
    assert loaded == [0] and again[0].match.tmdb_id == 680
    lib.close()


def test_dati_tmdb_scaduti_dopo_sei_mesi(tmp_path):
    lib, movies = _saved(tmp_path, ["pulp.mkv"])
    movies[0].match = PULP
    lib.save(movies)
    lib.close()
    with sqlite3.connect(tmp_path / LIBRARY_DIR / DB_NAME) as con:
        con.execute("UPDATE tmdb SET fetched = ?", (time.time() - 200 * 86400,))
    lib = Library(tmp_path)
    lib.open()  # all'apertura i dati vecchi vengono cancellati
    assert lib.stats() == {"film": 1, "tmdb": 0}
    again = scan_folder(tmp_path)
    loaded, stale = lib.load_into(again)
    assert loaded == [] and stale == {0: 680}  # resta l'ID: si riscarica senza cercare di nuovo
    lib.close()


def test_file_eliminato_tolto_dall_archivio(tmp_path):
    lib, movies = _saved(tmp_path, ["pulp.mkv"])
    movies[0].match = PULP
    lib.save(movies)
    lib.remove([movies[0].path])
    assert lib.stats()["film"] == 0
    lib.close()


def test_dopo_lo_spostamento_resta_una_voce_sola(tmp_path):
    lib, movies = _saved(tmp_path, ["pulp.mkv"])
    movies[0].match = PULP
    lib.save(movies)
    new = tmp_path / "Thriller" / "Pulp Fiction (1994).mkv"
    new.parent.mkdir()
    movies[0].path.rename(new)
    movies[0].path = new
    lib.save(movies)
    with sqlite3.connect(tmp_path / LIBRARY_DIR / DB_NAME) as con:
        assert con.execute("SELECT path FROM film").fetchall() == [("Thriller/Pulp Fiction (1994).mkv",)]
    lib.close()


def test_archivio_trasferito_dalla_cartella_film(tmp_path):
    """Prima la collezione era E:\\Film; ora è E:\\ con dentro Film e Serie TV."""
    film_root = tmp_path / "Film"
    lib, movies = _saved(film_root, ["Thriller/pulp.mkv"])
    movies[0].match = PULP
    lib.save(movies)
    lib.close()

    disk = Library(tmp_path)
    assert disk.open()
    again = scan_folder(tmp_path)
    loaded, _ = disk.load_into(again)
    assert loaded == [0] and again[0].match.tmdb_id == 680
    disk.close()
