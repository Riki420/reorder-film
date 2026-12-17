"""Pulizia dei nomi dei file: titolo, anno, parti, siti di streaming, lettere camuffate."""

import pytest

from reorder_film.parser import deleet_variants, parse_filename, safe_filename, title_has_part


@pytest.mark.parametrize("name, title, year", [
    # spazzatura tecnica
    ("Pulp Fiction [m1080p] (1994) [ID4289]", "Pulp Fiction", 1994),
    ("Io_Ballo_Da_Sola_1996_Dvdrip_X264_Ita_Eng_Sub_By_Ebleep", "Io Ballo Da Sola", 1996),
    ("Fly_Me_to_the_Moon_Le_due_facce_della_Luna_HD_2024_MD_WEBDL_1080p",
     "Fly Me to the Moon Le due facce della Luna", 2024),
    ("knock_2016hd_hd_-_altadefinizione01", "Knock", 2016),
    # siti di streaming, in qualunque posizione
    ("Mister Felicità [HD] Streaming IlGenioDelloStreaming-2", "Mister Felicità", None),
    ("The_Mask_Da_zero_a_mito_streaming_Italiano_In_Altadefinizione", "The Mask Da zero a mito", None),
    ("Zathura_Un'avventura_spaziale_streaming_2005_CB01_FILM_S", "Zathura Un'avventura spaziale", 2005),
    ("Altadefinizione - Inception (2010)", "Inception", 2010),
    ("CB01.Interstellar.2014.ITA", "Interstellar", 2014),
    ("CB01.Dune.2021", "Dune", 2021),
    ("Avengers Endgame Streaming ITA Altadefinizione01", "Avengers Endgame", None),
    ("Oppenheimer - FilmSenzaLimiti", "Oppenheimer", None),
    ("Dune.2021.StreamingCommunity.1080p", "Dune", 2021),
    ("Shrek 2001 altadefinizione.cloud", "Shrek", 2001),
    ("Coco [2017] www.cb01.uno", "Coco", 2017),
    # canali
    ("Il gladiatore @NetfluzFilm", "Il gladiatore", None),
    ("Spirit - Cavallo Selvaggio (2002) @CartoonAnimeITA", "Spirit - Cavallo Selvaggio", 2002),
    ("@CartoonAnimeITA_Looney,Looney,Looney", "Looney,Looney,Looney", None),
    # acronimi e parole di due lettere
    ("S.W.A.T. (2003)", "S.W.A.T", 2003),
    ("L.A. Confidential 1997", "L.A Confidential", 1997),
    ("Harry.Potter.e.i.Doni.della.Morte.Parte.2.2011.ITA", "Harry Potter e i Doni della Morte", 2011),
    # titoli che vanno lasciati in pace
    ("Il film della mia vita 2019", "Il film della mia vita", 2019),
    ("Streaming", "Streaming", None),
    ("Stream (2024)", "Stream", 2024),
    ("Se7en 1995", "Se7en", 1995),
    ("300 (2006)", "300", 2006),
])
def test_titolo_e_anno(name, title, year):
    parsed = parse_filename(name)
    assert parsed.title == title
    assert parsed.year == year


@pytest.mark.parametrize("name, title, part, with_part", [
    ("Avatar CD1", "Avatar", 1, None),            # CD: sempre un pezzo di file
    ("Avatar.CD2.ITA", "Avatar", 2, None),
    ("Titanic disc2", "Titanic", 2, None),
    ("Il Padrino pt1", "Il Padrino", 1, "Il Padrino Parte 1"),   # Parte: ambigua
    ("Kill Bill Part 1 (2003)", "Kill Bill", 1, "Kill Bill Parte 1"),
    ("Ritorno al futuro parte II", "Ritorno al futuro parte II", None, None),  # romano: è titolo
    ("Pulp Fiction (1994)", "Pulp Fiction", None, None),
])
def test_parti(name, title, part, with_part):
    parsed = parse_filename(name)
    assert (parsed.title, parsed.part, parsed.title_with_part) == (title, part, with_part)


def test_parte_ambigua_si_risolve_in_due_modi():
    parsed = parse_filename("Harry Potter e i doni della morte parte 1")
    assert parsed.ambiguous_part
    whole = parsed.as_whole_film()
    assert whole.title.endswith("Parte 1") and whole.part is None
    split = parsed.as_split_file()
    assert split.part == 1 and not split.ambiguous_part


@pytest.mark.parametrize("title, part, expected", [
    ("Harry Potter e i Doni della Morte - Parte 2", 2, True),
    ("Dune - Parte due", 2, True),
    ("Kill Bill: Volume 1", 1, True),
    ("Il Padrino - Parte II", 2, True),
    ("Il Padrino - Parte II", 1, False),
    ("Avatar", 1, False),
])
def test_titolo_con_parte(title, part, expected):
    assert title_has_part(title, part) is expected


@pytest.mark.parametrize("title, expected", [
    ("G4rf1eld", ["Garfield", "Garfleld"]),
    ("J@ck@ss", ["Jackass"]),
    ("Sp1d3r-M@n", ["Spider-Man", "Splder-Man"]),
    ("$hrek", ["Shrek"]),
    ("B@tm@n Begins", ["Batman Begins"]),
    ("W4ll-E", ["Wall-E"]),
    ("300", []),            # solo cifre: è un titolo vero
    ("Ocean's 11", []),
    ("Pulp Fiction", []),
])
def test_lettere_camuffate(title, expected):
    assert deleet_variants(title) == expected


@pytest.mark.parametrize("name, expected", [
    ("Film: il ritorno", "Film - il ritorno"),
    ('Cosa? "Sì"', "Cosa Sì"),
    ("CON", "_CON"),
    ("finisce con punto.", "finisce con punto"),
    ("", "Senza titolo"),
])
def test_nomi_validi_per_windows(name, expected):
    assert safe_filename(name) == expected
