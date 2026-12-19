"""Sottotitoli scaricati a parte (nome del download, senza il loro video accanto):
abbinati al film giusto, spostati da «Ciak, si gira!» e rimessi a posto da «Annulla»."""

from conftest import make_files, match

from reorder_film import organizer
from reorder_film.organizer import adopt_orphan_subtitles, pending_subtitles, scan_folder, subtitle_suffix


def test_lingua_dal_nome_del_download(tmp_path):
    p = tmp_path
    assert subtitle_suffix(p / "Shrek.2001.1080p.BluRay.x264.YIFY-it.srt") == ".ita.srt"
    assert subtitle_suffix(p / "The.Greatest.Showman.2017.720p.[YTS.MX]-English-it.srt") == ".ita.srt"
    assert subtitle_suffix(p / "Film - Sottotitoli Eng.ssa") == ".eng.ssa"
    assert subtitle_suffix(p / "Film.ITA.Forced.srt") == ".ita.forced.srt"
    assert subtitle_suffix(p / "Jackass 2.5.srt") == ".srt"


def _collection(root):
    make_files(root, [
        "Animazione/Shrek/Shrek (2001).mp4", "Animazione/Shrek/Shrek 2 (2004).mp4",
        "Dramma/The Greatest Showman (2017).mp4",
        "Fantascienza/Star Wars/Star Wars - Episodio II - L'attacco dei cloni (2002).avi",
        "Shrek.2001.1080p.BluRay.x264.YIFY-it.srt",
        "The.Greatest.Showman.2017.720p.BluRay.x264.[YTS.MX]-English-it.srt",
        "Star Wars II - L'Attacco dei Cloni/Star Wars II - L'Attacco dei Cloni - Sottotitoli Ita.srt",
        "Vecchia cartella/Ita.srt",                    # nome generico, cartella sconosciuta: resta
        "Dramma/The Greatest Showman (2017).ita.srt",   # già al suo posto: non è un orfano
    ])
    orphans = []
    movies = scan_folder(root, orphans=orphans)
    ids = {"Shrek (2001)": (808, "Shrek", 2001), "Shrek 2 (2004)": (809, "Shrek 2", 2004),
           "The Greatest Showman (2017)": (316029, "The Greatest Showman", 2017),
           "Star Wars - Episodio II - L'attacco dei cloni (2002)":
               (1894, "Star Wars: Episodio II - L'attacco dei cloni", 2002)}
    for m in movies:
        tmdb_id, title, year = ids[m.path.stem]
        m.match = match(tmdb_id, title, year, ["Animazione"])
    return movies, orphans


def test_abbina_e_sposta_e_annulla(tmp_path, monkeypatch):
    movies, orphans = _collection(tmp_path)
    assert len(orphans) == 4
    showman = next(m for m in movies if "Showman" in m.path.name)
    assert len(showman.sidecars) == 1                         # quello con lo stesso nome segue già il film
    assert adopt_orphan_subtitles(movies, orphans) == 3        # «Ita.srt» nel dubbio resta dov'è
    plan = {src.name: dst for _m, src, dst in pending_subtitles(movies)}
    assert plan["Shrek.2001.1080p.BluRay.x264.YIFY-it.srt"] == tmp_path / "Animazione/Shrek/Shrek (2001).ita.srt"
    assert plan["Star Wars II - L'Attacco dei Cloni - Sottotitoli Ita.srt"].name == \
        "Star Wars - Episodio II - L'attacco dei cloni (2002).ita.srt"
    # c'è già «The Greatest Showman (2017).ita.srt»: quello scaricato non lo sovrascrive
    organizer.plan(movies, tmp_path, rename=False, organize=False, unmatched_folder=False)
    log = organizer.apply(movies, tmp_path)
    assert (tmp_path / "Animazione/Shrek/Shrek (2001).ita.srt").exists()
    assert not (tmp_path / "Shrek.2001.1080p.BluRay.x264.YIFY-it.srt").exists()
    assert (tmp_path / "The.Greatest.Showman.2017.720p.BluRay.x264.[YTS.MX]-English-it.srt").exists()
    assert (tmp_path / "Vecchia cartella/Ita.srt").exists()
    assert log is not None
    organizer.undo(log)                                        # «Annulla» rimette tutto com'era
    assert (tmp_path / "Shrek.2001.1080p.BluRay.x264.YIFY-it.srt").exists()
    assert not (tmp_path / "Animazione/Shrek/Shrek (2001).ita.srt").exists()


def test_nel_dubbio_non_abbina(tmp_path):
    make_files(tmp_path, ["Jackass 3 (2010).avi", "Jackass 3.5 Il film uncut (2011).avi",
                          "Jackass 3.5 sub ita/jks3.5.srt"])
    orphans = []
    movies = scan_folder(tmp_path, orphans=orphans)
    assert adopt_orphan_subtitles(movies, orphans) == 0        # due «Jackass 3»: non si indovina
