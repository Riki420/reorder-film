"""Qualità/lingue dal file, cache nell'archivio, righe della Home, ordinamenti."""

import pytest
from conftest import make_files, match, movie

from reorder_film.gui.home import build_sections, saga_ids
from reorder_film.gui.model import SORTS
from reorder_film.library import Library
from reorder_film.organizer import scan_folder
from reorder_film.videoinfo import VideoInfo, media_key


@pytest.mark.parametrize("w, h, quality", [
    (3840, 1600, "4K"), (1920, 800, "1080p"), (1440, 1080, "1080p"),
    (1280, 720, "720p"), (720, 304, "SD"), (0, 0, None),
])
def test_qualita_dalla_risoluzione(w, h, quality):
    assert VideoInfo(width=w, height=h).quality == quality


@pytest.mark.parametrize("audio, expected", [
    (["ITA", "ENG"], True),
    (["ENG"], False),          # tutte le tracce dichiarate, nessuna italiana
    (["ENG", None], None),     # una traccia senza lingua: non si sa
    ([None, "ITA"], True),
    ([], None),
])
def test_audio_italiano(audio, expected):
    assert VideoInfo(width=1920, height=1080, audio=audio).italian_audio is expected


def test_durata_e_dati_salvati():
    v = VideoInfo(width=1920, height=1080, duration_ms=8_040_000, audio=["ITA"])
    assert v.duration_text == "2h 14m"
    assert VideoInfo(duration_ms=45 * 60000).duration_text == "45 min"
    assert VideoInfo.from_dict({**v.to_dict(), "campo_nuovo": 1}) == v


def test_qualita_resta_in_archivio_dopo_lo_spostamento(tmp_path):
    make_files(tmp_path, ["pulp.mkv"])
    [m] = scan_folder(tmp_path)
    lib = Library(tmp_path)
    lib.open()
    key = m.media_key
    lib.save_media({key: VideoInfo(width=3840, height=2160, hdr=True).to_dict()})
    new = tmp_path / "Thriller" / "Pulp Fiction (1994).mkv"
    new.parent.mkdir()
    m.path.rename(new)  # rinomina: dimensione e data di modifica non cambiano
    [again] = scan_folder(tmp_path)
    assert again.media_key == key
    data = lib.get_media([again.media_key])[again.media_key]
    assert VideoInfo.from_dict(data).quality == "4K"
    lib.close()


def test_chiave_media():
    assert media_key(1234, 1700000000.9) == "1234:1700000000"


# ----------------------------------------------------------------- Home
def _collection(tmp_path):
    lotr = (119, "Il Signore degli Anelli - Collezione")
    films = [
        ("pulp.mkv", match(680, "Pulp Fiction", 1994, ["Thriller", "Crime"], directors=["Quentin Tarantino"]), 30, "4K"),
        ("iene.mkv", match(500, "Le iene", 1992, ["Crime", "Thriller"], directors=["Quentin Tarantino"]), 10, "1080p"),
        ("kb.mkv", match(24, "Kill Bill - Volume 1", 2003, ["Azione"], directors=["Quentin Tarantino"]), 20, "720p"),
        ("lotr1.mkv", match(120, "La Compagnia dell'Anello", 2001, ["Avventura"], collection=lotr), 40, "1080p"),
        ("lotr2.mkv", match(121, "Le due torri", 2002, ["Avventura"], collection=lotr), 50, "1080p"),
        ("Avatar CD1.avi", match(19995, "Avatar", 2009, ["Fantascienza"]), 60, "SD"),
        ("Avatar CD2.avi", match(19995, "Avatar", 2009, ["Fantascienza"]), 61, "SD"),
        ("misterioso.mp4", None, 70, None),
    ]
    movies = []
    for name, m, added, quality in films:
        mf = movie(tmp_path / name, m)
        mf.added = added
        if quality:
            mf.video = VideoInfo(width={"4K": 3840, "1080p": 1920, "720p": 1280, "SD": 640}[quality],
                                 height=1, audio=["ENG"] if name == "kb.mkv" else ["ITA"])
        movies.append(mf)
    for mf in movies:
        if mf.match:
            mf.match.vote = 6.0
    movies[1].match.vote = movies[0].match.vote = 8.5
    return movies


def test_righe_della_home(tmp_path):
    movies = _collection(tmp_path)
    sections = {s.title: s for s in build_sections(movies)}
    names = lambda title: [movies[i].path.name for i in sections[title].rows]  # noqa: E731

    # una locandina per film: Avatar CD2 non compare
    assert names("Aggiunti di recente") == ["misterioso.mp4", "Avatar CD1.avi", "lotr2.mkv", "lotr1.mkv",
                                            "pulp.mkv", "kb.mkv", "iene.mkv"]
    assert sections["Aggiunti di recente"].see_all == {"sort": "added"}
    assert names("In 4K") == ["pulp.mkv"]
    assert names("Saghe e trilogie") == ["lotr1.mkv", "lotr2.mkv"]
    # i generi contano anche il secondario: Le iene è Crime ma anche Thriller
    assert set(names("Thriller")) == {"pulp.mkv", "iene.mkv"}
    assert sections["Thriller"].see_all == {"genre": "Thriller"}
    assert names("Film di Quentin Tarantino") == ["iene.mkv", "pulp.mkv", "kb.mkv"]
    assert names("Senza audio italiano") == ["kb.mkv"]
    assert names("Da verificare") == ["misterioso.mp4"]
    assert "I più votati" not in sections  # servono almeno 3 film con voto alto


def test_saghe_solo_con_due_film(tmp_path):
    movies = _collection(tmp_path)
    assert saga_ids(movies) == {119}


@pytest.mark.parametrize("mode, first", [
    ("added", "misterioso.mp4"), ("year_asc", "iene.mkv"), ("year_desc", "Avatar CD1.avi"),
    ("vote", "iene.mkv"), ("quality", "pulp.mkv"), ("title", "Avatar CD1.avi"),
])
def test_ordinamenti(tmp_path, mode, first):
    movies = _collection(tmp_path)
    ordered = sorted(movies, key=lambda m: (SORTS[mode](m), m.display_title().lower()))
    assert ordered[0].path.name == first
