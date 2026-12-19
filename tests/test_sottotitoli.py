"""Sottotitoli .srt separati: trovarli, capirne la lingua, leggerli, mostrarli in sincrono."""

from pathlib import Path

from reorder_film.subtitles import find_subtitles, parse_srt, read_srt

SRT = """1
00:00:01,000 --> 00:00:03,500
<i>Ciao, Johnny!</i>

2
00:00:04,000 --> 00:00:06,000
Così si fa.
Seconda riga

3
00:00:05,500 --> 00:00:07,000
{\\an8}In alto
"""


def test_trova_i_srt_accanto_al_film(tmp_path):
    film = tmp_path / "Film (2000).mkv"
    film.write_bytes(b"x")
    for name in ("Film (2000).eng.srt", "Film (2000).ita.srt", "Film (2000).ita.forced.srt",
                 "Film (2000).srt", "Altro film.srt", "Film (2000).txt"):
        (tmp_path / name).write_text(SRT, encoding="utf-8")
    (tmp_path / "Subs").mkdir()
    (tmp_path / "Subs" / "Italian.srt").write_text(SRT, encoding="utf-8")
    found = find_subtitles(film)
    names = [f.path.name for f in found]
    assert "Altro film.srt" not in names and "Film (2000).txt" not in names
    assert names[0] in ("Film (2000).ita.srt", "Italian.srt") and found[0].lang == "it"
    assert [f.lang for f in found].count("it") == 3
    forced = next(f for f in found if f.forced)
    assert forced.lang == "it" and "lingua straniera" in forced.label
    assert next(f for f in found if f.path.name == "Film (2000).eng.srt").label.startswith("Inglese")


def test_legge_e_sincronizza(tmp_path):
    track = parse_srt(SRT)
    assert len(track) == 3
    assert track.text_at(500) == ""
    assert track.text_at(1000) == "Ciao, Johnny!"           # niente <i>
    assert track.text_at(3600) == ""                         # fra una battuta e l'altra
    assert track.text_at(5800) == "Così si fa.\nSeconda riga\nIn alto"   # sovrapposte: insieme
    # file con la codifica vecchia di Windows (accenti)
    path = tmp_path / "vecchio.srt"
    path.write_bytes(SRT.replace("Così", "Perché").encode("cp1252"))
    assert read_srt(path).text_at(4500).startswith("Perché")
    assert len(read_srt(Path(tmp_path / "manca.srt"))) == 0
