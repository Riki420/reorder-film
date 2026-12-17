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


BB = match(1396, "Breaking Bad", 2008, ["Dramma", "Crime"])
BB.media = "tv"


def test_serie_riconosciute_vanno_in_serie_tv(tmp_path):
    make_files(tmp_path, ["Breaking.Bad.S01E01.720p.mkv", "Breaking.Bad.S01E01.720p.ITA.srt",
                          "Breaking.Bad.S01E02.mkv", "Serie Sconosciuta S01E01.mkv", "pulp.fiction.1994.mkv"])
    found: list[Path] = []
    movies = scan_folder(tmp_path, episodes=found)
    assert len(found) == 3
    by_name = {m.path.name: m for m in movies}
    for name in ("Breaking.Bad.S01E01.720p.mkv", "Breaking.Bad.S01E02.mkv"):
        assert by_name[name].kind == "episode"
        by_name[name].match = BB
    by_name["Breaking.Bad.S01E01.720p.mkv"].episode_title = "Questione di chimica"
    by_name["Breaking.Bad.S01E02.mkv"].episode_title = "Episodio 2"  # titolo generico: non si usa
    by_name["pulp.fiction.1994.mkv"].match = match(680, "Pulp Fiction", 1994, ["Thriller"])

    plan(movies, tmp_path, rename=True, organize=True, unmatched_folder=True)
    targets = {m.path.name: (str(m.target.relative_to(tmp_path)) if m.target else None) for m in movies}
    season = r"Serie TV\Dramma\Breaking Bad (2008)\Stagione 01"
    assert targets == {
        "Breaking.Bad.S01E01.720p.mkv": season + r"\Breaking Bad - S01E01 - Questione di chimica.mkv",
        "Breaking.Bad.S01E02.mkv": season + r"\Breaking Bad - S01E02.mkv",
        "Serie Sconosciuta S01E01.mkv": None,          # non riconosciuta: resta dov'è
        "pulp.fiction.1994.mkv": r"Film\Thriller\Pulp Fiction (1994).mkv",
    }
    apply(movies, tmp_path)
    assert (tmp_path / season / "Breaking Bad - S01E01 - Questione di chimica.ita.srt").exists()
    assert (tmp_path / "Serie Sconosciuta S01E01.mkv").exists()


def test_radice_della_collezione_solo_film_e_serie(tmp_path):
    """Su un disco intero si guardano solo «Film», «Serie TV» e i file sciolti."""
    make_files(tmp_path, ["Film/Azione/pulp.mkv", "Serie TV/Lost/Season 1/01.mkv", "nuovo.mkv",
                          "Giochi/tutorial.mp4", "PS4 Toolkit/video/intro.avi"])
    names = sorted(m.path.name for m in scan_folder(tmp_path))
    assert names == ["01.mkv", "nuovo.mkv", "pulp.mkv"]


def test_episodio_offline_mantiene_il_titolo_gia_nel_nome(tmp_path):
    from conftest import movie
    path = tmp_path / "Serie TV" / "Dramma" / "Breaking Bad (2008)" / "Stagione 01" / "Breaking Bad - S01E01 - Questione di chimica.mkv"
    make_files(tmp_path, [str(path.relative_to(tmp_path))])
    [ep] = scan_folder(tmp_path)
    ep.match = BB  # titolo dell'episodio non noto (episode_title = None)
    plan([ep], tmp_path, True, True, True)
    assert ep.target == ep.path


def test_doppi_episodi(tmp_path):
    make_files(tmp_path, ["Friends.S05E14E15.avi"])
    [ep] = scan_folder(tmp_path)
    ep.match = match(1668, "Friends", 1994, ["Commedia"])
    ep.match.media = "tv"
    plan([ep], tmp_path, True, True, True)
    assert ep.target.name == "Friends - S05E14-E15.avi"


# ------------------------------------------------------------ app e ricerca
from conftest import FakeTMDb  # noqa: E402

from reorder_film.gui.workers import AnalyzeWorker, lookup_movie  # noqa: E402
from reorder_film.organizer import mark_series, season_summary  # noqa: E402
from reorder_film.parser import parse_episode  # noqa: E402


class FakeTV(FakeTMDb):
    """Risponde solo alle ricerche di serie."""

    def best_match(self, title, year, media="movie"):
        self.queries.append((title, year, media))
        return super().best_match(title, year) if media == "tv" else None

    def cached_match(self, title, year, media="movie"):
        return super().cached_match(title, year) if media == "tv" else (False, None)


def test_episodio_cercato_come_serie(tmp_path):
    make_files(tmp_path, ["Doctor.Who.2005.S01E01.mkv", "G4m3 0f Thr0n3s S01E01.mkv"])
    got = FakeTV({"Doctor Who": BB, "Game of Thrones": BB})
    for m in scan_folder(tmp_path):
        assert lookup_movie(got, m) is BB
    assert got.queries[0] == ("Doctor Who", 2005, "tv")  # cercata come serie, con l'anno del nome
    assert ("Game of Thrones", None, "tv") in got.queries  # lettere camuffate


def test_serie_raggruppate_e_episodi_mancanti(tmp_path):
    make_files(tmp_path, ["Breaking.Bad.S01E02.mkv", "Breaking.Bad.S01E01.mkv", "Breaking.Bad.S02E05.mkv",
                          "pulp.mkv"])
    movies = scan_folder(tmp_path)
    show = match(1396, "Breaking Bad", 2008, ["Dramma"])
    show.media = "tv"
    show.season_counts = {"0": 9, "1": 7, "2": 13, "3": 13}
    show.seasons = {"1": [[n, f"Ep {n}", "2008-01-01"] for n in range(1, 8)]}
    for m in movies:
        if m.kind == "episode":
            m.match = show
    groups = mark_series(movies)
    [group] = groups.values()
    assert [m.path.name for m in group] == ["Breaking.Bad.S01E01.mkv", "Breaking.Bad.S01E02.mkv",
                                            "Breaking.Bad.S02E05.mkv"]
    assert group[0].series_rep and not group[1].series_rep
    summary = {row["season"]: row for row in season_summary(group, today="2026-12-17")}
    assert summary[1]["present"] == [1, 2] and summary[1]["missing"] == [3, 4, 5, 6, 7]
    assert summary[2]["total"] == 13 and summary[2]["missing"] == [1, 2, 3, 4, 6, 7, 8, 9, 10, 11, 12, 13]
    assert summary[3]["present"] == [] and 0 not in summary  # gli speciali solo se presenti


def test_episodi_non_ancora_usciti_non_mancano(tmp_path):
    make_files(tmp_path, ["Serie.S01E01.mkv"])
    [ep] = scan_folder(tmp_path)
    ep.match = match(1, "Serie", 2026, ["Dramma"])
    ep.match.media = "tv"
    ep.match.seasons = {"1": [[1, "a", "2026-01-01"], [2, "b", "2027-03-01"], [3, "c", ""]]}
    mark_series([ep])
    assert season_summary([ep], today="2026-12-17")[0]["missing"] == []


def test_una_chiamata_per_serie_non_per_episodio(tmp_path):
    make_files(tmp_path, ["Breaking.Bad.S01E01.mkv", "Breaking.Bad.S01E02.mkv"])
    movies = scan_folder(tmp_path)
    for m in movies:  # come arrivano dalla cache: oggetti diversi per ogni episodio
        m.match = match(1396, "Breaking Bad", 2008, ["Dramma"])
        m.match.media = "tv"
    AnalyzeWorker._unify_series(movies)
    assert movies[0].match is movies[1].match


def test_parse_episode_nomi_vari(tmp_path):
    root = tmp_path
    cases = {
        r"Film\Breaking.Bad.S01E02.720p.ITA.mkv": ("Breaking Bad", None, 1, [2]),
        r"Film\Friends S05E14E15 ITA.avi": ("Friends", None, 5, [14, 15]),
        r"Serie TV\Lost (2004)\Stagione 02\Lost - S02E05 - Titolo.mkv": ("Lost", 2004, 2, [5]),
        r"Serie TV\Animazione\Pokemon\Stagione 1\03.mkv": ("Pokemon", None, 1, [3]),
        r"Film\[CB01] Dragon Ball Z 1x05 ITA.mkv": ("Dragon Ball Z", None, 1, [5]),
        # codice all'inizio, come i file reali di @CartoonAnimeITA
        r"Film\4x01.Mucca.E.Pollo.@CartoonAnimeITA.mkv": ("Mucca E Pollo", None, 4, [1]),
        r"Film\S01E01 - Lost - Pilota.mkv": ("Lost", None, 1, [1]),
    }
    for rel, (series, year, season, eps) in cases.items():
        info = parse_episode(root / rel, root)
        assert (info.series, info.year, info.season, info.episodes) == (series, year, season, eps), rel


# --------------------------------------------------------- scheda della serie
from reorder_film.gui.series_dialog import episode_rows, seasons_of  # noqa: E402


def test_righe_della_scheda_serie(tmp_path):
    make_files(tmp_path, ["Breaking.Bad.S01E01.mkv", "Breaking.Bad.S01E03.mkv", "Breaking.Bad.S01E09.mkv",
                          "Breaking.Bad.S02E01.mkv"])
    movies = scan_folder(tmp_path)
    show = match(1396, "Breaking Bad", 2008, ["Dramma"])
    show.media = "tv"
    show.season_counts = {"0": 2, "1": 3, "2": 13, "3": 13}
    show.seasons = {"1": [[1, "Questione di chimica", "2008-01-20"], [2, "Senza ritorno", "2008-01-27"],
                          [3, "Conseguenze radicali", "2008-02-10"], [4, "Futuro", "2099-01-01"]]}
    for m in movies:
        m.match = show
    mark_series(movies)
    group = movies[0].series_group
    assert seasons_of(group) == [1, 2, 3]  # gli speciali solo se ce n'è qualcuno sul disco
    rows = episode_rows(group, 1, today="2026-12-17")
    assert [(r["number"], r["title"], r["file"] is not None, r["aired"]) for r in rows] == [
        (1, "Questione di chimica", True, True),
        (2, "Senza ritorno", False, True),      # manca: si vede in grigio
        (3, "Conseguenze radicali", True, True),
        (4, "Futuro", False, False),            # non ancora uscito
        (9, "", True, True),                    # sul disco anche se TMDb non lo elenca
    ]
    # stagione senza titoli scaricati: solo i file presenti
    assert [r["number"] for r in episode_rows(group, 2)] == [1]


# ------------------------------------------------- numerazione italiana
from reorder_film.organizer import (  # noqa: E402
    assign_episode_titles, italian_order_suggested, season_listing,
)

# Mucca e Pollo, stagione 4 su TMDb: ogni terzo episodio è un segmento di «Io sono Donnola»
MUCCA_S4 = [[1, "Una foca di chewing gum", "1999-04-26"], [2, "La pecora nera di famiglia", "1999-04-26"],
            [3, "Episodio 3", "1999-04-26"], [4, "I presunti intrusi", "1999-05-04"],
            [5, "Ai grandi magazzini", "1999-05-04"], [6, "Episodio 6", "1999-05-04"],
            [7, "I giocattoli di Mucca", "1999-04-28"], [8, "Il gelataio impazzito", "1999-04-28"],
            [9, "Episodio 9", "1999-04-28"]]


def _mucca(tmp_path):
    make_files(tmp_path, [f"Serie TV/Animazione/Mucca e Pollo (1997)/Stagione 04/Mucca e Pollo - S04E0{n}"
                          + (" - I presunti intrusi" if n == 4 else "") + ".mkv" for n in range(1, 6)])
    movies = scan_folder(tmp_path)
    show = match(7038, "Mucca e Pollo", 1997, ["Animazione"])
    show.media = "tv"
    show.seasons = {"4": MUCCA_S4}
    for m in movies:
        m.match = show
    mark_series(movies)
    return movies, show


def test_numerazione_italiana(tmp_path):
    movies, show = _mucca(tmp_path)
    assert italian_order_suggested(show)
    assert [e[1] for e in season_listing(show, 4)][:4] == [
        "Una foca di chewing gum", "La pecora nera di famiglia", "Episodio 3", "I presunti intrusi"]
    show.episode_order = "ita"
    listing = season_listing(show, 4)
    assert [(n, t) for n, t, _ in listing][:4] == [
        (1, "Una foca di chewing gum"), (2, "La pecora nera di famiglia"),
        (3, "I presunti intrusi"), (4, "Ai grandi magazzini")]
    assert len(listing) == 6  # i 3 episodi di Donnola non ci sono


def test_numerazione_italiana_corregge_i_nomi(tmp_path):
    """I file già rinominati con la numerazione TMDb vengono corretti."""
    movies, show = _mucca(tmp_path)
    show.episode_order = "ita"
    assign_episode_titles(movies[0].series_group)
    plan(movies, tmp_path, True, True, True)
    names = {m.episode.episodes[0]: m.target.name for m in movies}
    assert names[3] == "Mucca e Pollo - S04E03 - I presunti intrusi.mkv"
    assert names[4] == "Mucca e Pollo - S04E04 - Ai grandi magazzini.mkv"
    assert names[5] == "Mucca e Pollo - S04E05 - I giocattoli di Mucca.mkv"


def test_nessun_suggerimento_se_i_titoli_ci_sono_tutti():
    show = match(1396, "Breaking Bad", 2008, ["Dramma"])
    show.media = "tv"
    show.seasons = {"1": [[1, "Questione di chimica", ""], [2, "Senza ritorno", ""], [3, "Episodio 3", ""]]}
    assert not italian_order_suggested(show)  # un solo titolo mancante: traduzione incompleta, non altra serie
    show.seasons = {"1": [[n, f"Episodio {n}", ""] for n in range(1, 8)]}
    assert not italian_order_suggested(show)  # nessun titolo italiano: niente da dedurre


def test_preferenza_salvata_nell_archivio(tmp_path):
    from reorder_film.library import Library
    lib = Library(tmp_path)
    lib.open()
    lib.set_series_pref(7038, "ita")
    lib.close()
    lib = Library(tmp_path)
    lib.open()
    assert lib.series_prefs() == {7038: "ita"}
    lib.close()
