"""Copie di sicurezza dell'archivio sul PC: solo dati dell'utente, rotazione, ripristino."""

import shutil
import sqlite3

from conftest import make_files, match

from reorder_film import library as libmod
from reorder_film.library import DB_NAME, LIBRARY_DIR, Library, list_backups
from reorder_film.organizer import scan_folder

PULP = match(680, "Pulp Fiction", 1994, ["Thriller"])


def _collection(root):
    make_files(root, ["pulp.mkv", "filmino.mp4"])
    movies = scan_folder(root)
    by_name = {m.path.name: m for m in movies}
    by_name["pulp.mkv"].match = PULP
    by_name["filmino.mp4"].manual_title = "Vacanze 2019"
    by_name["filmino.mp4"].manual_genre = "Documentario"
    lib = Library(root)
    lib.open()
    lib.save(movies)
    return lib, movies


def test_copia_solo_dati_utente_sul_pc(tmp_path, appdata_isolata):
    lib, _ = _collection(tmp_path)
    path = lib.backup()
    assert path is not None and appdata_isolata in path.parents  # sul PC, non sull'HDD
    with sqlite3.connect(path) as con:
        assert con.execute("SELECT COUNT(*) FROM film").fetchone()[0] == 2
        assert con.execute("SELECT COUNT(*) FROM tmdb").fetchone()[0] == 0  # niente dati TMDb
    assert path.stat().st_size < 100_000  # pochi KB: nessun video
    lib.close()


def test_nessuna_copia_se_non_cambia_niente(tmp_path):
    lib, movies = _collection(tmp_path)
    first = lib.backup()
    assert lib.backup() == first
    movies[0].manual_genre = "Commedia"
    lib.save(movies)
    assert lib.backup() != first
    assert len(lib.backups()) == 2
    lib.close()


def test_si_tengono_le_ultime_dieci(tmp_path, monkeypatch):
    monkeypatch.setattr(libmod, "BACKUP_KEEP", 3)
    lib, movies = _collection(tmp_path)
    for genre in ["A", "B", "C", "D", "E"]:
        movies[0].manual_genre = genre
        lib.save(movies)
        lib.backup()
    assert len(lib.backups()) == 3
    lib.close()


def test_archivio_cancellato_si_ritrova_e_si_ripristina(tmp_path):
    lib, _ = _collection(tmp_path)
    lib.backup()
    lib.close()
    shutil.rmtree(tmp_path / LIBRARY_DIR)  # archivio perso

    movies = scan_folder(tmp_path)
    lib = Library(tmp_path)
    lib.open()
    assert lib.is_empty()
    found = lib.find_backup_for(movies)
    assert found is not None and found.films == 2
    assert lib.restore(found) == 2
    lib.load_into(movies)
    by_name = {m.path.name: m for m in movies}
    assert by_name["filmino.mp4"].manual_title == "Vacanze 2019"
    assert by_name["filmino.mp4"].manual_genre == "Documentario"
    assert lib.collection_id == found.collection_id  # le copie future restano della stessa collezione
    lib.close()


def test_copia_di_un_altra_collezione_non_viene_proposta(tmp_path):
    a = tmp_path / "A"
    lib, _ = _collection(a)
    lib.backup()
    lib.close()
    b = tmp_path / "B"
    make_files(b, ["altro film.mkv", "altro ancora.mp4", "terzo.avi"])
    other = Library(b)
    other.open()
    # le dimensioni dei file finti coincidono con quelle di A: si cambiano
    for i, m in enumerate(scan_folder(b)):
        m.path.write_bytes(b"y" * (5000 + i))
    assert other.find_backup_for(scan_folder(b)) is None
    other.close()


def test_archivio_rovinato_messo_da_parte(tmp_path):
    db = tmp_path / LIBRARY_DIR / DB_NAME
    db.parent.mkdir()
    db.write_bytes(b"questo non e' un database sqlite" * 100)
    lib = Library(tmp_path)
    assert lib.open() and lib.is_empty()
    assert list((tmp_path / LIBRARY_DIR).glob("collezione-rovinato-*.db"))
    lib.close()


def test_il_ripristino_si_puo_annullare(tmp_path):
    lib, movies = _collection(tmp_path)
    old = lib.backup()
    movies[0].manual_genre = "Commedia"
    lib.save(movies)
    info = next(b for b in list_backups() if b.path == old)
    lib.restore(info)  # salva prima lo stato attuale
    assert len(lib.backups()) == 2
    lib.close()


def test_copie_ravvicinate_restano_in_ordine(tmp_path):
    lib, movies = _collection(tmp_path)
    paths = []
    for genre in ["A", "B", "C", "D"]:
        movies[0].manual_genre = genre
        lib.save(movies)
        paths.append(lib.backup())
    names = [p.name for p in paths]
    assert names == sorted(names) and len(set(names)) == 4
    assert lib.backups()[0].path == paths[-1]  # la più recente per prima
    lib.close()


def test_visti_e_punto_raggiunto_nella_copia(tmp_path):
    lib, _ = _collection(tmp_path)
    lib.set_progress("tmdb:680", 3_000_000, 9_000_000, False)       # Pulp Fiction a metà
    lib.set_progress("file:filmino.mp4", 600_000, 600_000, True)     # visto
    first = lib.backup()
    with sqlite3.connect(first) as con:
        assert con.execute("SELECT COUNT(*) FROM progress").fetchone()[0] == 2
    con.close()
    lib.set_progress("tmdb:680", 3_010_000, 9_000_000, False)       # 10 secondi dopo: stessa copia
    assert lib.backup() == first
    lib.set_progress("tmdb:680", 4_000_000, 9_000_000, False)       # un quarto d'ora dopo: copia nuova
    second = lib.backup()
    assert second != first
    # l'archivio perde i visti: il ripristino li riporta
    lib.clear_progress(["tmdb:680", "file:filmino.mp4"])
    assert lib.progress() == {}
    lib.restore(next(b for b in lib.backups() if b.path == second))
    got = lib.progress()
    assert got["tmdb:680"][0] == 4_000_000 and got["file:filmino.mp4"][3] is True
    lib.close()


def test_copie_vecchie_senza_visti_tengono_quelli_attuali(tmp_path):
    lib, _ = _collection(tmp_path)
    old = lib.backup()
    with sqlite3.connect(old) as con:                               # come una copia di prima della 4.10
        con.execute("DROP TABLE progress")
    con.close()
    lib.set_progress("tmdb:680", 3_000_000, 9_000_000, False)
    lib.restore(next(b for b in lib.backups() if b.path == old))
    assert "tmdb:680" in lib.progress()
    lib.close()
