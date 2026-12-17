"""Piano delle cartelle, spostamenti veri su disco, annulla, doppioni, sottotitoli."""

from pathlib import Path

import pytest
from conftest import make_files, match, movie

from reorder_film import organizer
from reorder_film.organizer import (
    OFFLINE_STATUS, UNMATCHED_FOLDER, apply, check_writable, duplicates_of, mark_duplicates, plan,
    saga_folder_name, scan_folder, split_part, standard_sidecar_suffix, undo,
)

LOTR = (119, "Il Signore degli Anelli - Collezione")


def targets(movies, root):
    return {m.path.name: str(m.target.relative_to(root)) for m in movies if m.target}


# ------------------------------------------------------------------ piano
def test_film_normale_va_nella_cartella_del_genere(tmp_path):
    m = movie(tmp_path / "pulp.fiction.1994.mkv", match(680, "Pulp Fiction", 1994, ["Thriller", "Crime"]))
    plan([m], tmp_path, rename=True, organize=True, unmatched_folder=True)
    assert targets([m], tmp_path) == {"pulp.fiction.1994.mkv": r"Film\Thriller\Pulp Fiction (1994).mkv"}


def test_non_riconosciuto_va_in_da_verificare(tmp_path):
    m = movie(tmp_path / "Filmino 2019.mp4")
    plan([m], tmp_path, True, True, unmatched_folder=True)
    assert m.target == tmp_path / "Film" / UNMATCHED_FOLDER / "Filmino 2019.mp4"
    plan([m], tmp_path, True, True, unmatched_folder=False)
    assert m.target == m.path


def test_offline_e_mai_riconosciuto_resta_dove_e(tmp_path):
    m = movie(tmp_path / "Nuovo film.mp4")
    m.status = OFFLINE_STATUS
    plan([m], tmp_path, True, True, True)
    assert m.target is None


def test_senza_organizzare_rinomina_sul_posto(tmp_path):
    m = movie(tmp_path / "sub" / "pulp.fiction.mkv", match(680, "Pulp Fiction", 1994, ["Thriller"]))
    plan([m], tmp_path, rename=True, organize=False, unmatched_folder=True)
    assert m.target == tmp_path / "sub" / "Pulp Fiction (1994).mkv"


def test_saga_con_almeno_due_film_nello_stesso_genere(tmp_path):
    a = movie(tmp_path / "lotr1.mkv", match(120, "Il Signore degli Anelli - La Compagnia dell'Anello", 2001,
                                             ["Avventura", "Fantasy"], collection=LOTR))
    b = movie(tmp_path / "lotr2.mkv", match(121, "Il Signore degli Anelli - Le due torri", 2002,
                                             ["Fantasy", "Avventura"], collection=LOTR))
    plan([a, b], tmp_path, True, True, True)
    # tutta la saga nel genere del primo film uscito, anche se il secondo dice Fantasy
    assert a.target.parent == b.target.parent == tmp_path / "Film" / "Avventura" / "Il Signore degli Anelli"


def test_saga_con_un_solo_film_non_crea_cartella(tmp_path):
    a = movie(tmp_path / "avatar.mkv", match(19995, "Avatar", 2009, ["Fantascienza"],
                                             collection=(87096, "Avatar - Collezione")))
    plan([a], tmp_path, True, True, True)
    assert a.target.parent == tmp_path / "Film" / "Fantascienza"


def test_saghe_disattivate(tmp_path):
    a = movie(tmp_path / "a.mkv", match(120, "LOTR 1", 2001, ["Avventura"], collection=LOTR))
    b = movie(tmp_path / "b.mkv", match(121, "LOTR 2", 2002, ["Fantasy"], collection=LOTR))
    plan([a, b], tmp_path, True, True, True, group_sagas=False)
    assert a.target.parent == tmp_path / "Film" / "Avventura"
    assert b.target.parent == tmp_path / "Film" / "Fantasy"


def test_genere_a_mano_vale_per_tutta_la_saga(tmp_path):
    a = movie(tmp_path / "a.mkv", match(120, "LOTR 1", 2001, ["Avventura"], collection=LOTR))
    b = movie(tmp_path / "b.mkv", match(121, "LOTR 2", 2002, ["Avventura"], collection=LOTR), manual_genre="Fantasy")
    plan([a, b], tmp_path, True, True, True)
    assert a.target.parent == b.target.parent == tmp_path / "Film" / "Fantasy" / "Il Signore degli Anelli"


@pytest.mark.parametrize("name, expected", [
    ("Il Signore degli Anelli - Collezione", "Il Signore degli Anelli"),
    ("Harry Potter Collection", "Harry Potter"),
    ("Collezione di Rocky", "Rocky"),
    ("Ritorno al futuro: la trilogia", "Ritorno al futuro"),
])
def test_nome_cartella_saga(name, expected):
    assert saga_folder_name(name) == expected


# --------------------------------------------------------- film in più file
def test_cd1_cd2_in_una_cartella_propria(tmp_path):
    avatar = match(19995, "Avatar", 2009, ["Fantascienza"])
    cds = [movie(tmp_path / f"Avatar CD{i}.avi", avatar) for i in (1, 2)]
    plan(cds, tmp_path, True, True, True)
    assert targets(cds, tmp_path) == {
        "Avatar CD1.avi": r"Film\Fantascienza\Avatar (2009)\Avatar (2009) - CD1.avi",
        "Avatar CD2.avi": r"Film\Fantascienza\Avatar (2009)\Avatar (2009) - CD2.avi",
    }


def test_parte_nel_titolo_non_e_un_cd(tmp_path):
    hp1 = match(12444, "Harry Potter e i Doni della Morte - Parte 1", 2010, ["Avventura"])
    m = movie(tmp_path / "Harry Potter e i doni della morte parte 1.mp4", hp1)
    m.has_sibling_part = True
    assert split_part(m) is None
    plan([m], tmp_path, True, True, True)
    assert m.target.name == "Harry Potter e i Doni della Morte - Parte 1 (2010).mp4"


def test_part_senza_fratello_e_un_film_intero(tmp_path):
    m = movie(tmp_path / "Il Padrino pt1.mp4", match(238, "Il padrino", 1972, ["Dramma"]))
    assert split_part(m) is None
    m.has_sibling_part = True
    assert split_part(m) == 1


def test_la_scansione_trova_i_fratelli(tmp_path):
    make_files(tmp_path, ["Titanic Part 1 1997.mp4", "Titanic Part 2 1997.mp4", "Il Padrino pt1.mp4"])
    found = {m.path.name: m.has_sibling_part for m in scan_folder(tmp_path)}
    assert found == {"Titanic Part 1 1997.mp4": True, "Titanic Part 2 1997.mp4": True, "Il Padrino pt1.mp4": False}


def test_seconda_analisi_non_cambia_niente(tmp_path):
    """Dopo «Ciak, si gira!» rianalizzare non deve proporre altri spostamenti."""
    avatar = match(19995, "Avatar", 2009, ["Fantascienza"])
    hp1 = match(12444, "Harry Potter e i Doni della Morte - Parte 1", 2010, ["Avventura"])
    make_files(tmp_path, ["Avatar CD1.avi", "Avatar CD2.avi", "Harry Potter e i doni della morte parte 1.mp4"])
    films = {"Avatar": avatar, "Harry Potter e i doni della morte Parte 1": hp1}
    movies = scan_folder(tmp_path)
    for m in movies:
        m.match = films.get(m.parsed.title_with_part or m.parsed.title) or films.get(m.parsed.title)
    plan(movies, tmp_path, True, True, True)
    apply(movies, tmp_path)
    again = scan_folder(tmp_path)
    for m in again:
        m.match = avatar if "Avatar" in m.path.name else hp1
    plan(again, tmp_path, True, True, True)
    assert organizer.pending_changes(again) == []


# ------------------------------------------------------- spostamenti veri
def test_sposta_rinomina_e_annulla(tmp_path):
    video, sub = make_files(tmp_path, ["pulp.fiction.1994.mkv", "pulp.fiction.1994.ITA.srt"])
    [m] = scan_folder(tmp_path)
    assert m.sidecars == [sub]
    m.match = match(680, "Pulp Fiction", 1994, ["Thriller"])
    plan([m], tmp_path, True, True, True)
    log = apply([m], tmp_path)
    dest = tmp_path / "Film" / "Thriller"
    assert sorted(p.name for p in dest.iterdir()) == ["Pulp Fiction (1994).ita.srt", "Pulp Fiction (1994).mkv"]
    assert not video.exists() and not sub.exists()

    restored, errors = undo(log)
    assert errors == [] and restored == 2
    assert video.exists() and sub.exists()
    assert not dest.exists()  # cartella rimasta vuota: rimossa


def test_file_gia_esistente_non_viene_sovrascritto(tmp_path):
    make_files(tmp_path, ["Film/Thriller/Pulp Fiction (1994).mkv", "pulp.fiction.mkv"])
    m = movie(tmp_path / "pulp.fiction.mkv", match(680, "Pulp Fiction", 1994, ["Thriller"]))
    plan([m], tmp_path, True, True, True)
    assert m.target.name == "Pulp Fiction (1994) [2].mkv"


def test_cartella_scrivibile(tmp_path):
    assert check_writable(tmp_path) is None
    assert list(tmp_path.iterdir()) == []  # nessun file di prova lasciato in giro


# ---------------------------------------------------------------- doppioni
def test_doppioni(tmp_path):
    pulp = match(680, "Pulp Fiction", 1994, ["Thriller"])
    avatar = match(19995, "Avatar", 2009, ["Fantascienza"])
    titanic = match(597, "Titanic", 1997, ["Dramma"])
    movies = [
        movie(tmp_path / "Pulp Fiction 1994.mp4", pulp),
        movie(tmp_path / "Pulp.Fiction.1080p.mkv", pulp),
        movie(tmp_path / "Avatar CD1.avi", avatar),
        movie(tmp_path / "Avatar CD2.avi", avatar),
        movie(tmp_path / "Titanic 1997.mp4", titanic),
    ]
    assert mark_duplicates(movies) == 1
    assert [m.copies for m in movies] == [2, 2, 1, 1, 1]  # CD1 + CD2 sono un film solo
    assert duplicates_of(movies[0], movies) == [movies[1]]
    movies.append(movie(tmp_path / "Avatar 2009.mkv", avatar))
    assert mark_duplicates(movies) == 2
    assert movies[2].copies == 2


# -------------------------------------------------------------- sottotitoli
@pytest.mark.parametrize("suffix, expected", [
    (".ITA.srt", ".ita.srt"),
    (".srt", ".srt"),
    (".Forced.ITA.SRT", ".ita.forced.srt"),
    (".italian.srt", ".ita.srt"),
    (".eng.sdh.srt", ".eng.sdh.srt"),
    (".it.forced.ass", ".ita.forced.ass"),
    (".nfo", ".nfo"),
])
def test_nome_standard_sottotitoli(suffix, expected):
    assert standard_sidecar_suffix(suffix) == expected


def test_scelte_manuali_ricordate(tmp_path):
    m = movie(tmp_path / "xyz.mp4", manual_title="Il mio film", manual_year=2020, manual_genre="Commedia")
    organizer.remember_manual([m])
    [again] = [movie(tmp_path / "xyz.mp4")]
    organizer.restore_manual([again])
    assert (again.manual_title, again.manual_year, again.manual_genre) == ("Il mio film", 2020, "Commedia")


def test_genere_sportivo_e_due_generi(tmp_path):
    from reorder_film.tmdb import apply_sport_genre
    rocky = match(1366, "Rocky", 1976, ["Dramma"], sport=True)
    apply_sport_genre(rocky)
    cars = match(920, "Cars", 2006, ["Animazione", "Commedia"], sport=True)
    apply_sport_genre(cars)
    apply_sport_genre(rocky)  # ripetere non deve duplicare
    assert rocky.genres == ["Sportivo", "Dramma"] and rocky.genre == "Sportivo"
    assert cars.genres[:2] == ["Animazione", "Sportivo"]
    m = movie(tmp_path / "rocky.mkv", rocky)
    assert m.genres() == ["Sportivo", "Dramma"]
    m.manual_genre = "Dramma"
    assert m.genres() == ["Dramma", "Sportivo"]  # il genere a mano diventa il principale
