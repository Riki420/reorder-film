"""Serie TV: riconosciute e lasciate intatte (l'app per ora gestisce solo i film)."""

from pathlib import Path

import pytest
from conftest import make_files, match

from reorder_film.organizer import apply, plan, scan_folder
from reorder_film.parser import episode_numbers, is_tv_episode


@pytest.mark.parametrize("name, expected", [
    ("Breaking.Bad.S01E02.720p.ITA", (1, 2)),
    ("La.Casa.di.Carta.1x03", (1, 3)),
    ("Stranger Things - Stagione 2 Episodio 4", (2, 4)),
    ("Friends S05E14E15 ITA", (5, 14)),
    ("Lost.s1.e05", (1, 5)),
    ("The Office Season 3 Episode 10", (3, 10)),
    # film: nessun episodio
    ("Pulp Fiction [m1080p] (1994)", None),
    ("Film 1920x1080 2019", None),
    ("Star Wars Episodio IV", None),
    ("Blade Runner 2049", None),
    ("Fast X (2023)", None),
    ("Se7en", None),
])
def test_numeri_episodio(name, expected):
    assert episode_numbers(name) == expected


@pytest.mark.parametrize("rel, expected", [
    (r"Serie TV\Lost\Pilota.mkv", True),           # dentro una cartella «Serie TV»
    (r"Lost\Season 1\Pilota.mkv", True),           # cartella di stagione
    (r"Lost\Stagione 01\01 - Pilota.mkv", True),
    (r"Azione\Pulp Fiction (1994).mkv", False),
    (r"Fantascienza\Avatar (2009)\Avatar (2009) - CD1.avi", False),
])
def test_episodio_dalla_cartella(tmp_path, rel, expected):
    assert is_tv_episode(tmp_path / rel, tmp_path) is expected


def test_la_radice_stessa_puo_chiamarsi_serie(tmp_path):
    root = tmp_path / "Serie"
    assert not is_tv_episode(root / "Pulp Fiction (1994).mkv", root)


def test_ciak_non_tocca_le_serie(tmp_path):
    episodes_names = ["Breaking.Bad.S01E01.mkv", "Breaking.Bad.S01E01.ITA.srt",
                      r"Lost\Season 1\Pilota.mkv", r"Serie TV\Friends\Friends 05.mkv"]
    make_files(tmp_path, episodes_names + ["pulp.fiction.1994.mkv"])
    before = {p: p.stat().st_mtime for p in tmp_path.rglob("*") if p.is_file()}

    found: list[Path] = []
    movies = scan_folder(tmp_path, episodes=found)
    assert [m.path.name for m in movies] == ["pulp.fiction.1994.mkv"]
    assert sorted(p.name for p in found) == ["Breaking.Bad.S01E01.mkv", "Friends 05.mkv", "Pilota.mkv"]

    movies[0].match = match(680, "Pulp Fiction", 1994, ["Thriller"])
    plan(movies, tmp_path, rename=True, organize=True, unmatched_folder=True)
    apply(movies, tmp_path)
    for path in before:
        if path.name.startswith("pulp"):
            assert not path.exists()  # il film sì, è stato sistemato
        else:
            assert path.exists(), f"{path} è stato spostato!"  # le serie e i loro sottotitoli no


def test_anche_un_episodio_finito_fra_i_film_non_si_sposta(tmp_path):
    from conftest import movie
    ep = movie(tmp_path / "Breaking.Bad.S01E01.mkv", match(1396, "Breaking Bad", 2008, ["Dramma"]))
    plan([ep], tmp_path, True, True, True)
    assert ep.target is None
