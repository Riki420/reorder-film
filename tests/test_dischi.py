"""Più dischi insieme (4.40): ritrovarli per impronta, elenco e «Analizza tutti»."""

import time

import pytest

QtWidgets = pytest.importorskip("PySide6.QtWidgets")

from conftest import make_files, match  # noqa: E402
from reorder_film import disks  # noqa: E402
from reorder_film.config import Settings  # noqa: E402
from reorder_film.library import Library  # noqa: E402
from reorder_film.organizer import scan_folder  # noqa: E402
from reorder_film.tmdb import TMDbClient  # noqa: E402


def make_disk(root, names):
    make_files(root / "Film", names)
    lib = Library(root)
    assert lib.open()
    cid = lib.collection_id
    lib.close()
    return cid


def wait(condition, seconds=20):
    end = time.monotonic() + seconds
    while time.monotonic() < end:
        QtWidgets.QApplication.processEvents()
        if condition():
            return
        time.sleep(0.01)
    raise AssertionError("tempo scaduto")


def test_disco_riconosciuto_dall_impronta(tmp_path, monkeypatch):
    a, b = tmp_path / "A", tmp_path / "B"
    cid_a, cid_b = make_disk(a, ["Matrix (1999).mkv"]), make_disk(b, ["Alien (1979).mkv"])
    assert disks.read_cid(a) == cid_a and disks.read_cid(tmp_path) is None
    known = [{"cid": cid_a, "label": "UNO", "root": str(a), "films": 1, "updated": 1.0},
             {"cid": cid_b, "label": "DUE", "root": str(b), "films": 1, "updated": 1.0}]
    first, second = disks.locate(known, drives=[])
    assert first.where == a and second.where == b and first.total > 0
    # le due «lettere» si scambiano: nessuno dei due viene preso per l'altro
    a.rename(tmp_path / "X"), b.rename(a), (tmp_path / "X").rename(b)
    first, second = disks.locate(known, drives=[])
    assert not first.online and not second.online
    # l'archivio c'è ma non si legge adesso: il disco al suo posto resta collegato
    monkeypatch.setattr(disks, "read_cid", lambda root: disks.UNREADABLE)
    assert disks.find(cid_a, a, []) == a


def test_disco_con_un_altra_lettera(monkeypatch):
    from pathlib import Path
    where = {Path("F:/"): "uno", Path("E:/"): "due", Path("G:/Video"): "tre"}
    monkeypatch.setattr(disks, "read_cid", lambda root: where.get(Path(root)))
    letters = [Path("C:/"), Path("E:/"), Path("F:/"), Path("G:/")]
    if not Path("E:/").drive:
        pytest.skip("solo Windows")
    assert disks.find("uno", Path("E:/"), letters) == Path("F:/")        # a E: c'è un altro disco
    assert disks.find("tre", Path("H:/Video"), letters) == Path("G:/Video")
    assert disks.find("quattro", Path("E:/"), letters) is None


@pytest.fixture
def window(monkeypatch, tmp_path):
    monkeypatch.setattr(Settings, "load", classmethod(lambda cls: cls(api_key="", last_folder="")))
    monkeypatch.setattr(Settings, "save", lambda self: None)
    monkeypatch.setattr(disks, "drive_roots", lambda: [])       # mai i dischi veri del PC
    from reorder_film.gui import main_window, workers
    monkeypatch.setattr(main_window.MainWindow, "open_welcome", lambda self: False)
    win = main_window.MainWindow()
    win._drive_timer.stop()
    yield win
    win._stop_queue()
    workers.wait_all_threads()
    if win._catalog_thread is not None:
        win._catalog_thread.join()
    win.catalog.close()
    if win.library is not None:
        win.library.close()
    win.model.set_movies([], win.root)
    win.deleteLater()
    QtWidgets.QApplication.processEvents()


def three_disks(tmp_path, window):
    films = {"UNO": ("Matrix (1999)", 603), "DUE": ("Alien (1979)", 348), "TRE": ("Heat (1995)", 949)}
    cids = {}
    for label, (name, tid) in films.items():
        root = tmp_path / label
        cids[label] = make_disk(root, [f"{name}.mkv"])
        movies = scan_folder(root)
        movies[0].match = match(tid, name.split(" (")[0], 1990, ["Azione"])
        movies[0].match.fetched = time.time()
        window.catalog.update_disk(cids[label], root, movies, label=label)
    return cids


def test_elenco_e_film_che_seguono_il_disco(window, tmp_path):
    cids = three_disks(tmp_path, window)
    window._refresh_disks()
    wait(lambda: len(window.disk_infos) == 3 and not window._disk_search)
    window._merge_catalog()
    window._set_mode("organize", save=False)
    assert not window.disks_box.isHidden() and window.disks_flow.flow.count() == 3
    window._set_mode("cinema", save=False)
    assert window.disks_box.isHidden()
    heat = next(m for m in window.model.movies if m.disk_cid == cids["TRE"])
    assert heat.disk_online
    wait(lambda: not window._disk_search)
    infos = window.disk_infos
    tre = next(d for d in infos if d.cid == cids["TRE"])
    tre.where = tmp_path / "NUOVA"                               # ricompare con un'altra lettera
    window._on_disks(infos)
    assert heat.path == tmp_path / "NUOVA" / "Film" / "Heat (1995).mkv"
    assert next(d for d in window.catalog.disks() if d["cid"] == cids["TRE"])["root"] == str(tmp_path / "NUOVA")
    tre.where = None                                             # scollegato
    window._on_disks(infos)
    assert not heat.disk_online
    window.open_disk(tre)                                        # avvisa, senza finestre né analisi
    assert not window.busy
    wait(lambda: not window._disk_search)


def test_analizza_tutti_uno_dopo_l_altro(window, tmp_path, monkeypatch):
    from reorder_film.gui import window_analysis
    cids = three_disks(tmp_path, window)
    visited = []

    class Worker(window_analysis.AnalyzeWorker):
        def run(self):                         # niente TMDb: archivio e file veri
            visited.append(self.root.name)
            self.library.open()
            self.write_blocked.emit("denied") if self.root.name == "DUE" else None
            self.scanned.emit(scan_folder(self.root))
            self.done.emit()
    monkeypatch.setattr(window_analysis, "AnalyzeWorker", Worker)
    window.client = TMDbClient("finta")
    window.path_edit.setText(str(tmp_path / "TRE"))
    window.analyze()
    wait(lambda: not window.busy and window._catalog_thread and not window._disk_search
         and window._current_disk() == cids["TRE"] and len(window.disk_infos) == 3)
    visited.clear()
    window.analyze_all()
    wait(lambda: not window._queue_running and not window.busy)
    assert sorted(visited[:2]) == ["DUE", "UNO"] and visited[2:] == ["TRE"]   # l'aperto per ultimo
    assert window.root == tmp_path / "TRE" and window._current_disk() == cids["TRE"]
    text = window.progress_label.text()
    assert "3 dischi aggiornati" in text and "non si possono modificare" in text
    assert {m.disk_cid for m in window.model.movies if m.elsewhere} == {cids["UNO"], cids["DUE"]}
    assert (tmp_path / "UNO/Film/Matrix (1999).mkv").exists()                 # nessun file spostato
    window._disk_queue, window._queue_running = list(window.disk_infos), True
    window._stop_queue()                                                       # «Interrompi»
    window._next_disk()
    assert not window.busy
    wait(lambda: not window._disk_search)


def test_all_avvio_si_riapre_il_disco_con_la_lettera_cambiata(window, tmp_path, monkeypatch):
    cids = three_disks(tmp_path, window)
    opened = []
    monkeypatch.setattr(window, "analyze", lambda: opened.append(window.path_edit.text()))
    window.settings.extra["ultimo_disco"] = cids["DUE"]
    window._refresh_disks(then=window._open_last_disk)
    wait(lambda: opened)
    assert opened == [str(tmp_path / "DUE")]
    window.settings.extra["ultimo_disco"] = "mai visto"           # scollegato: si apre il catalogo
    window._refresh_disks(then=window._open_last_disk)
    wait(lambda: window.model.movies)
    assert len(window.model.movies) == 3 and len(opened) == 1


def test_un_disco_vuoto_non_ferma_analizza_tutti(window, tmp_path):
    """La fine dell'analisi arriva una volta sola, anche senza film: se arrivasse due volte
    la coda salterebbe un disco."""
    from reorder_film.gui.workers import AnalyzeWorker
    empty = tmp_path / "VUOTO"
    empty.mkdir()
    ends = []
    worker = AnalyzeWorker(TMDbClient("finta"), empty, True)
    worker.done.connect(lambda: ends.append(1))
    worker.run()
    assert ends == [1]
    window.client = TMDbClient("finta")
    roots = [tmp_path / name for name in ("VUOTO", "VUOTO2", "VUOTO3")]
    for i, root in enumerate(roots):
        root.mkdir(exist_ok=True)
        window.disk_infos.append(disks.DiskInfo(str(i), root.name, root, root))
    window.analyze_all()
    wait(lambda: not window._queue_running and not window.busy)
    assert window._queue_done == ["VUOTO", "VUOTO2", "VUOTO3"] and window.root == roots[-1]
