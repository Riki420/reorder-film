"""Novità della 3.5: spazio sul disco, «Cosa guardo stasera?», Preferiti e liste,
sfondi di scena e modalità TV."""

import os
import random
from collections import namedtuple

import pytest
from conftest import make_files, match

from reorder_film.library import Library
from reorder_film.organizer import mark_series, scan_folder
from reorder_film.tmdb import MovieMatch, TMDbClient


# ------------------------------------------------------------ spazio disco
Usage = namedtuple("Usage", "total used free")
GB = 1024 ** 3


@pytest.mark.parametrize("free, total, level", [
    (900 * GB, 2000 * GB, "ok"),
    (40 * GB, 1000 * GB, "low"),       # meno di 50 GB (ma più del 3%)
    (150 * GB, 2000 * GB, "low"),      # meno del 10%
    (5 * GB, 2000 * GB, "full"),
])
def test_spazio_sul_disco(monkeypatch, tmp_path, free, total, level):
    from reorder_film.gui import helpers
    monkeypatch.setattr(helpers.shutil, "disk_usage", lambda _p: Usage(total, total - free, free))
    text, got, _tip = helpers.disk_space(tmp_path)
    assert got == level
    assert "liberi" in text and "TB" in text


def test_dimensioni_dei_dischi():
    from reorder_film.gui.helpers import big_size
    assert big_size(1.8 * 1024 * GB) == "1,8 TB"
    assert big_size(850 * GB) == "850 GB"
    assert big_size(3.5 * GB) == "3,5 GB"


# -------------------------------------------------- «Cosa guardo stasera?»
def _collection(tmp_path):
    make_files(tmp_path, [
        "Inception (2010).mkv", "Avatar CD1.avi", "Avatar CD2.avi", "Pulp Fiction (1994).mkv",
        "Film ignoto.mkv",
        "Serie TV/Dramma/Breaking Bad (2008)/Stagione 01/Breaking Bad - S01E01.mkv",
        "Serie TV/Dramma/Breaking Bad (2008)/Stagione 01/Breaking Bad - S01E02.mkv",
    ])
    movies = scan_folder(tmp_path)
    ids = {"Inception": 27205, "Avatar": 19995, "Pulp Fiction": 680}
    for m in movies:
        for title, tmdb_id in ids.items():
            if m.path.name.startswith(title):
                m.match = match(tmdb_id, title, 2000, ["Azione"])
        if m.kind == "episode":
            m.match = match(1396, "Breaking Bad", 2008, ["Dramma"])
            m.match.media = "tv"
    mark_series(movies)
    return movies


def test_candidati_una_scheda_per_titolo(tmp_path):
    from reorder_film.gui.tonight import candidates
    movies = _collection(tmp_path)
    pool = candidates(movies, lambda _row: True)
    titles = sorted(m.display_title() for m in pool)
    # niente CD2, una sola scheda per la serie, e il film ignoto solo se mancano i riconosciuti
    assert titles == ["Avatar", "Breaking Bad", "Inception", "Pulp Fiction"]
    only_unknown = candidates(movies, lambda row: movies[row].match is None)
    assert [m.path.name for m in only_unknown] == ["Film ignoto.mkv"]


def test_tre_proposte_senza_ripetere(tmp_path):
    from reorder_film.gui.tonight import pick
    from reorder_film.gui.helpers import film_key
    movies = _collection(tmp_path)
    pool = [m for m in movies if m.match and (m.kind == "film" or m.series_rep) and "CD2" not in m.path.name]
    shown: set = set()
    rng = random.Random(1)
    first = pick(pool, shown, 3, rng)
    assert len(first) == 3 and len({film_key(m) for m in first}) == 3
    second = pick(pool, shown, 3, rng, last=first)  # ne resta uno nuovo: si ricomincia
    assert len(second) == 3
    assert pick(pool[:2], set(), 3, rng)  # meno di tre titoli: si propongono quelli


# ----------------------------------------------------------- liste
def test_liste_nell_archivio_e_nelle_copie(tmp_path):
    movies = _collection(tmp_path)
    lib = Library(tmp_path)
    assert lib.open()
    lib.save(movies)
    inception = next(m for m in movies if m.display_title() == "Inception")
    bb = next(m for m in movies if m.series_rep)
    ignoto = next(m for m in movies if not m.match)
    assert lib.list_key(inception) == "tmdb:27205"
    assert lib.list_key(bb) == "tmdb:-1396"          # le serie hanno l'ID negativo
    assert lib.list_key(ignoto) == "file:film ignoto.mkv"
    lib.set_in_list("Preferiti", [lib.list_key(inception)], True)
    lib.set_in_list("Natale", [lib.list_key(bb), lib.list_key(ignoto)], True)
    lib.create_list("Vuota")
    lists = lib.lists()
    assert lists["Preferiti"] == ["tmdb:27205"]
    assert set(lists["Natale"]) == {"tmdb:-1396", "file:film ignoto.mkv"}
    assert lists["Vuota"] == []
    lib.rename_list("Natale", "Feste")
    assert "Natale" not in lib.lists() and len(lib.lists()["Feste"]) == 2

    # la copia di sicurezza porta anche le liste
    assert lib.backup() is not None
    lib.delete_list("Feste")
    lib.set_in_list("Preferiti", ["tmdb:27205"], False)
    assert lib.lists()["Preferiti"] == []
    lib.restore(lib.backups()[0])
    assert lib.lists()["Preferiti"] == ["tmdb:27205"] and len(lib.lists()["Feste"]) == 2
    lib.close()


def test_righe_della_home_per_le_liste(tmp_path):
    from reorder_film.gui.home import build_sections
    movies = _collection(tmp_path)
    lib = Library(tmp_path)
    lib.open()
    lists = {"Preferiti": ["tmdb:-1396", "tmdb:27205"], "Vuota": [], "Natale": ["tmdb:680"]}
    sections = build_sections(movies, "", lists, lib.list_key)
    titles = [s.title for s in sections]
    assert titles[:3] == ["Aggiunti di recente", "♥ Preferiti", "Natale"]  # le liste vuote non compaiono
    fav = sections[1]
    assert [movies[i].display_title() for i in fav.rows] == ["Breaking Bad", "Inception"]
    assert fav.see_all == {"status": "list:Preferiti"}
    only_films = build_sections(movies, "film", lists, lib.list_key)
    assert [movies[i].display_title() for i in only_films[1].rows] == ["Inception"]
    lib.close()


# ------------------------------------------------------- sfondi di scena
def test_sfondo_scaricato_con_i_dettagli(monkeypatch):
    c = TMDbClient("chiave-finta")
    calls = []

    def fake_get(path, _attempts=5, **params):
        calls.append(path)
        return {"backdrop_path": "/scena.jpg", "videos": {"results": []}}

    monkeypatch.setattr(c, "_get", fake_get)
    m = MovieMatch(27205, "Inception", "Inception", 2010, "Azione", ["Azione"], None, "", 8.4)
    assert c.fill_collection(m)
    assert m.backdrop_path == "/scena.jpg"
    # i dati salvati prima della 3.5 non hanno lo sfondo: online si riscaricano una volta
    old = MovieMatch(1, "Vecchio", "Vecchio", 1990, None, [], None, "", 6.0)
    c._collections["1"] = {"t": 0, "id": None, "name": None, "dirs": ["Tizio"], "sport": False, "sim": [],
                           "trl": "", "trl_lang": None}
    assert c.fill_collection(old, offline=True)        # offline: tutto tranne lo sfondo
    assert old.directors == ["Tizio"] and old.backdrop_path is None
    assert c.fill_collection(old)                      # online: si completa
    assert old.backdrop_path == "/scena.jpg" and calls == ["/movie/27205", "/movie/1"]


# ------------------------------------------------------------- finestra
QtWidgets = pytest.importorskip("PySide6.QtWidgets")
QtCore = pytest.importorskip("PySide6.QtCore")


@pytest.fixture
def window(monkeypatch, tmp_path):
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    from reorder_film.config import Settings
    monkeypatch.setattr(Settings, "load", classmethod(lambda cls: cls(api_key="", last_folder="")))
    monkeypatch.setattr(Settings, "save", lambda self: None)
    from reorder_film.gui.main_window import MainWindow as _MW  # noqa: N814
    monkeypatch.setattr(_MW, "open_welcome", lambda self: False)  # niente finestra guidata
    app = QtWidgets.QApplication.instance() or QtWidgets.QApplication([])
    from reorder_film.gui.main_window import MainWindow
    win = MainWindow()
    movies = _collection(tmp_path)
    win.root = tmp_path
    win.library = Library(tmp_path)
    win.library.open()
    win._on_scanned(movies)
    win._load_lists()
    yield win
    if win.tv_view is not None:
        win.exit_tv()
    win.library.close()
    win.model.set_movies([], win.root)
    win.deleteLater()
    app.processEvents()


def test_preferiti_dalla_finestra(window):
    inception = next(m for m in window.model.movies if m.display_title() == "Inception")
    window.toggle_favorite([inception])
    assert window.in_list("Preferiti", inception)
    assert window.status_combo.findData("list:Preferiti") >= 0
    window.status_combo.setCurrentIndex(window.status_combo.findData("list:Preferiti"))
    assert window.proxy.rowCount() == 1
    window.toggle_favorite([inception])
    assert not window.in_list("Preferiti", inception)
    assert window.proxy.rowCount() == 0
    window._show_detail(inception)
    assert "Aggiungi" in window.d_fav.toolTip()


def test_modalita_tv_con_le_frecce(window):
    from PySide6.QtCore import Qt
    from PySide6.QtGui import QKeyEvent
    from PySide6.QtCore import QEvent
    window.enter_tv()
    tv = window.tv_view
    assert tv is not None and tv.rows[0].title == "Aggiunti di recente"
    first = tv.current

    def key(k):
        tv.keyPressEvent(QKeyEvent(QEvent.Type.KeyPress, k, Qt.KeyboardModifier.NoModifier))

    key(Qt.Key.Key_Right)
    assert tv.current is not first
    key(Qt.Key.Key_Down)
    assert tv.row == 1
    tv.resize(1920, 1080)
    tv.grab()  # il disegno non va in errore
    key(Qt.Key.Key_Escape)
    assert window.tv_view is None


def test_cosa_guardo_stasera_finestra(window, monkeypatch):
    from reorder_film.gui import tonight
    opened = []
    monkeypatch.setattr(tonight.TonightDialog, "exec", lambda self: opened.append(
        [c.movie.display_title() for c in self.cards]))
    window.tonight()
    assert len(opened) == 1 and len(opened[0]) == 3
    window.content_btns["tv"].click()
    window.tonight()
    assert opened[1] == ["Breaking Bad"]


# ------------------------------------------------------------ «Le mie liste»
def test_schede_delle_liste(tmp_path):
    from reorder_film.gui.my_lists import list_entries
    movies = _collection(tmp_path)
    lib = Library(tmp_path)
    lib.open()
    try:
        avatar = next(m for m in movies if m.path.name == "Avatar CD2.avi")
        bb = next(m for m in movies if m.kind == "episode" and not m.series_rep)
        lists = {"Preferiti": [lib.list_key(avatar), lib.list_key(bb), "tmdb:999"], "Vuota": []}
        fav, empty = list_entries(movies, lists, lib.list_key)
        # una scheda per titolo: Avatar una volta (CD1), la serie col suo rappresentante
        assert [m.display_title() for m in fav.movies] == ["Avatar", "Breaking Bad"]
        assert fav.movies[0].path.name == "Avatar CD1.avi" and fav.movies[1].series_rep
        assert fav.missing == 1 and fav.count_text() == "2 titoli  ·  1 film, 1 serie"
        assert empty.movies == [] and empty.count_text() == "Vuota"
    finally:
        lib.close()


def test_le_mie_liste_dalla_finestra(window, monkeypatch):
    from reorder_film.gui import my_lists
    inception = next(m for m in window.model.movies if m.display_title() == "Inception")
    window.toggle_favorite([inception])
    window.library.create_list("Natale")
    window._load_lists(rebuild=True)
    shown = []

    def fake_exec(self):
        shown.append([(c.entry.name, len(c.entry.movies), c.rename_btn.isVisibleTo(c)) for c in self.cards])
        self.grab()  # il ventaglio di locandine si disegna
        self.cards[0].open_btn.click()   # apre i Preferiti
    monkeypatch.setattr(my_lists.MyListsDialog, "exec", fake_exec)
    window.content_btns["tv"].click()    # anche da «Serie TV» la lista si vede tutta
    window.show_my_lists()
    assert shown == [[("Preferiti", 1, False), ("Natale", 0, True)]]
    assert window.status_combo.currentData() == "list:Preferiti"
    assert window.proxy.rowCount() == 1 and window._view_mode() == "grid"
    # una lista vuota non si apre: lo dice
    infos = []
    monkeypatch.setattr(QtWidgets.QMessageBox, "information", lambda *a: infos.append(a[2]))
    window.open_list("Natale")
    assert "vuota" in infos[0] and window.status_combo.currentData() == "list:Preferiti"
    # rinomina ed elimina senza scegliere dal menu
    monkeypatch.setattr(QtWidgets.QInputDialog, "getText", lambda *a: ("Feste", True))
    window.rename_list("Natale")
    assert list(window.lists) == ["Preferiti", "Feste"]
    monkeypatch.setattr(QtWidgets.QMessageBox, "question", lambda *a: QtWidgets.QMessageBox.StandardButton.Yes)
    window.delete_list("Feste")
    assert list(window.lists) == ["Preferiti"]
    window.delete_list("Preferiti")      # i Preferiti non si eliminano
    assert list(window.lists) == ["Preferiti"]


# --------------------------------------------- modalità TV: ricerca e filtri
def test_modalita_tv_ricerca_e_filtri(window):
    from PySide6.QtCore import QEvent, Qt
    from PySide6.QtGui import QKeyEvent
    window.enter_tv()
    tv = window.tv_view
    tv.resize(1920, 1080)

    def key(k, text=""):
        tv.keyPressEvent(QKeyEvent(QEvent.Type.KeyPress, k, Qt.KeyboardModifier.NoModifier, text))

    def titles(r=0):
        return [m.display_title() for m in tv.rows[r].movies]

    # basta scrivere per cercare
    for ch in "pulp":
        key(Qt.Key.Key_A, ch)
    assert tv.filters.text == "pulp" and titles() == ["Pulp Fiction"]
    assert "«pulp»" in tv.rows[0].title
    key(Qt.Key.Key_Space, " ")           # nella ricerca lo spazio si scrive
    assert tv.filters.text == "pulp "
    key(Qt.Key.Key_Backspace)
    key(Qt.Key.Key_Escape)               # Esc prima cancella la ricerca…
    assert tv.filters.text == "" and window.tv_view is tv
    assert tv.rows[0].title == "Aggiunti di recente"

    # ↑ dalla prima riga porta alla barra; → fino a «Serie TV»
    key(Qt.Key.Key_Down)
    key(Qt.Key.Key_Up)
    assert tv.in_bar
    key(Qt.Key.Key_Right, "")
    key(Qt.Key.Key_Right, "")
    key(Qt.Key.Key_Right, "")
    key(Qt.Key.Key_Return)
    assert tv.filters.content == "tv" and titles() == ["Breaking Bad"]

    # menu a tendina del genere: Dramma c'è (la serie), si sceglie con le frecce
    tv.set_filter(content="")
    tv.bar_col = [k for k, _l, _a in tv.bar_items()].index("genre")
    key(Qt.Key.Key_Return)
    assert tv.picker == "genre"
    labels = [lb for lb, _v in tv.choices.genre]
    assert labels[0] == "Tutti i generi" and "Azione  (3)" in labels
    tv.grab()                            # il menu si disegna
    while tv.choices.genre[tv.picker_idx][1] != "Azione":
        key(Qt.Key.Key_Down)
    key(Qt.Key.Key_Return)
    assert tv.picker is None and not tv.in_bar
    assert sorted(titles()) == ["Avatar", "Inception", "Pulp Fiction"]
    assert any(label.startswith("Azione") for _k, label, active in tv.bar_items() if active)

    # una lista vuota di risultati lascia la barra per cambiare filtro
    tv.set_filter(text="zzz")
    assert tv.rows == [] and tv.in_bar and tv.current is None
    tv.grab()
    tv.bar_col = len(tv.bar_items()) - 1   # ✕ Azzera
    key(Qt.Key.Key_Return)
    assert tv.filters.genre == "" and tv.filters.text == "" and tv.rows[0].title == "Aggiunti di recente"
    key(Qt.Key.Key_Escape)
    assert window.tv_view is None
    # i filtri della finestra non sono cambiati
    assert window.proxy.genre == "" and window.proxy.content == ""


def test_modalita_tv_parte_dai_filtri_della_finestra(window):
    window.content_btns["film"].click()
    window.enter_tv()
    assert window.tv_view.filters.content == "film"
    assert all(m.kind == "film" for r in window.tv_view.rows for m in r.movies)


# ------------------------------------------------------- scheda laterale
def test_scheda_laterale(window):
    movies = window.model.movies
    inception = next(m for m in movies if m.display_title() == "Inception")
    avatar = next(m for m in movies if m.path.name == "Avatar CD1.avi")
    pulp = next(m for m in movies if m.display_title() == "Pulp Fiction")
    for m in (inception, avatar):
        m.match.collection, m.match.collection_id = "Saga di prova - Collezione", 77
    inception.match.directors = ["Christopher Nolan"]
    inception.match.similar = [{"id": 680, "title": "Pulp Fiction"}, {"id": 1, "title": "Altro", "year": 2001}]
    window._refresh_genres()
    window._show_detail(inception)
    # i generi ci sono anche senza saga (prima sparivano) e sono cliccabili
    window._show_detail(pulp)
    assert [b.text() for b in window.d_facts.findChildren(QtWidgets.QPushButton)] == ["Azione"]
    window._show_detail(inception)
    tags = {b.text(): b for b in window.d_facts.findChildren(QtWidgets.QPushButton)}
    assert set(tags) == {"Azione", "Christopher Nolan"}
    assert window.d_kicker.text() == "FILM  ·  SAGA"
    # la saga: Avatar e Inception, in ordine di uscita, una volta sola (niente CD2)
    assert not window.d_saga.isHidden()
    saga = [b.toolTip() for b in window.d_saga.findChildren(QtWidgets.QToolButton)]
    assert len(saga) == 2 and sum("è questo" in t for t in saga) == 1
    # simili: quello che hai come locandina, l'altro come link a TMDb
    assert len(window.d_similar.findChildren(QtWidgets.QToolButton)) == 1
    assert window.d_similar_more.isHidden()                      # niente «Da scoprire su TMDb»
    # un clic sul regista filtra la collezione
    tags["Christopher Nolan"].click()
    assert window.director_combo.currentData() == "Christopher Nolan"
    assert window.proxy.rowCount() == 1
    # una serie: gli episodi nella scheda, il pulsante guarda quello scelto; niente saga
    bb = next(m for m in movies if m.series_rep)
    window._show_detail(bb)
    assert window.d_play.text().strip() == "Guarda S01E01" and window.d_saga.isHidden()
    assert not window.d_episodes.isHidden() and window.d_kicker.text() == "SERIE TV"
    window._show_detail(None)
    assert window.d_play.isHidden() and window.d_title.text() == "Nessun titolo selezionato"


def test_scheda_a_popup(window, monkeypatch):
    from PySide6.QtCore import QEvent, QPointF, Qt
    from PySide6.QtGui import QKeyEvent, QMouseEvent
    window.resize(1400, 900)
    window.show()
    window._set_view("grid")
    played = []
    monkeypatch.setattr(type(window), "_activate", lambda self, m: played.append(m.display_title()))
    popup = window.detail_popup
    # clic semplice su una locandina: si apre la scheda di quel titolo
    index = window.proxy.index(0, 0)
    window.grid.setCurrentIndex(index)
    rect = window.grid.visualRect(index)
    delegate = window.grid.itemDelegate()
    assert not hasattr(delegate, "play_requested")  # dalla locandina il film non parte più
    opt = QtWidgets.QStyleOptionViewItem()
    opt.rect = rect
    center = QPointF(rect.center().x(), rect.bottom() - 20)   # sul titolo, non su ▶ né sulla spunta
    release = QMouseEvent(QEvent.Type.MouseButtonRelease, center, center, Qt.MouseButton.LeftButton,
                          Qt.MouseButton.NoButton, Qt.KeyboardModifier.NoModifier)
    delegate.editorEvent(release, window.proxy, opt, index)
    assert popup.isVisible() and window._detail_movie is window._movie_at(index)
    first = window._detail_movie
    assert window.d_title.text() == first.display_title()
    # con Ctrl il clic seleziona soltanto
    popup.hide()
    ctrl = QMouseEvent(QEvent.Type.MouseButtonRelease, center, center, Qt.MouseButton.LeftButton,
                       Qt.MouseButton.NoButton, Qt.KeyboardModifier.ControlModifier)
    delegate.editorEvent(ctrl, window.proxy, opt, index)
    assert not popup.isVisible()

    def key(k):
        popup.keyPressEvent(QKeyEvent(QEvent.Type.KeyPress, k, Qt.KeyboardModifier.NoModifier))

    window.open_detail(first)
    assert popup.isVisible() and not popup.prev_btn.isVisible() and popup.next_btn.isVisible()
    key(Qt.Key.Key_Right)                       # → il titolo dopo
    assert window._detail_movie is not first
    assert window._detail_movie is window._movie_at(window.grid.currentIndex())
    key(Qt.Key.Key_Left)
    assert window._detail_movie is first
    key(Qt.Key.Key_Return)                      # Invio: guarda
    assert played == [first.display_title()]
    # le azioni della scheda valgono per il titolo mostrato, anche se ne sono selezionati altri
    window.grid.selectAll()
    window.d_fav.click()
    assert window.in_list("Preferiti", first)
    assert {m.display_title() for m in window.model.movies if window.in_list("Preferiti", m)} == {first.display_title()}
    # un clic fuori o Esc chiude
    outside = QPointF(5, 5)
    popup.mousePressEvent(QMouseEvent(QEvent.Type.MouseButtonPress, outside, outside, Qt.MouseButton.LeftButton,
                                      Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier))
    assert not popup.isVisible()
    window.open_detail(first)
    key(Qt.Key.Key_Escape)
    assert not popup.isVisible()
    # entrando in modalità TV la scheda si chiude
    window.open_detail(first)
    window.enter_tv()
    assert not popup.isVisible()


# ------------------------------------------- 4.2: locandine, vetrina, TV
def test_locandine_pulite_nel_cineportale(window):
    from PySide6.QtCore import QEvent, QPointF, Qt
    from PySide6.QtGui import QMouseEvent
    from reorder_film.gui.widgets import PosterDelegate
    window._set_mode("cinema", save=False)
    assert PosterDelegate.organize is False
    window._set_view("grid")
    index = window.proxy.index(0, 0)
    movie = window._movie_at(index)
    rect = window.grid.visualRect(index)
    opt = QtWidgets.QStyleOptionViewItem()
    opt.rect = rect
    spot = PosterDelegate.check_rect(rect).center()
    click = QMouseEvent(QEvent.Type.MouseButtonRelease, QPointF(spot), QPointF(spot), Qt.MouseButton.LeftButton,
                        Qt.MouseButton.NoButton, Qt.KeyboardModifier.NoModifier)
    window.grid.itemDelegate().editorEvent(click, window.proxy, opt, index)
    assert movie.selected  # nel Cineportale la spunta non c'è: il clic apre la scheda
    window.grid.grab()
    window._set_mode("organize", save=False)
    assert PosterDelegate.organize is True
    window._set_view("grid")
    index = window.proxy.index(0, 0)
    rect = window.grid.visualRect(index)
    opt.rect = rect
    spot = PosterDelegate.check_rect(rect).center()
    click = QMouseEvent(QEvent.Type.MouseButtonRelease, QPointF(spot), QPointF(spot), Qt.MouseButton.LeftButton,
                        Qt.MouseButton.NoButton, Qt.KeyboardModifier.NoModifier)
    window.grid.itemDelegate().editorEvent(click, window.proxy, opt, index)
    assert not window._movie_at(index).selected  # in Riorganizza la spunta funziona
    window.grid.grab()
    window._set_mode("cinema", save=False)


def test_titoli_della_vetrina(tmp_path):
    from reorder_film.gui.hero import hero_picks
    movies = _collection(tmp_path)
    for i, m in enumerate(movies):
        if m.match:
            m.match.backdrop_path = f"/bd{i}.jpg"
            m.match.overview = "Trama."
            m.match.vote = 7.0
        m.added = i
    picks = hero_picks(movies, rng=random.Random(1))
    titles = [m.display_title() for m in picks]
    # una volta per titolo (niente CD2 né episodi ripetuti), i non riconosciuti esclusi
    assert sorted(titles) == ["Avatar", "Breaking Bad", "Inception", "Pulp Fiction"]
    from reorder_film.gui.hero import _added
    assert _added(picks[0]) == max(_added(m) for m in picks)   # l'ultimo arrivato per primo
    assert [m.display_title() for m in hero_picks(movies, "film", rng=random.Random(1))].count("Breaking Bad") == 0
    for m in movies:
        if m.match:
            m.match.backdrop_path = ""
    assert hero_picks(movies) == []  # senza immagini di scena niente vetrina


def test_vetrina_nella_home(window, monkeypatch):
    from PySide6.QtGui import QPixmap
    for i, m in enumerate(window.model.movies):
        if m.match:
            m.match.backdrop_path = f"/bd{i}.jpg"
            m.match.overview = "Una trama."
    asked = []
    monkeypatch.setattr(window.loader, "request", lambda path, size: asked.append((path, size)))
    window._set_view("home")
    window._home_dirty = True
    window._refresh_home()
    hero = window.home.hero
    assert hero.movies and not hero.isHidden()
    assert asked and asked[0][1] == "w780"     # le immagini di scena vengono chieste
    window._on_image_loaded(f"w780{hero.current.match.backdrop_path}", QPixmap(780, 439).toImage())
    hero.resize(1200, 340)
    hero.grab()
    first = hero.current
    hero.show_slide(1)
    assert hero.current is not first
    opened = []
    monkeypatch.setattr(type(window), "open_detail", lambda self, m: opened.append(m))
    hero.open_btn.click()
    assert opened == [hero.current]


def test_scheda_che_compare_in_dissolvenza(window):
    window.resize(1400, 900)
    window.show()
    movie = window.model.movies[0]
    window.open_detail(movie)
    popup = window.detail_popup
    assert popup.graphicsEffect() is not None      # sta comparendo
    # niente attese vere (la finestra di prova aprirebbe le Impostazioni): l'animazione va alla fine
    popup._anim.setCurrentTime(popup._anim.duration())
    assert popup.graphicsEffect() is None          # finita: niente effetti che rallentano
    assert popup.isVisible()
    window.open_detail(window.model.movies[1])     # già aperta: si aggiorna senza ripartire
    assert popup.graphicsEffect() is None


def test_modalita_tv_scheda_prima_di_guarda(window):
    from PySide6.QtCore import QEvent, Qt
    from PySide6.QtGui import QKeyEvent
    window.enter_tv()
    tv = window.tv_view
    tv.resize(1920, 1080)
    played, trailers = [], []
    tv.activated.disconnect()
    tv.activated.connect(played.append)
    tv.trailer.disconnect()
    tv.trailer.connect(trailers.append)

    def key(k, times=1):
        for _ in range(times):
            tv.keyPressEvent(QKeyEvent(QEvent.Type.KeyPress, k, Qt.KeyboardModifier.NoModifier))

    movie = tv.current
    key(Qt.Key.Key_Return)                       # Invio: la scheda, non il film
    assert tv.detail is movie and played == []
    tv.grab()
    labels = [k for k, _l in tv.detail_buttons()]
    assert labels[0] == "play" and labels[-2:] == ["trailer", "back"] and "fav" in labels and "seen" in labels
    key(Qt.Key.Key_Right, labels.index("trailer"))
    key(Qt.Key.Key_Return)                       # Trailer
    assert trailers == [movie]
    key(Qt.Key.Key_Left, labels.index("trailer"))
    key(Qt.Key.Key_Return)                       # Guarda
    assert played == [movie]
    key(Qt.Key.Key_Escape)                       # Esc: torna alla collezione, non esce
    assert tv.detail is None and window.tv_view is tv
    key(Qt.Key.Key_Escape)
    assert window.tv_view is None


# ------------------------------------------------ 4.3: schede e barra compatta
def test_schede_home_film_serie(window):
    window._set_mode("cinema", save=False)
    nav = window.nav_btns
    nav["film"].click()
    assert window._view_mode() == "grid" and window.proxy.content == "film" and nav["film"].isChecked()
    assert all(window._movie_at(window.proxy.index(r, 0)).kind == "film" for r in range(window.proxy.rowCount()))
    titles = [window._movie_at(window.proxy.index(r, 0)).display_title() for r in range(window.proxy.rowCount())]
    assert titles == sorted(titles, key=str.lower)        # tutti i film dalla A alla Z, senza anni
    nav["tv"].click()
    assert window.proxy.content == "tv" and window.proxy.rowCount() == 1 and nav["tv"].isChecked()
    nav["home"].click()
    assert window._view_mode() == "home" and window.proxy.content == "" and nav["home"].isChecked()
    # «Vedi tutti» della Home: la griglia di tutto, nessuna scheda accesa
    window._see_all({"sort": "added"})
    assert window._view_mode() == "grid" and not any(b.isChecked() for b in nav.values())
    nav["film"].click()
    assert window.sort_combo.currentData() == "title"
    # Riorganizza: le stesse schede mostrano l'Elenco; la prima si chiama «Tutti»
    window._set_mode("organize", save=False)
    assert window._view_mode() == "list" and nav["home"].text().strip() == "Tutti"
    nav["tv"].click()
    assert window._view_mode() == "list" and window.proxy.content == "tv"
    window._set_mode("cinema", save=False)
    assert window._view_mode() != "list" and nav["home"].text().strip() == "Home"


def test_barra_compatta_senza_ordina_e_info(window):
    # menu Ordina, Locandine/Elenco e Tutti/Film/Serie della riga filtri non sono più nella finestra
    for w in (window.sort_combo, window.grid_btn, window.list_btn, window.content_btns["tv"]):
        assert not w.isVisibleTo(window)
    headers = [b.toolTip() for b in window.findChildren(QtWidgets.QPushButton, "headerIcon")]
    assert headers == ["Copia film e serie su una chiavetta, un altro disco o una cartella",
                       "Il telefono come telecomando (codice QR)", "Impostazioni e informazioni"]
    assert window.path_edit.maximumWidth() <= 320


def test_informazioni_nelle_impostazioni(monkeypatch):
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    app = QtWidgets.QApplication.instance() or QtWidgets.QApplication([])
    from reorder_film.config import Settings
    from reorder_film.gui.settings_dialog import SettingsDialog
    opened = []
    dlg = SettingsDialog(Settings(api_key="x"), on_about=lambda: opened.append(1))
    about = next(b for b in dlg.findChildren(QtWidgets.QPushButton) if "Informazioni" in b.text())
    about.click()
    app.processEvents()
    assert opened == [1]


# ------------------------------------------------- 4.4: anni, vetrina, cartella
def test_cartella_solo_in_riorganizza(window):
    window._set_mode("cinema", save=False)
    assert not window.source_box.isVisibleTo(window)       # c'è una collezione: nel Cineportale non serve
    window._set_mode("organize", save=False)
    assert window.source_box.isVisibleTo(window)
    window._set_mode("cinema", save=False)
    window._on_scanned([])                                 # nessuna collezione: serve per sceglierla
    assert window.source_box.isVisibleTo(window)


def test_filtro_anni_solo_decenni(window):
    data = [window.period_combo.itemData(i) for i in range(window.period_combo.count())]
    assert data[0] == "" and all(d.startswith("d") or d == "none" for d in data[1:])
    assert len(data) <= 6


def test_vetrina_cambia_piu_spesso():
    from reorder_film.gui import hero
    assert hero.INTERVAL_MS <= 6000


# -------------------------------------- 4.5: filtri, messaggi, Home, benvenuto
def test_pannello_dei_filtri(window):
    window._refresh_genres()                            # come a fine analisi
    window._set_collection_enabled(True)
    window.resize(1400, 900)
    window.filters_btn.click()
    assert window.filters_panel.isVisibleTo(window)
    window.genre_combo.setCurrentIndex(window.genre_combo.findData("Azione"))
    chips = window.filter_chips.findChildren(QtWidgets.QPushButton, "filterChip")
    assert [c.text() for c in chips] == ["Azione  ✕"] and window.filters_btn.text().strip() == "Filtri · 1"
    chips[0].click()                                    # la ✕ toglie il filtro
    assert window.genre_combo.currentIndex() == 0
    assert window.filters_btn.text().strip() == "Filtri"
    assert not window.filter_chips.findChildren(QtWidgets.QPushButton, "filterChip")
    window._close_filters_panel()
    assert not window.filters_panel.isVisibleTo(window) and not window.filters_btn.isChecked()


def test_messaggi_a_comparsa(window):
    window.resize(1400, 900)
    window.show()
    window._set_mode("cinema", save=False)
    assert not window.status_row.isVisibleTo(window)    # nel Cineportale la riga di stato non c'è
    window.progress_label.setText("Inception: aggiunto a «Preferiti»")
    assert window.toast.isVisible() and "Preferiti" in window.toast.text()
    window._set_mode("organize", save=False)
    assert window.status_row.isVisibleTo(window)
    window._set_mode("cinema", save=False)


def test_riga_i_piu_votati(tmp_path):
    from reorder_film.gui.home import build_sections
    make_files(tmp_path, [f"Film {i} ({2000 + i}).mkv" for i in range(12)])
    movies = scan_folder(tmp_path)
    for i, m in enumerate(movies):
        m.match = match(100 + i, f"Film {i}", 2000 + i, ["Dramma"])
        m.match.vote = 5.0 + i * 0.3
    sections = build_sections(movies)
    top = next(s for s in sections if s.title == "I più votati")
    assert top.ranked and len(top.rows) == 10 and top.see_all == {"sort": "vote"}
    votes = [movies[i].match.vote for i in top.rows]
    assert votes == sorted(votes, reverse=True)
    assert [s.title for s in sections][:2] == ["Aggiunti di recente", "I più votati"]
    # pochi titoli con il voto: niente classifica
    assert all(s.title != "I più votati" for s in build_sections(movies[:6]))


def test_frecce_ai_bordi_e_classifica(window):
    from reorder_film.gui.widgets import PosterDelegate, RankDelegate
    window._set_view("home")
    window._home_dirty = True
    window._refresh_home()
    view = window.home._carousels[0]
    view.horizontalScrollBar().setRange(0, 500)
    assert view.left_btn.isHidden() and view.right_btn.isHidden()   # solo passando sopra
    view._hovered = True
    view._update_arrows()
    assert not view.right_btn.isHidden() and view.left_btn.isHidden()
    view.right_btn.click()
    assert view.horizontalScrollBar().value() > 0 and not view.left_btn.isHidden()
    opt = QtWidgets.QStyleOptionViewItem()
    assert RankDelegate().sizeHint(opt, None).width() == PosterDelegate().sizeHint(opt, None).width() + 70


def test_luccichio_e_tinta():
    from PySide6.QtGui import QColor, QPixmap
    from reorder_film.gui.widgets import PosterDelegate
    from reorder_film.gui.window_detail import poster_tint
    movie = type("M", (), {"match": match(5, "X", 2000, [])})()
    PosterDelegate.pending = {"w342/p5.jpg"}
    assert PosterDelegate.is_loading(movie)
    PosterDelegate.pending = set()
    assert not PosterDelegate.is_loading(movie)
    red = QPixmap(10, 15)
    red.fill(QColor(200, 30, 30))
    tint = poster_tint(red)
    assert tint is not None and tint.red() > tint.green() and tint.red() > tint.blue()
    assert poster_tint(None) is None


def test_configurazione_guidata(tmp_path, monkeypatch):
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    QtWidgets.QApplication.instance() or QtWidgets.QApplication([])
    from reorder_film.config import Settings
    from reorder_film.gui.welcome import WelcomeWizard
    monkeypatch.setattr(Settings, "save", lambda self: None)
    from reorder_film.gui.main_window import MainWindow as _MW  # noqa: N814
    monkeypatch.setattr(_MW, "open_welcome", lambda self: False)  # niente finestra guidata
    settings = Settings(api_key="", last_folder="")
    dlg = WelcomeWizard(settings)
    assert dlg.pages.currentIndex() == 0
    dlg.next_btn.click()
    assert dlg.pages.currentIndex() == 1
    dlg.next_btn.click()                                  # senza chiave non si va avanti
    assert dlg.pages.currentIndex() == 1 and "chiave" in dlg.key_status.text()
    dlg._pending_key = "chiave-di-prova"
    dlg._key_ok()                                         # (la verifica vera va su TMDb)
    assert settings.api_key == "chiave-di-prova" and dlg.pages.currentIndex() == 2
    dlg.folder_edit.setText(str(tmp_path / "non-esiste"))
    assert not dlg.next_btn.isEnabled()
    dlg.folder_edit.setText(str(tmp_path))
    assert dlg.next_btn.isEnabled()
    dlg.next_btn.click()
    assert dlg.pages.currentIndex() == 3 and str(tmp_path) in dlg.ready_label.text()
    dlg.next_btn.click()
    assert dlg.result() == QtWidgets.QDialog.DialogCode.Accepted
    assert dlg.folder == tmp_path and settings.last_folder == str(tmp_path)


def test_intestazione_piatta():
    from reorder_film.gui.widgets import FilmStripHeader
    assert FilmStripHeader.HEIGHT <= 64


# ------------------------------------------------------ 4.6: lettore integrato
def test_punto_da_cui_riprendere():
    from reorder_film.gui.player import fmt_time, resume_point
    assert resume_point(None) == 0
    assert resume_point((30_000, 6_000_000, 0, False)) == 0          # appena iniziato
    assert resume_point((3_000_000, 6_000_000, 0, False)) == 3_000_000
    assert resume_point((5_900_000, 6_000_000, 0, False)) == 0       # quasi finito
    assert resume_point((3_000_000, 6_000_000, 0, True)) == 0        # già visto
    assert fmt_time(3_725_000) == "1:02:05" and fmt_time(65_000) == "1:05"


def test_episodi_in_ordine(tmp_path):
    from reorder_film.gui.player import episode_playlist
    make_files(tmp_path, ["Serie TV/Lost/Stagione 02/Lost - S02E01.mkv", "Serie TV/Lost/Stagione 01/Lost - S01E02.mkv",
                          "Serie TV/Lost/Stagione 01/Lost - S01E01.mkv", "Film (2000).mkv"])
    movies = scan_folder(tmp_path)
    for m in movies:
        if m.kind == "episode":
            m.match = match(4607, "Lost", 2004, ["Dramma"])
    mark_series(movies)
    ep = next(m for m in movies if m.kind == "episode")
    assert [m.episode.code for m in episode_playlist(ep)] == ["S01E01", "S01E02", "S02E01"]
    film = next(m for m in movies if m.kind == "film")
    assert episode_playlist(film) == [film]


def test_punto_raggiunto_nell_archivio(window):
    inception = next(m for m in window.model.movies if m.display_title() == "Inception")
    key = window._progress_key(inception)
    assert key == "tmdb:27205"                                   # resta uguale se il file si sposta
    window._save_progress(inception, 3_000_000, 8_880_000, False)
    window._load_progress()                                      # riletto dall'archivio sull'hard disk
    assert window._resume_for(inception) == 3_000_000
    assert 0.3 < window.progress_fraction(inception) < 0.4
    assert window.continue_rows() == [window.model.movies.index(inception)]
    from reorder_film.gui.home import build_sections
    sections = build_sections(window.model.movies, "", None, None, continue_rows=window.continue_rows())
    assert sections[0].title == "Continua a guardare" and sections[0].see_all == {}
    window._show_detail(inception)
    assert window.d_play.text().strip() == "Riprendi da 50:00"
    window._save_progress(inception, 8_800_000, 8_880_000, True)    # visto fino in fondo
    assert window._resume_for(inception) == 0 and window.progress_fraction(inception) == 1.0
    assert window.continue_rows() == []
    ep = next(m for m in window.model.movies if m.kind == "episode")
    assert window._progress_key(ep).endswith(":S01E01")


def test_finestra_del_lettore(window, tmp_path, monkeypatch):
    from PySide6.QtCore import QEvent, Qt
    from PySide6.QtGui import QKeyEvent
    from reorder_film.gui.player import PlayerWindow
    eps = [m for m in window.model.movies if m.kind == "episode"]
    saved, external = [], []
    player = PlayerWindow(eps[0], 0, eps)
    player.progress_changed.connect(lambda m, p, d, w: saved.append((m, p, d, w)))
    player.external_requested.connect(external.append)
    assert player.next_movie() is eps[1] and not player.next_btn.isHidden()
    monkeypatch.setattr(player.player, "duration", lambda: 1_000_000)
    monkeypatch.setattr(player.player, "position", lambda: 950_000)
    player._save()
    assert saved[-1][1:] == (950_000, 1_000_000, True)            # oltre il 93%: visto
    player.play_next()
    assert player.movie is eps[1] and player.next_movie() is None and player.next_btn.isHidden()
    player.keyPressEvent(QKeyEvent(QEvent.Type.KeyPress, Qt.Key.Key_Space, Qt.KeyboardModifier.NoModifier))
    player._on_error(None, "formato non supportato")
    assert not player.banner.isHidden() and "lettore esterno" in player.banner_a.text()
    player.banner_a.click()                                       # → lettore esterno, il lettore si chiude
    assert external == [eps[1]]


def test_guarda_usa_il_lettore_scelto(window, monkeypatch):
    film = next(m for m in window.model.movies if m.display_title() == "Inception")
    calls = []
    monkeypatch.setattr(type(window), "_play_internal", lambda self, m: calls.append(("int", m)))
    monkeypatch.setattr(type(window), "_play_external", lambda self, m: calls.append(("ext", m)))
    window.play(film)
    window.settings.extra["lettore_esterno"] = True
    window._last_play = ()
    window.play(film)
    assert calls == [("int", film), ("ext", film)]


# -------------------------------------- 4.7: schermo acceso, CD, visti, telecomando
def test_schermo_acceso_durante_il_film(monkeypatch):
    from reorder_film.gui import power
    calls = []
    import ctypes
    if hasattr(ctypes, "windll"):
        monkeypatch.setattr(ctypes.windll.kernel32, "SetThreadExecutionState", lambda f: calls.append(f) or 1,
                            raising=False)
    power._awake = False
    assert power.keep_awake(True) and power.is_awake()
    assert not power.keep_awake(False)
    if hasattr(ctypes, "windll"):
        assert calls == [power.ES_CONTINUOUS | power.ES_SYSTEM_REQUIRED | power.ES_DISPLAY_REQUIRED,
                         power.ES_CONTINUOUS]


def test_parti_del_film_in_fila(window):
    from reorder_film.gui.player import episode_playlist
    cd1 = next(m for m in window.model.movies if m.path.name == "Avatar CD1.avi")
    parts = episode_playlist(cd1, window.model.movies)
    assert [m.path.name for m in parts] == ["Avatar CD1.avi", "Avatar CD2.avi"]
    assert window._progress_key(cd1).endswith(":cd1")


def test_gia_visti(window):
    from reorder_film.gui.home import build_sections
    inception = next(m for m in window.model.movies if m.display_title() == "Inception")
    cd1 = next(m for m in window.model.movies if m.path.name == "Avatar CD1.avi")
    cd2 = next(m for m in window.model.movies if m.path.name == "Avatar CD2.avi")
    window.set_watched([inception], True)
    window._save_progress(cd2, 3_000_000, 3_100_000, True)      # finito il CD2: Avatar è visto
    assert window.is_watched(inception) and window.is_watched(cd1)
    rows = build_sections(window.model.movies, watched_when=window.watched_when)
    seen = next(s for s in rows if s.title == "Già visti")
    assert {window.model.movies[i].display_title() for i in seen.rows} == {"Inception", "Avatar"}
    assert seen.see_all == {"status": "watched"}
    window.status_combo.setCurrentIndex(window.status_combo.findData("watched"))
    shown = {window._movie_at(window.proxy.index(r, 0)).display_title() for r in range(window.proxy.rowCount())}
    assert shown == {"Inception", "Avatar"}
    window.set_watched([inception], False)                    # «Segna come da vedere»
    assert not window.is_watched(inception)
    window._load_progress()                                    # dall'archivio sull'hard disk
    assert not window.is_watched(inception) and window.is_watched(cd1)
    # una serie è vista quando lo sono tutti i suoi episodi
    rep = next(m for m in window.model.movies if m.series_rep)
    window.set_watched([rep], True)
    assert window.is_watched(rep) and all(window.is_watched(e) for e in rep.series_group)


def test_lettore_con_le_frecce(window):
    from PySide6.QtCore import QEvent, Qt
    from PySide6.QtGui import QKeyEvent
    from reorder_film.gui.player import PlayerWindow
    eps = [m for m in window.model.movies if m.kind == "episode"]
    player = PlayerWindow(eps[0], 0, eps)

    def key(k):
        player.keyPressEvent(QKeyEvent(QEvent.Type.KeyPress, k, Qt.KeyboardModifier.NoModifier))

    key(Qt.Key.Key_Up)                                        # ai pulsanti, da «pausa»
    assert player._nav == 1 and player.nav_buttons()[1] is player.play_btn
    assert player.play_btn.property("navFocus") is True
    key(Qt.Key.Key_Right)
    key(Qt.Key.Key_Right)
    assert player.nav_buttons()[player._nav] is player.fwd10
    moved = []
    player.player.positionChanged.connect(moved.append)
    key(Qt.Key.Key_Down)                                      # di nuovo il video
    assert player._nav is None and not player.play_btn.property("navFocus")
    target = next(i for i, b in enumerate(player.nav_buttons()) if b is player.next_btn)
    player._set_nav(target)
    key(Qt.Key.Key_Return)                                    # «Prossimo episodio»
    assert player.movie is eps[1]
    player.close()


def test_telecomando_dal_telefono(window):
    import urllib.request
    import urllib.error
    from PySide6.QtTest import QTest
    from reorder_film.gui.remote import RemoteServer, qr_pixmap
    server = RemoteServer("segreto123")
    got = []
    server.command.connect(got.append)
    port = server.start(port=0, host="127.0.0.1")
    try:
        base = f"http://127.0.0.1:{port}/r/segreto123"
        page = urllib.request.urlopen(base, timeout=5).read().decode("utf-8")
        assert "Telecomando" in page and 'data-k="ok"' in page
        req = urllib.request.Request(base + "/k/right", method="POST")
        assert urllib.request.urlopen(req, timeout=5).status == 204
        for _ in range(50):
            if got:
                break
            QTest.qWait(20)
        assert got == ["right"]
        for bad in (f"http://127.0.0.1:{port}/r/sbagliato", f"http://127.0.0.1:{port}/"):
            try:
                urllib.request.urlopen(bad, timeout=5)
                raise AssertionError("senza il codice giusto non si entra")
            except urllib.error.HTTPError as exc:
                assert exc.code == 404
        req = urllib.request.Request(base + "/k/rm-rf", method="POST")
        try:
            urllib.request.urlopen(req, timeout=5)
            raise AssertionError("comando sconosciuto")
        except urllib.error.HTTPError as exc:
            assert exc.code == 404
    finally:
        server.stop()
    assert not qr_pixmap("http://192.168.1.20:8765/r/abc").isNull()
    # i comandi arrivano alla modalità TV come i tasti veri
    window.enter_tv()
    tv = window.tv_view
    first = tv.current
    window._remote_command("right")
    assert tv.current is not first
    window._remote_command("ok")
    assert tv.detail is not None
    window._remote_command("back")
    assert tv.detail is None
    window._remote_command("tv")                              # esce dalla modalità TV
    assert window.tv_view is None


# --------------------------------------------- 4.8: episodi nella scheda della serie
def test_episodi_nella_scheda(window, monkeypatch):
    from PySide6.QtCore import QEvent, Qt
    from PySide6.QtGui import QKeyEvent
    played = []
    window.resize(1400, 900)
    window.show()
    monkeypatch.setattr(type(window), "play", lambda self, m: played.append(m.episode.code))
    rep = next(m for m in window.model.movies if m.series_rep)
    e2 = next(m for m in rep.series_group if m.episode.code == "S01E02")
    window._save_progress(e2, 600_000, 2_800_000, False)       # S01E02 iniziato: la scheda riparte da lì
    window.open_series(rep)                                    # nel Cineportale: la scheda, non una finestra
    assert window.detail_open() and window._detail_movie is rep
    panel = window.d_episodes
    assert panel.current_file() is e2
    assert window.d_play.text().strip() == "Riprendi S01E02 da 10:00"
    popup = window.detail_popup

    def key(k):
        popup.keyPressEvent(QKeyEvent(QEvent.Type.KeyPress, k, Qt.KeyboardModifier.NoModifier))

    key(Qt.Key.Key_Up)                                        # ↑ episodio prima
    assert panel.current_file().episode.code == "S01E01"
    assert window.d_play.text().strip() == "Guarda S01E01"
    key(Qt.Key.Key_Return)                                    # Invio: guarda l'episodio scelto
    assert played == ["S01E01"]
    key(Qt.Key.Key_Right)                                     # → stagione dopo (qui c'è solo la 1)
    assert panel.season_index == 0
    # il telecomando arriva allo stesso modo
    window._remote_command("down")
    assert panel.current_file() is e2
    window._remote_command("ok")
    assert played == ["S01E01", "S01E02"]
    window._remote_command("back")
    assert not popup.isVisible()


def test_finestra_episodi_in_modalita_tv(window, monkeypatch):
    from reorder_film.gui.series_dialog import SeriesDialog
    rep = next(m for m in window.model.movies if m.series_rep)
    played = []
    dlg = SeriesDialog(rep, None, played.append, lambda m: None)
    dlg.remote_key("down")
    assert dlg._selected_file().episode.code == "S01E02"
    dlg.remote_key("ok")                                      # si chiude prima di aprire il lettore
    assert dlg.result() == QtWidgets.QDialog.DialogCode.Accepted
    QtWidgets.QApplication.processEvents()
    assert [m.episode.code for m in played] == ["S01E02"]


# ------------------------------------------- 4.9: modalità TV più leggibile
def test_tv_a_caso_e_qualita(window):
    from PySide6.QtCore import QEvent, Qt
    from PySide6.QtGui import QKeyEvent
    from reorder_film.gui.tv_mode import quality_tags
    from reorder_film.videoinfo import VideoInfo
    inception = next(m for m in window.model.movies if m.display_title() == "Inception")
    inception.video = VideoInfo(width=3840, height=2160, hdr=True, audio=["ITA", "ENG"], subs=["ITA"])
    assert quality_tags(inception) == ["4K", "HDR", "Audio ITA · ENG", "Sottotitoli ITA"]
    window.enter_tv()
    tv = window.tv_view
    tv.resize(1920, 1080)

    def key(k):
        tv.keyPressEvent(QKeyEvent(QEvent.Type.KeyPress, k, Qt.KeyboardModifier.NoModifier))

    tv.in_bar, tv.bar_col = True, [k for k, _l, _a in tv.bar_items()].index("random")
    key(Qt.Key.Key_Return)                                    # «A caso»: la scheda di un titolo
    first = tv.detail
    assert first is not None and [k for k, _l in tv.detail_buttons()][:2] == ["play", "random"]
    tv.grab()
    key(Qt.Key.Key_Right)                                     # «Un altro»
    key(Qt.Key.Key_Return)
    assert tv.detail is not first and tv.detail_buttons()[tv.detail_btn][0] == "random"
    key(Qt.Key.Key_Escape)
    assert tv.detail is None and "random" not in [k for k, _l in tv.detail_buttons()]
    tv.open_detail(inception)
    tv.grab()                                                 # con le etichette della qualità


def test_dimensione_del_testo(window, monkeypatch):
    from reorder_film.gui.tv_mode import TV_TEXT
    window.settings.extra["scala_testo"] = 1.3
    window.enter_tv()
    tv = window.tv_view
    assert abs(tv.scale - TV_TEXT * 1.3) < 1e-6
    assert tv._fs(15, 50, 1080) == int(1080 / 50 * TV_TEXT * 1.3)
    window.exit_tv()
    # all'avvio: tutta la finestra più grande
    from reorder_film import app as appmod
    from reorder_film.config import Settings
    monkeypatch.delenv("QT_SCALE_FACTOR", raising=False)
    monkeypatch.setattr(Settings, "load", classmethod(lambda cls: cls(extra={"scala_testo": 1.15})))
    appmod._apply_text_size()
    assert os.environ["QT_SCALE_FACTOR"] == "1.15"
    monkeypatch.delenv("QT_SCALE_FACTOR")


# ---------------------------------------------------- 4.10: licenze di terze parti
def test_licenze_di_terze_parti():
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    QtWidgets.QApplication.instance() or QtWidgets.QApplication([])
    import importlib.util
    from pathlib import Path
    spec = importlib.util.spec_from_file_location("make_licenses", Path(__file__).parent.parent / "tools" / "make_licenses.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    build = mod.build
    text = build()
    for name in ("PySide6", "FFmpeg", "LGPL", "Requests", "Segno", "MediaInfo", "TMDB"):
        assert name in text
    from reorder_film.gui.attribution import LicensesDialog, licenses_text
    assert "FFmpeg" in licenses_text()                       # il file del progetto (e dell'exe)
    dlg = LicensesDialog()
    assert "LGPL" in dlg.text.toPlainText()


# ----------------------------------- 4.12: ricerca dal telefono, salvaschermo, .srt
def test_sottotitoli_srt_nel_lettore(tmp_path):
    from PySide6.QtCore import QEvent, Qt
    from PySide6.QtGui import QKeyEvent
    from reorder_film.gui.player import PlayerWindow
    from reorder_film.organizer import MovieFile
    from reorder_film.parser import parse_filename
    film = tmp_path / "Heat (1995).mkv"
    film.write_bytes(b"non un video vero")
    (tmp_path / "Heat (1995).ita.srt").write_text(
        "1\n00:00:01,000 --> 00:00:04,000\nBuongiorno\n\n2\n00:00:05,000 --> 00:00:06,000\nArrivederci\n",
        encoding="utf-8")
    movie = MovieFile(film, parse_filename(film.name))
    player = PlayerWindow(movie)
    assert [s.lang for s in player.ext_subs] == ["it"]
    player._set_external(0)
    assert player.ext_track is not None
    player._update_subtitle(2000)
    assert player.overlay.text == "Buongiorno"
    key = lambda k: player.keyPressEvent(QKeyEvent(QEvent.Type.KeyPress, k, Qt.KeyboardModifier.NoModifier))  # noqa: E731
    key(Qt.Key.Key_H)                                         # ritarda di mezzo secondo
    assert player.sub_offset == 500 and "dopo di 0,5 s" in player.osd.flash_text
    player._update_subtitle(4200)
    assert player.overlay.text == "Buongiorno"                # con il ritardo è ancora la prima battuta
    key(Qt.Key.Key_G)
    key(Qt.Key.Key_G)
    assert player.sub_offset == -500
    player._choose_embedded(-1)                               # un'altra traccia: il .srt si spegne
    assert player.ext_track is None and player.overlay.text == ""
    player.close()


def test_ricerca_dal_telefono(window):
    import urllib.request
    from PySide6.QtTest import QTest
    from reorder_film.gui.remote import RemoteServer, clean_query
    assert clean_query("  Matrix\n\x00 Reloaded  ") == "Matrix Reloaded"
    server = RemoteServer("segreto")
    got = []
    server.search.connect(got.append)
    port = server.start(port=0, host="127.0.0.1")
    try:
        req = urllib.request.Request(f"http://127.0.0.1:{port}/r/segreto/s", data="Pulp".encode("utf-8"),
                                     method="POST")
        assert urllib.request.urlopen(req, timeout=5).status == 204
        for _ in range(50):
            if got:
                break
            QTest.qWait(20)
    finally:
        server.stop()
    assert got == ["Pulp"]
    window._remote_search("Pulp")                              # nella collezione
    assert window.search_edit.text() == "Pulp" and window.proxy.rowCount() == 1
    window.enter_tv()                                          # in modalità TV
    window._remote_search("Inception")
    tv = window.tv_view
    assert tv.filters.text == "Inception" and tv.rows and not tv.in_bar
    assert tv.rows[0].movies[0].display_title() == "Inception"
    window._remote_search("zzz")
    assert tv.rows == [] and tv.in_bar


def test_salvaschermo_in_modalita_tv(window, monkeypatch):
    from PySide6.QtCore import QEvent, Qt
    from PySide6.QtGui import QKeyEvent, QPixmap
    for i, m in enumerate(window.model.movies):
        if m.match:
            m.match.backdrop_path = f"/bd{i}.jpg"
    window.enter_tv()
    tv = window.tv_view
    tv.resize(1600, 900)
    for i in range(len(window.model.movies)):
        tv._images[f"w780/bd{i}.jpg"] = QPixmap(780, 439)
    monkeypatch.setattr(tv.window(), "isActiveWindow", lambda: True)
    assert tv._idle.isActive() and not tv.saver
    tv.start_saver()                                           # dopo 5 minuti senza toccare niente
    assert tv.saver and tv._saver_movies
    tv.grab()                                                  # le immagini si disegnano
    tv._saver_start -= 20                                      # passa alla prossima
    tv._saver_step()
    assert tv._saver_index == 1
    first = tv.current
    tv.keyPressEvent(QKeyEvent(QEvent.Type.KeyPress, Qt.Key.Key_Right, Qt.KeyboardModifier.NoModifier))
    assert not tv.saver and tv.current is first               # il tasto chiude il salvaschermo e basta
    monkeypatch.setattr(tv.window(), "isActiveWindow", lambda: False)
    tv.start_saver()                                           # lettore davanti: niente salvaschermo
    assert not tv.saver


# -------------------------------------------- 4.13: vetro, caratteri, animazioni
def test_caratteri_e_vetro(window):
    from PySide6.QtGui import QPixmap
    from reorder_film.gui import theme
    from reorder_film.gui.animated import check_pixmap
    from reorder_film.gui.frost import blurred, glass_menu
    big = theme.display_font(30)
    assert big.family() == theme.CINEMA and big.pixelSize() > 30   # titoli da cinema
    assert theme.display_font(14).family() != theme.CINEMA          # i piccoli restano leggibili
    assert theme.display_font(30, bold=False).family() != theme.CINEMA
    pm = QPixmap(200, 100)
    assert blurred(pm).size() == pm.size()
    menu = glass_menu(QtWidgets.QMenu())
    assert menu.testAttribute(QtCore.Qt.WidgetAttribute.WA_TranslucentBackground)
    empty, full = check_pixmap(0.0, "#3ecf8e").toImage(), check_pixmap(1.0, "#3ecf8e").toImage()
    count = lambda im: sum(im.pixelColor(x, y).alpha() > 0 for x in range(im.width()) for y in range(im.height()))  # noqa: E731
    assert count(empty) == 0 and count(full) > 50                   # la spunta si disegna
    # pannello dei filtri e scheda: lo sfondo sfocato c'è
    window._refresh_genres()
    window._set_collection_enabled(True)
    window.resize(1400, 900)
    window.show()
    window.filters_btn.click()
    assert not window.filters_panel._backdrop.isNull()
    window._close_filters_panel()
    movie = window.model.movies[0]
    window.open_detail(movie)
    assert not window.detail_popup._backdrop.isNull()
    window.progress_label.setText("Prova")
    window._set_mode("cinema", save=False)
    window.toast.show_message("Prova del vetro")
    assert not window.toast._backdrop.isNull()


def test_pulsante_visto_e_cuore(window):
    inception = next(m for m in window.model.movies if m.display_title() == "Inception")
    window.resize(1400, 900)
    window.show()
    window.open_detail(inception)
    assert "Segna come visto" in window.d_seen.toolTip()
    window.d_seen.click()                                       # la spunta si disegna
    assert window.is_watched(inception) and "Visto" in window.d_seen.toolTip()
    window.d_seen.click()
    assert not window.is_watched(inception)
    window.d_fav.click()                                        # il cuore fa un battito
    assert window.in_list("Preferiti", inception)


def test_etichetta_serie_elegante(window):
    window._set_view("grid")
    window.grid.resize(1200, 700)
    window.grid.grab()                                          # la nuova etichetta si disegna


def test_cuore_sulla_locandina(window, monkeypatch):
    from PySide6.QtCore import QEvent, QPointF, Qt
    from PySide6.QtGui import QMouseEvent
    from reorder_film.gui.widgets import PosterDelegate
    window._set_mode("cinema", save=False)
    window._set_view("grid")
    opened = []
    monkeypatch.setattr(type(window), "open_detail", lambda self, m: opened.append(m))
    index = window.proxy.index(0, 0)
    movie = window._movie_at(index)
    rect = window.grid.visualRect(index)
    opt = QtWidgets.QStyleOptionViewItem()
    opt.rect = rect
    spot = PosterDelegate.heart_rect(rect).center()
    click = QMouseEvent(QEvent.Type.MouseButtonRelease, QPointF(spot), QPointF(spot), Qt.MouseButton.LeftButton,
                        Qt.MouseButton.NoButton, Qt.KeyboardModifier.NoModifier)
    window.grid.itemDelegate().editorEvent(click, window.proxy, opt, index)
    assert window.in_list("Preferiti", movie) and opened == []   # ♥ senza aprire la scheda
    assert PosterDelegate.favorite_of(movie)
    window.grid.grab()                                            # il cuore pieno si disegna
    window.grid.itemDelegate().editorEvent(click, window.proxy, opt, index)
    assert not window.in_list("Preferiti", movie)
    window._set_mode("organize", save=False)                      # in Riorganizza c'è la spunta
    window._set_view("grid")
    index = window.proxy.index(0, 0)
    opt.rect = window.grid.visualRect(index)
    window.grid.itemDelegate().editorEvent(click, window.proxy, opt, index)
    assert not window.in_list("Preferiti", window._movie_at(index))
    window._set_mode("cinema", save=False)


# ------------------------------------------------ 4.15: logo del titolo
def test_scelta_del_logo():
    from reorder_film.tmdb import best_logo
    logos = [{"file_path": "/en.png", "iso_639_1": "en", "vote_average": 9},
             {"file_path": "/it.png", "iso_639_1": "it", "vote_average": 5},
             {"file_path": "/it.svg", "iso_639_1": "it", "vote_average": 10},
             {"file_path": "/fr.png", "iso_639_1": "fr", "vote_average": 10}]
    assert best_logo(logos) == "/it.png"                       # prima l'italiano (e solo PNG)
    assert best_logo(logos[:1] + logos[3:]) == "/en.png"
    assert best_logo([{"file_path": "/x.png", "iso_639_1": None}]) == "/x.png"
    assert best_logo([]) == ""


def test_titolo_senza_tagli_e_logo():
    from PySide6.QtCore import QRect
    from PySide6.QtGui import QColor, QPainter, QPixmap
    from reorder_film.gui.title_art import logo_is_visible, paint_title
    canvas = QPixmap(800, 300)
    canvas.fill(QColor("#000000"))
    p = QPainter(canvas)
    long = "L'urlo di Chen terrorizza anche l'Occidente"
    used = paint_title(p, QRect(0, 0, 600, 120), long, None, 90, 30)
    assert used <= 120                                         # si rimpicciolisce: niente righe tagliate
    white = QPixmap(500, 120)
    white.fill(QColor("#ffffff"))
    assert logo_is_visible(white)
    used = paint_title(p, QRect(0, 150, 300, 100), long, white, 90, 30)
    assert used == 72                                          # il logo entra in larghezza, proporzioni intatte
    black = QPixmap(500, 120)
    black.fill(QColor("#050505"))
    assert not logo_is_visible(black)                          # logo nero: meglio il titolo scritto
    p.end()


def test_logo_nella_modalita_tv(window, monkeypatch):
    from PySide6.QtGui import QColor, QPixmap
    asked = []
    monkeypatch.setattr(window.loader, "request", lambda path, size: asked.append((path, size)))
    for m in window.model.movies:
        if m.match:
            m.match.logo_path = f"/logo{m.match.tmdb_id}.png"
    window.enter_tv()
    tv = window.tv_view
    tv.resize(1600, 900)
    tv.grab()
    assert any(size == "w500" for _p, size in asked)           # il logo viene chiesto
    logo = QPixmap(500, 150)
    logo.fill(QColor("#ffffff"))
    window._on_image_loaded(f"w500{tv.current.match.logo_path}", logo.toImage())
    assert tv._logo(tv.current) is not None
    tv.grab()                                                  # disegnato al posto del titolo


def test_classifica_in_modalita_tv(tmp_path):
    from PySide6.QtWidgets import QWidget
    from reorder_film.gui.home import build_sections
    from reorder_film.gui.tv_mode import TvView, tv_rows
    make_files(tmp_path, [f"Film {i} ({2000 + i}).mkv" for i in range(12)])
    movies = scan_folder(tmp_path)
    for i, m in enumerate(movies):
        m.match = match(100 + i, f"Film {i}", 2000 + i, ["Dramma"])
        m.match.vote = 5.0 + i * 0.3
    rows = tv_rows(movies, build_sections(movies))
    top = next(r for r in rows if r.title == "I più votati")
    assert top.ranked and not rows[0].ranked
    host = QWidget()
    host.resize(1600, 900)
    tv = TvView(rows, lambda _m: None, lambda *a: None, host)
    tv.resize(1600, 900)
    tv.row = rows.index(top)
    tv.grab()                                                   # numeri e locandine si disegnano
    cards = [rect for rect, r, _i in tv._hits if r == tv.row]
    assert len(cards) >= 2 and cards[1].left() - cards[0].right() > 60   # c'è spazio per il numero


# ------------------------------------------------ 4.17: prossimo episodio ai titoli di coda
def test_prossimo_episodio_durante_i_titoli_di_coda(window, monkeypatch):
    from reorder_film.gui.player import PlayerWindow
    eps = [m for m in window.model.movies if m.kind == "episode"]
    player = PlayerWindow(eps[0], 0, eps)
    monkeypatch.setattr(player.player, "duration", lambda: 2_400_000)
    player._on_position(1_200_000)
    assert not player._next_timer.isActive()                     # a metà: niente
    player._on_position(2_370_000)                               # ultimi 30 s: titoli di coda
    assert player._next_timer.isActive() and "Prossimo episodio" in player.banner_text.text()
    player._cancel_next()                                        # «Annulla»
    player._on_position(2_380_000)
    assert not player._next_timer.isActive() and player.banner.isHidden()
    player._countdown = 0
    player._next_cancelled = False
    player._on_position(2_390_000)
    player._countdown = 0
    player._tick_next()                                          # allo zero parte il successivo
    assert player.movie is eps[1]
    player.close()


# ------------------------------------------------ 4.17: pagina della saga
def test_saga_completa_da_tmdb(monkeypatch):
    from reorder_film.tmdb import TMDbClient
    c = TMDbClient("chiave-finta")
    calls = []

    def fake_get(path, _attempts=5, **params):
        calls.append(path)
        return {"name": "Rocky - Collezione", "overview": "Il pugile di Filadelfia.", "backdrop_path": "/bd.jpg",
                "parts": [{"id": 3, "title": "Rocky III", "release_date": "1982-05-28", "poster_path": "/r3.jpg"},
                          {"id": 1, "title": "Rocky", "release_date": "1976-11-21", "poster_path": "/r1.jpg"},
                          {"id": 9, "title": "Rocky VII", "release_date": ""},
                          {"id": 2, "title": "Rocky II", "release_date": "1979-06-15"}]}
    monkeypatch.setattr(c, "_get", fake_get)
    assert c.collection_info(1575, offline=True) is None          # senza internet e senza cache: niente
    info = c.collection_info(1575)
    assert [p["title"] for p in info["parts"]] == ["Rocky", "Rocky II", "Rocky III", "Rocky VII"]
    assert info["parts"][0]["year"] == 1976 and info["parts"][-1]["year"] is None
    assert c.collection_info(1575) is info and calls == ["/collection/1575"]   # la seconda volta dalla cache


def test_pagina_della_saga(tmp_path):
    from reorder_film.gui.saga_page import SagaDialog, next_to_watch, saga_entries
    make_files(tmp_path, ["Rocky (1976).mkv", "Rocky III (1982).mkv"])
    movies = scan_folder(tmp_path)
    movies[0].match = match(1, "Rocky", 1976, ["Dramma"])
    movies[1].match = match(3, "Rocky III", 1982, ["Dramma"])
    info = {"name": "Rocky - Collezione", "overview": "", "bd": "",
            "parts": [{"id": 1, "title": "Rocky", "year": 1976, "poster": "/r1.jpg"},
                      {"id": 2, "title": "Rocky II", "year": 1979, "poster": ""},
                      {"id": 3, "title": "Rocky III", "year": 1982, "poster": ""}]}
    owned = {1: movies[0], 3: movies[1]}
    entries = saga_entries(info, owned, lambda m: m is movies[0])
    assert [e.movie is not None for e in entries] == [True, False, True]
    assert entries[0].watched and not entries[2].watched
    assert next_to_watch(entries).title == "Rocky III"           # il primo che hai e non hai visto
    played, shown = [], []
    dlg = SagaDialog(info, entries, None, shown.append, played.append)
    assert "Ne hai 2 su 3" in dlg.stats.text() and "1 già visto" in dlg.stats.text() and "ne manca 1" in dlg.stats.text()
    assert "Continua la saga" in dlg.play_btn.text()
    dlg.play_btn.click()
    assert played == [movies[1]]


def test_pulsante_tutta_la_saga(window, monkeypatch):
    film = next(m for m in window.model.movies if m.kind == "film" and m.match)
    film.match.collection_id, film.match.collection = 1575, "Rocky - Collezione"
    window._show_saga(film)
    assert not window.d_saga_open.isHidden()                    # anche con un film solo della saga

    class FakeClient:
        def collection_info(self, cid, offline=False):
            return {"name": "Rocky", "parts": [{"id": film.match.tmdb_id, "title": "Rocky", "year": 1976}]}
    opened = []
    monkeypatch.setattr(window, "client", FakeClient())
    monkeypatch.setattr(window, "_show_saga_page", opened.append)
    window.open_saga(film)
    assert opened and opened[0]["name"] == "Rocky"


# ------------------------------------------------ 4.18: modalità TV più completa
def test_tv_preferiti_visti_e_riprendi(window, monkeypatch):
    from PySide6.QtCore import QEvent, Qt
    from PySide6.QtGui import QKeyEvent
    window.enter_tv()
    tv = window.tv_view
    tv.resize(1600, 900)
    film = next(m for m in window.model.movies if m.kind == "film" and m.match)
    monkeypatch.setattr(window, "_resume_for", lambda m: 2_712_000 if m is film else 0)
    monkeypatch.setattr(window, "progress_fraction", lambda m: 0.4 if m is film else None)
    tv.open_detail(film)
    keys = [k for k, _l in tv.detail_buttons()]
    assert keys[:3] == ["play", "fav", "seen"]
    assert "Riprendi da 45:12" in tv.detail_buttons()[0][1]
    tv.grab()

    def press(key):
        tv.keyPressEvent(QKeyEvent(QEvent.Type.KeyPress, key, Qt.KeyboardModifier.NoModifier))
    if window._lists_ready():
        press(Qt.Key.Key_Right)
        press(Qt.Key.Key_Return)                                    # ♡ → ♥
        assert window.in_list("Preferiti", film) or "Nei Preferiti" in tv.detail_buttons()[1][1]
    tv.detail_btn = keys.index("seen")
    press(Qt.Key.Key_Return)
    assert window.is_watched(film) and "✓" in tv.detail_buttons()[keys.index("seen")][1]
    tv.close_detail()
    tv.grab()                                                       # spunta e barretta sulle locandine
    window.exit_tv()


def test_tv_saga_a_tutto_schermo(window, monkeypatch):
    from PySide6.QtCore import QEvent, Qt
    from PySide6.QtGui import QKeyEvent
    film = next(m for m in window.model.movies if m.kind == "film" and m.match)
    film.match.collection_id, film.match.collection = 1575, "Rocky - Collezione"
    info = {"name": "Rocky - Collezione", "bd": "", "parts": [
        {"id": film.match.tmdb_id, "title": film.display_title(), "year": 1976, "poster": ""},
        {"id": 999999, "title": "Rocky II", "year": 1979, "poster": "/r2.jpg"}]}
    monkeypatch.setattr(window, "_fetch_saga", lambda movie, done: done(info))
    asked = []
    monkeypatch.setattr(window.loader, "request", lambda path, size: asked.append((path, size)))
    window.enter_tv()
    tv = window.tv_view
    tv.resize(1600, 900)
    tv.open_detail(film)
    tv.detail_btn = [k for k, _l in tv.detail_buttons()].index("saga")
    played = []
    tv.activated.disconnect()
    tv.activated.connect(played.append)

    def press(key):
        tv.keyPressEvent(QKeyEvent(QEvent.Type.KeyPress, key, Qt.KeyboardModifier.NoModifier))
    press(Qt.Key.Key_Return)
    assert tv.saga is not None and ("/r2.jpg", "w342") in asked   # la locandina di quello che manca
    assert tv.saga_items()[0][0] == "play"                          # «Inizia la saga»
    tv.grab()
    press(Qt.Key.Key_Return)
    assert played == [film]
    press(Qt.Key.Key_Right)
    press(Qt.Key.Key_Right)                                         # Rocky II: non ce l'hai
    press(Qt.Key.Key_Return)
    assert tv.saga is not None
    press(Qt.Key.Key_Escape)                                        # torna alla scheda
    assert tv.saga is None and tv.detail is film
    window.exit_tv()


def test_colore_del_film_e_dissolvenza():
    from PySide6.QtGui import QColor, QPixmap
    from reorder_film.gui.tv_mode import backdrop_tint
    red = QPixmap(200, 100)
    red.fill(QColor("#c0201a"))
    tint = backdrop_tint(red)
    assert tint.red() > tint.blue() and tint.valueF() < 0.5        # rosso, ma scuro quanto basta


# ------------------------------------------------ 4.19: schermata di avvio
def test_schermata_di_avvio(qt_app):
    import time
    from PySide6.QtWidgets import QWidget
    from reorder_film.gui.splash import Splash
    splash = Splash()
    splash.show()
    splash.grab()                                               # si disegna
    window = QWidget()
    window.setWindowOpacity(0.0)
    window.show()
    state = {"ready": False}
    splash.finish(window, lambda: state["ready"], min_s=0.1, max_s=5)
    end = time.monotonic() + 0.4
    while time.monotonic() < end:
        qt_app.processEvents()
    assert not splash.done                                      # la collezione non è pronta: aspetta
    state["ready"] = True
    end = time.monotonic() + 2
    while time.monotonic() < end and not splash.done:
        qt_app.processEvents()
    end = time.monotonic() + 0.3
    while time.monotonic() < end:
        qt_app.processEvents()
    assert splash.done and window.windowOpacity() == 1.0        # sfumato, e la finestra è comparsa
    window.close()
    window.deleteLater()


def test_avvio_non_aspetta_senza_collezione(qt_app):
    import time
    from PySide6.QtWidgets import QWidget
    from reorder_film.gui.splash import Splash
    splash = Splash()
    window = QWidget()
    splash.finish(window, lambda: (_ for _ in ()).throw(RuntimeError("x")), min_s=0.05, max_s=5)
    end = time.monotonic() + 1.5
    while time.monotonic() < end and not splash.done:
        qt_app.processEvents()
    assert splash.done                                          # un errore non blocca l'avvio
    window.deleteLater()


# ------------------------------------------------ 4.20: scivolate in TV, saghe e serie da finire
def test_tv_locandine_che_scivolano(window, qt_app):
    import time
    window.enter_tv()
    tv = window.tv_view
    tv.resize(1600, 900)
    tv.grab()
    tv.move(d_col=1)
    tv.move(d_col=1)
    assert tv._anim.isActive()
    tv.grab()                                                    # a metà strada si disegna lo stesso
    assert tv._hpos.get(tv.row, 0) < max(0, tv.cols[tv.row] - 1) or tv.cols[tv.row] <= 1
    end = time.monotonic() + 1.5
    while tv._anim.isActive() and time.monotonic() < end:
        qt_app.processEvents()
        tv._animate()
    assert not tv._anim.isActive()
    assert tv._hpos[tv.row] == float(max(0, tv.cols[tv.row] - 1))   # arrivata al suo posto
    window.exit_tv()


def test_saghe_e_serie_da_finire(tmp_path):
    from reorder_film.gui.home import build_sections
    make_files(tmp_path, ["Rocky (1976).mkv", "Rocky II (1979).mkv", "Rocky III (1982).mkv", "Alien (1979).mkv",
                          "Dark S01E01.mkv", "Dark S01E02.mkv"])
    movies = scan_folder(tmp_path)
    by = {m.path.name: m for m in movies}
    for n, (name, year) in enumerate([("Rocky", 1976), ("Rocky II", 1979), ("Rocky III", 1982)]):
        m = by[f"{name} ({year}).mkv"]
        m.match = match(10 + n, name, year, ["Dramma"])
        m.match.collection_id = 1575
    by["Alien (1979).mkv"].match = match(20, "Alien", 1979, ["Horror"])
    ep1, ep2 = by["Dark S01E01.mkv"], by["Dark S01E02.mkv"]
    rep = ep1
    rep.series_rep, rep.series_group = True, [ep1, ep2]
    for e in (ep1, ep2):
        e.match = match(70, "Dark", 2017, ["Mistero"], media="tv") if "media" in match.__code__.co_varnames \
            else match(70, "Dark", 2017, ["Mistero"])
    watched = {id(by["Rocky (1976).mkv"]): 100.0, id(ep1): 200.0}
    when = lambda m: watched.get(id(m))                       # noqa: E731
    sections = build_sections(movies, watched_when=when, file_watched=when)
    titles = {s.title: s for s in sections}
    assert "Saghe da finire" in titles
    assert movies[titles["Saghe da finire"].rows[0]] is by["Rocky II (1979).mkv"]   # il prossimo della saga
    if any(m.kind == "episode" for m in movies):
        assert movies[titles["Serie da finire"].rows[0]] is rep


# ------------------------------------------------ 4.20: lettore più bello e più comodo
def test_lettore_indicatore_velocita_e_fine(window, monkeypatch):
    from PySide6.QtCore import QEvent, Qt
    from PySide6.QtGui import QKeyEvent
    from reorder_film.gui.player import PlayerWindow, ends_at, speed_label
    assert speed_label(1.25) == "1,25×" and speed_label(1.0) == "1×"
    assert ends_at(0, 3_600_000, 1.0, now=0) == ends_at(0, 1_800_000, 0.5, now=0)   # a metà velocità dura il doppio
    film = next(m for m in window.model.movies if m.kind == "film")
    volumes = []
    player = PlayerWindow(film, 0, [film], volume=40)
    player.volume_changed.connect(volumes.append)
    assert player.volume.value() == 40                            # il volume ricordato
    monkeypatch.setattr(player.player, "duration", lambda: 6_000_000)
    monkeypatch.setattr(player.player, "position", lambda: 1_000_000)

    def press(key, mod=Qt.KeyboardModifier.NoModifier):
        player.keyPressEvent(QKeyEvent(QEvent.Type.KeyPress, key, mod))
    player.change_volume(10)                                      # (↑ nel lettore porta ai pulsanti)
    assert volumes == [50] and player.osd.flashing and "Volume 50%" in player.osd.flash_text
    press(Qt.Key.Key_Plus)
    assert player.player.playbackRate() == 1.25 and "1,25" in player.speed_btn.text()
    press(Qt.Key.Key_Minus)
    press(Qt.Key.Key_Minus)
    assert player.player.playbackRate() == 0.75
    press(Qt.Key.Key_Right, Qt.KeyboardModifier.ShiftModifier)
    assert "+1 min" in player.osd.flash_text
    player._update_ends()
    assert player.ends_label.text().startswith("finisce alle ")
    player._remaining = True
    player._update_ends()
    assert player.total_label.text().startswith("−")             # quanto manca
    info = player.pause_info()
    assert info.title == film.display_title() and "finisce alle" in info.where and 0 < info.position < 1
    player.osd.set_pause(info)
    player.osd.resize(1280, 720)
    player.osd.grab()                                             # la schermata di pausa si disegna
    player.close()


# ------------------------------------------------ 4.20.1: registratore di blocchi
def test_registratore_di_blocchi(qt_app, tmp_path):
    import time
    from reorder_film.app import start_watchdog
    log = tmp_path / "errori.log"
    heart = start_watchdog(log, stall_s=0.6)
    qt_app.processEvents()
    time.sleep(2.2)                                  # la finestra «non risponde»
    qt_app.processEvents()
    text = log.read_text(encoding="utf-8")
    assert "BLOCCO" in text and "test_registratore_di_blocchi" in text   # dice anche dove
    heart.stop()


def test_chiusura_del_lettore_in_pausa(window):
    from reorder_film.gui.player import PlayerWindow
    film = next(m for m in window.model.movies if m.kind == "film")
    player = PlayerWindow(film, 0, [film])
    player.osd.set_pause(player.pause_info())
    player.osd.flash("❚❚", "Pausa")
    player.close()
    assert not player.osd.isVisible() and not player.osd._tick.isActive() and player.osd.pause is None


# ------------------------------------------------ 4.21: nomi difficili
def test_nomi_con_numeri_e_parole_in_testa():
    from reorder_film.parser import parse_filename, title_fallbacks
    p = parse_filename("01_Poltergeist Demoniache presenze 1982 mp4 476737")
    assert (p.title, p.year, p.indexed) == ("Poltergeist Demoniache presenze", 1982, True)
    assert parse_filename("( Horror) Saw IV 2008 ( B. Russell - S. Patterson) DVX ITA").title == "Saw IV"
    assert parse_filename("(DivX-ITA) Tel chi el telun - Aldo, Giovanni e Giacomo").title.startswith("Tel chi el telun")
    assert parse_filename("@imiglioricartoni -Dumbo - L'Elefante Volante (2)").title == "Dumbo - L'Elefante Volante"
    assert parse_filename("21 Jump Street (2012)").title == "21 Jump Street"           # i titoli con numeri restano
    assert parse_filename("300 (2006)").title == "300"
    assert "500" in parse_filename("(500) giorni insieme (2009)").title
    assert "The Shining" in title_fallbacks("mm The Shining")
    assert "SHINING" in " ".join(title_fallbacks("thecollector@THE SHINING"))
    assert "Tel chi el telun" in title_fallbacks("Tel chi el telun - Aldo, Giovanni e Giacomo")
    assert "Lilo e Stitch 2" in title_fallbacks("Lillo e Stitch 2")
    assert "del Mostro della Palude" not in title_fallbacks("Vendetta del Mostro della Palude")  # niente tagli a caso


def test_la_cartella_sceglie_fra_titoli_uguali(monkeypatch, tmp_path):
    from pathlib import Path
    from reorder_film.parser import folder_hint
    from reorder_film.tmdb import MovieMatch, TMDbClient
    assert folder_hint(Path("D:/Film/Cartoni/dragonball movies/05.mkv")) == "dragonball"
    assert folder_hint(Path("D:/Film/Horror/x.avi")) is None                           # cartella generica
    c = TMDbClient("chiave-finta")
    films = [MovieMatch(1, "Il più forte del mondo", "Il più forte del mondo", 2016, None, [], None, "", 6.0),
             MovieMatch(2, "Dragon Ball Z - Il più forte del mondo", "ドラゴンボールZ", 1990, None, [], None, "", 6.7)]
    monkeypatch.setattr(c, "search", lambda title, year=None: list(films))
    assert c.best_match("Il più forte del mondo", None).tmdb_id == 1
    assert c.best_match("Il più forte del mondo", None, hint="dragonball").tmdb_id == 2
    films2 = [MovieMatch(3, "Dragon Ball Z - La vendetta divina", "x", 1989, None, [], None, "", 6.0)]
    monkeypatch.setattr(c, "search", lambda title, year=None: list(films2))
    assert c.best_match("La vendetta divina", None).tmdb_id == 3                      # il titolo è contenuto


# ------------------------------------------------ 4.22: altri nomi difficili
@pytest.mark.parametrize("stem, title, year, part", [
    ("The.Breakfast.Club.1985", "The Breakfast Club", 1985, None),              # .Club non è un sito
    ("The_Final_Destination_3D_2009_HD", "The Final Destination", 2009, None),  # «Final» non è spazzatura
    ("Apocalypse.Now.1979", "Apocalypse Now", 1979, None),
    ("The.Thin.Red.Line.1998", "The Thin Red Line", 1998, None),
    ("The.Full.Monty.1997", "The Full Monty", 1997, None),
    ("Divx.ITA.Requiem.For.A.Dream.DVD-RTL.[Hyps]", "Requiem For A Dream", None, None),
    ("DivX Ita - Full metal jacket", "Full metal jacket", None, None),
    ("@film_down_load  GENERAZIONE PROTEUS (1977)", "Generazione Proteus", 1977, None),
    ("@film_down_load -parte-1-IL RITORNO DEI MORTI VIVENTI (1985)", "Il Ritorno Dei Morti Viventi", 1985, 1),
    ("La.banda.dei.babbi.natale.CB01.mkv", "La banda dei babbi natale", None, None),
    ("Cappuccetto rosso sangue mkv 369105", "Cappuccetto rosso sangue", None, None),
    ("Death_of_a_Salesman_02_JackTorrents", "Death of a Salesman", None, 2),
    ("21 Jump Street (2012)", "21 Jump Street", 2012, None),
])
def test_altri_nomi_difficili(stem, title, year, part):
    from reorder_film.parser import parse_filename
    p = parse_filename(stem)
    assert (p.title, p.year, p.part) == (title, year, part)


def test_titolo_dalla_cartella_e_contenuti_speciali():
    from pathlib import Path
    from reorder_film.parser import is_extra, parse_path, title_fallbacks
    p = parse_path(Path("D:/Film/Drammatici/Gran Torino/CD1.avi"))
    assert (p.title, p.part) == ("Gran Torino", 1)
    assert parse_path(Path("D:/Film/Horror/Saw 1-7/SAW III/CD2.avi")).title == "Saw III"
    assert is_extra("bonus 1") and is_extra("Extras") and is_extra("Making of") and not is_extra("Bonus Track")
    halves = title_fallbacks("Sergio Leone-Per Qualche Dollaro In Più")
    assert halves.index("Per Qualche Dollaro In Più") < halves.index("Sergio Leone")   # prima la metà lunga
    assert "Eyes wide shut" in title_fallbacks("Eyes wide shut-Kubrick")
    assert "American Pie" in title_fallbacks("American Pie 1")
    assert "Star Wars Episodio III La Vendetta Dei Sith" in title_fallbacks("Guerre Stellari Episodio III La Vendetta Dei Sith")
    assert "Cosi e la vita Teck" in title_fallbacks("Aldo Giovanni e Giacomo Cosi e la vita Teck", None,
                                                   "Aldo Giovanni e Giacomo")
    assert "Porgi L'Altra Guancia" in title_fallbacks("Bud Spencer & Terence Hill Porgi L'Altra Guancia", 1974)


def test_scansione_salta_i_contenuti_speciali(tmp_path):
    from reorder_film.organizer import scan_folder
    make_files(tmp_path, ["Animal House (1978).avi", "bonus 1.avi", "bonus 2.avi"])
    names = [m.path.name for m in scan_folder(tmp_path)]
    assert names == ["Animal House (1978).avi"]


# ------------------------------------------------ 4.23: corti Looney Tunes e altri nomi
def test_corti_looney_tunes(tmp_path):
    from reorder_film.organizer import mark_series, scan_folder
    from reorder_film.parser import parse_short, season_name
    s = parse_short("LT_02_11_1946_La_minaccia_del_topo_Mouse")
    assert (s.label, s.year, s.month, s.day, s.title, s.original) == ("Looney Tunes", 1946, 11, 2,
                                                                       "La minaccia del topo", "Mouse")
    s = parse_short("LT_02-04-1955_Orme.nella.sabbia_Sandy.claws_@CartoonAnimeITA")
    assert (s.title, s.original) == ("Orme nella sabbia", "Sandy claws")
    assert parse_short("MM_03_05_1952_Silvestro_e_cappuccetto").label == "Merrie Melodies"
    assert parse_short("Mamma mia (2008)") is None and season_name(1946) == "1946" and season_name(2) == "Stagione 2"
    folder = tmp_path / "LOONEY TUNES e MERRIE MELODIES completo"
    make_files(folder, ["LT_02_11_1946_La_minaccia_del_topo_Mouse.avi", "LT_02_02_1946_L'imbattibile_coniglio_Baseball.avi",
                        "MM_03_05_1952_Silvestro_e_cappuccetto.avi"])
    movies = scan_folder(tmp_path)
    assert all(m.local and m.identified and m.is_short and m.kind == "film" for m in movies)
    assert all(m.genres() == ["Corti", "Looney Tunes e Merrie Melodies"] for m in movies)   # una raccolta sola
    assert mark_series(movies) == {}                              # non sono più una serie
    by = {m.display_title(): m for m in movies}
    assert by["La minaccia del topo"].display_year() == 1946 and by["Silvestro e cappuccetto"].display_year() == 1952


def test_i_corti_con_la_data_nel_nome_non_si_spostano(tmp_path):
    from reorder_film.organizer import plan, scan_folder
    make_files(tmp_path / "Corti", ["LT_02_11_1946_La_minaccia_del_topo_Mouse.avi"])
    movies = scan_folder(tmp_path)
    plan(movies, tmp_path, rename=True, organize=True, unmatched_folder=True)   # nemmeno in «Da verificare»
    assert movies[0].target is None or movies[0].target == movies[0].path     # resta dov'è


@pytest.mark.parametrize("stem, title, part", [
    ("Watch Garfield 2006 mp4 473661", "Garfield", None),
    ("Watch Lilo amp Stitch 2002 mp4 475851", "Lilo & Stitch", None),
    ("Io Sto Con Gli Ippopotami (1ª Parte)", "Io Sto Con Gli Ippopotami", 1),
    ("Star_Wars_Episodio_V_L'impero_Colpisce_Ancora_Despecialized_Edition", "Star Wars Episodio V L'impero Colpisce Ancora", None),
    ("Sadame_no_Fansub_Lupin_III_Lupin", "Lupin III Lupin", None),
    ("Apocalypse Now-redux versione integrale 1979_@Cinefilandia", "Apocalypse Now-redux", None),
    ("La versione di Barney (2010)", "La versione di Barney", None),
    ("Quel movimento che mi piace tanto (Renzo Montagnani, Carlo Giuffré - Film completo)", "Quel movimento che mi piace tanto", None),
])
def test_nomi_dello_screenshot(stem, title, part):
    from reorder_film.parser import parse_filename
    p = parse_filename(stem)
    assert (p.title, p.part) == (title, part)


def test_cd_dentro_la_cartella_del_film():
    from pathlib import Path
    from reorder_film.parser import parse_path
    p = parse_path(Path("D:/Film/Comici/The.Worst.Horror.Movie.Ever.Made.2005.DVDrip.XViD-HViD/CD2/twhmem2-hvid.avi"))
    assert (p.title, p.year, p.part) == ("The Worst Horror Movie Ever Made", 2005, 2)


def test_riserve_con_anno_e_somiglianza():
    from reorder_film.gui.workers import _plausible, _same_year
    from reorder_film.parser import title_fallbacks
    from reorder_film.tmdb import MovieMatch
    old = MovieMatch(1, "Grano rosso sangue", "Children of the Corn", 1984, None, [], None, "", 6.0)
    assert _same_year(old, 2018) is None and _same_year(old, 1985) is old       # l'anno deve tornare
    escher = MovieMatch(2, "The Fantastic World of M.C. Escher", "x", 1980, None, [], None, "", 6.0)
    assert _plausible(escher, "m The") is None                                 # titolo che non c'entra
    assert "The martian" in title_fallbacks("Sopauvissuto The martian", 2015)
    assert "Gallo Cedrone" in title_fallbacks("Gallo Cedrone Carlo Verdone", 1998)
    assert "Sotto Il Ristorante Cinese" in title_fallbacks("Sotto Il Ristorante CineseBruno Bozzetto", 1986)
    assert "La storia di Trunks" in title_fallbacks("Special TV 02 La storia di Trunks")
    assert "Guerre stellari" in title_fallbacks("Star Wars Episodio Iv Una Nuova Speranza")
    assert "m The Shining" not in title_fallbacks("mm The Shining", 1980)       # «mm» non diventa «m»


def test_i_corti_ignorano_gli_abbinamenti_vecchi(tmp_path):
    """Con le versioni di prima «LT_01-01-1966…» era stato abbinato a «PRS 01»: l'archivio
    non deve rimetterlo, e salvando la voce sbagliata va via."""
    import sqlite3
    from reorder_film.library import Library
    from reorder_film.organizer import scan_folder
    make_files(tmp_path / "Corti", ["LT_01-01-1966_Gli.astrologi_The.astro-duck_@CartoonAnimeITA.avi",
                                    "LT_02_11_1946_La_minaccia_del_topo_Mouse.avi"])
    movies = scan_folder(tmp_path)
    lib = Library(tmp_path)
    lib.open()
    wrong = match(1642467, "PRS 01", None, ["Azione"])
    for m in movies:                       # come le versioni vecchie: abbinamento sbagliato salvato
        m.local, m.match = False, wrong
    lib.save(movies)
    movies = scan_folder(tmp_path)         # di nuovo, con la versione nuova
    loaded, _stale = lib.load_into(movies)
    assert loaded == [] and all(m.match is None and m.local for m in movies)
    assert all(m.short_group() == "Looney Tunes e Merrie Melodies" for m in movies)
    lib.save(movies)
    rows = sqlite3.connect(tmp_path / ".reorderfilm" / "collezione.db").execute("SELECT count(*) FROM film").fetchone()[0]
    lib.close()
    assert rows == 0                       # le voci sbagliate sono sparite


# ------------------------------------------------ 4.24: ricerche fallite riprovate, ultimi nomi
def test_le_ricerche_fallite_con_regole_vecchie_si_riprovano(monkeypatch):
    import time
    from reorder_film.tmdb import SEARCH_RULES, MovieMatch, TMDbClient, _norm
    c = TMDbClient("chiave-finta")
    key = f"{_norm('Greystoke')}|"
    c._cache[key] = {"t": time.time(), "v": None}                        # fallita con le regole di prima
    found = MovieMatch(5, "Greystoke - La leggenda di Tarzan", "Greystoke", 1984, None, [], None, "", 6.8)
    calls = []
    monkeypatch.setattr(c, "search", lambda title, year=None: calls.append(title) or [found])
    assert c.best_match("Greystoke", None).tmdb_id == 5 and calls        # si riprova
    assert c._cache[key]["rv"] == SEARCH_RULES
    c._cache[key] = {"t": time.time(), "v": None, "rv": SEARCH_RULES}    # fallita con quelle attuali
    calls.clear()
    assert c.best_match("Greystoke", None) is None and not calls         # non si ripete
    assert c.cached_match("Mai cercato", None) == (False, None)


def test_ultimi_nomi_difficili():
    from reorder_film.parser import loose_fallbacks, parse_filename, title_fallbacks
    p = parse_filename("L.Evocazione.The.Conjuring.2013.BRrip 720p.H264.Ita Ac3 5.1[MTX Group]mutu_1980")
    assert (p.title, p.year) == ("L Evocazione The Conjuring", 2013)     # l'anno prima delle sigle
    assert parse_filename("Blade Runner 2049 (2017)").year == 2017
    assert loose_fallbacks("Melissa P 100 colpi di spazzola") == ["Melissa P"]
    assert loose_fallbacks("Vendetta del Mostro della Palude") == []    # niente tagli a caso
    assert "Pagemaster" in title_fallbacks("Page Master")
    assert "Grano Rosso Sangue genesis" in title_fallbacks("Grano Rosso Sangue-genesis", 2011)


# ------------------------------------------------ 4.25: chiave TMDb facile
def test_riconosce_la_chiave_copiata():
    from reorder_film.tmdb import find_api_key
    key = "0123456789abcdef0123456789abcdef"
    assert find_api_key(key) == key
    assert find_api_key(f"  Chiave API   {key.upper()}  ") == key                 # anche con spazi e maiuscole
    token = "eyJhbGciOiJIUzI1NiJ9." + "a" * 120 + ".sig_" + "b" * 30
    assert find_api_key(f"Token di accesso in lettura\n{token}") == token        # il token lungo vince
    assert find_api_key("Reorder Film") is None and find_api_key("") is None
    assert find_api_key("x" * 6000) is None                                     # niente testi enormi


def test_la_guidata_prende_la_chiave_dagli_appunti(qt_app, monkeypatch):
    from PySide6.QtGui import QGuiApplication
    from reorder_film.config import Settings
    from reorder_film.gui import welcome
    monkeypatch.setattr(Settings, "save", lambda self: None)
    w = welcome.WelcomeWizard(Settings(api_key="", last_folder=""))
    checked = []
    monkeypatch.setattr(w, "_verify_key", lambda: checked.append(w.key_edit.text()))
    w.show()
    w.go(1)
    w._copy(welcome.FORM_TEXTS[0][1], w.copy_buttons[0])                         # «Copia» del modulo
    qt_app.processEvents()
    assert w.copy_buttons[0].text() == "✓ Copiato" and checked == []            # non è una chiave
    QGuiApplication.clipboard().setText("la mia chiave: 0123456789abcdef0123456789abcdef")
    w._clipboard_changed()
    assert w.key_edit.text() == "0123456789abcdef0123456789abcdef" and checked   # trovata e verificata
    w.close()


def test_la_guida_pdf_c_e_e_si_trova(qt_app):
    from PySide6.QtPdf import QPdfDocument
    from reorder_film.gui.welcome import GUIDE_NAME, guide_path
    path = guide_path()
    assert path is not None and path.name == GUIDE_NAME
    doc = QPdfDocument()
    doc.load(str(path))
    assert doc.pageCount() >= 6                                                  # copertina, passi, app


def test_il_numero_10_non_esce_dal_suo_spazio():
    from reorder_film.gui import theme
    from reorder_film.gui.widgets import rank_path
    font = theme.display_font(150)
    one = rank_path("9", font, 96, 300, 92).boundingRect()
    ten = rank_path("10", font, 96, 300, 92).boundingRect()
    assert ten.left() >= 96 - 92 - 1 and abs(ten.right() - 96) < 3        # stretto nello spazio, a destra
    assert abs(ten.height() - one.height()) < 3                             # alto come gli altri


# ------------------------------------------------ 4.26: catalogo di tutti i dischi
def test_catalogo_di_due_dischi(tmp_path):
    import time
    from reorder_film.catalog import Catalog
    from reorder_film.organizer import plan, scan_folder
    disk_a, disk_b = tmp_path / "A", tmp_path / "B"
    make_files(disk_a / "Film", ["Matrix (1999).mkv", "Up (2009).mkv"])
    make_files(disk_b / "Film", ["Alien (1979).mkv"])
    a = scan_folder(disk_a)
    a[0].match = match(603, "Matrix", 1999, ["Fantascienza"])
    a[0].match.fetched = time.time()
    cat = Catalog(tmp_path / "catalogo")
    n = cat.update_disk("disco-a", disk_a, a, lists={"Preferiti": ["tmdb:603"]},
                        progress={"tmdb:603": (60_000, 8_000_000, time.time(), False)}, label="FILM 1")
    assert n == 2 and cat.disks()[0]["label"] == "FILM 1"
    others = cat.load_others(exclude="disco-b")             # si lavora sul disco B
    titles = {m.display_title(): m for m in others}
    assert set(titles) == {"Matrix", "Up"}
    matrix = titles["Matrix"]
    assert matrix.elsewhere == "FILM 1" and matrix.match.tmdb_id == 603 and not matrix.selected
    assert matrix.known_size >= 0 and matrix.path == disk_a / "Film" / "Matrix (1999).mkv"
    assert not titles["Up"].needs_review                    # si sistema dal suo disco, non da qui
    plan(others, disk_b, rename=True, organize=True, unmatched_folder=True)
    assert all(m.target is None for m in others)            # mai spostati dall'altro disco
    lists, progress = cat.user_data(exclude="disco-b")
    assert lists["Preferiti"] == ["tmdb:603"] and progress["tmdb:603"][0] == 60_000
    assert cat.load_others(exclude="disco-a") == []         # il disco aperto non si ripete
    # dopo 6 mesi i dati TMDb vanno via, il film resta (con il suo titolo letto dal nome)
    cat._run(lambda c: c.execute("UPDATE tmdb SET fetched = 0"))
    assert cat.purge_expired() == 1
    again = {m.display_title() for m in cat.load_others(exclude="disco-b")}
    assert "Matrix" in again
    cat.close()


def test_film_di_un_disco_scollegato_nella_finestra(window, monkeypatch, tmp_path):
    from reorder_film.catalog import Catalog
    from reorder_film.organizer import MovieFile
    from reorder_film.parser import parse_filename
    cat = Catalog(tmp_path / "catalogo")
    far = MovieFile(tmp_path / "NONCE" / "Film" / "Heat (1995).mkv", parse_filename("Heat (1995)"))
    far.match = match(949, "Heat - La sfida", 1995, ["Crime"])
    cat.update_disk("disco-lontano", tmp_path / "NONCE", [far], label="FILM 2")
    window.catalog = cat
    before = len(window.model.movies)
    window._merge_catalog()
    heat = next(m for m in window.model.movies if m.elsewhere)
    assert len(window.model.movies) == before + 1 and heat.elsewhere == "FILM 2"
    window._set_mode("organize", save=False)
    assert all(not window.model.movies[window.proxy.mapToSource(window.proxy.index(r, 0)).row()].elsewhere
               for r in range(window.proxy.rowCount()))      # in Riorganizza non c'è
    window._set_mode("cinema", save=False)
    shown = []
    monkeypatch.setattr("reorder_film.gui.window_actions.QMessageBox.information",
                        lambda *a, **k: shown.append(a[2]))
    window.play(heat)
    assert shown and "FILM 2" in shown[0]                     # «collega il disco»
    window._show_detail(heat)
    cat.close()


# ------------------------------------------------ 4.27: Cineportale come la modalità TV
def test_vetrina_come_in_tv(window, monkeypatch):
    film = next(m for m in window.model.movies if m.kind == "film" and m.match)
    film.match.backdrop_path, film.match.overview = "/bd.jpg", "Trama."
    hero = window.home.hero
    hero.set_movies([film])
    monkeypatch.setattr(window, "_resume_for", lambda m: 2_712_000)
    monkeypatch.setattr(window, "progress_fraction", lambda m: 0.4)
    hero.resize(1400, 390)
    hero.grab()
    assert "Riprendi da 45:12" in hero.play_btn.text()          # come in modalità TV
    played = []
    monkeypatch.setattr(window, "play", played.append)
    hero.play_btn.click()
    assert played == [film]


# ------------------------------------------------ 4.28: «Copia su…»
def test_copia_su_chiavetta(tmp_path, monkeypatch):
    from pathlib import Path
    from reorder_film import transfer
    from reorder_film.organizer import scan_folder
    src, dest = tmp_path / "HDD", tmp_path / "CHIAVETTA"
    make_files(src / "Film" / "Azione", ["Heat (1995).mkv", "Heat (1995).ita.srt"])
    make_files(src / "Film" / "Dramma", ["Big (1988).mkv"])
    (src / "Film" / "Azione" / "Heat (1995).mkv").write_bytes(b"x" * 3000)
    (src / "Film" / "Dramma" / "Big (1988).mkv").write_bytes(b"y" * 9000)
    movies = scan_folder(src)
    dest.mkdir()
    plan = transfer.plan_copy(movies, src, dest, keep_folders=True)
    names = sorted(str(i.dst.relative_to(dest)) for i in plan.items)
    assert names == [str(Path("Film/Azione/Heat (1995).ita.srt")), str(Path("Film/Azione/Heat (1995).mkv")),
                     str(Path("Film/Dramma/Big (1988).mkv"))]               # stessa struttura, con i sottotitoli
    seen = []
    result = transfer.copy_files(plan, lambda d, t, i: seen.append((d, t)))
    assert len(result.copied) == 3 and not result.failed and seen[-1][0] == seen[-1][1]
    assert (dest / "Film" / "Dramma" / "Big (1988).mkv").read_bytes() == b"y" * 9000
    assert (src / "Film" / "Dramma" / "Big (1988).mkv").exists()          # l'originale resta
    again = transfer.plan_copy(movies, src, dest, keep_folders=True)
    assert all(i.skip for i in again.items) and not again.to_copy         # già tutto lì
    # chiavetta FAT32: i file oltre il limite non ci stanno
    monkeypatch.setattr(transfer, "filesystem_of", lambda p: "FAT32")
    monkeypatch.setattr(transfer, "FAT32_LIMIT", 5000)
    fat = transfer.plan_copy(movies, src, tmp_path / "ALTRA")
    assert [i.src.name for i in fat.too_big] == ["Big (1988).mkv"] and len(fat.to_copy) == 2
    # copia fermata: nessun file a metà
    stop = transfer.plan_copy(movies, src, tmp_path / "STOP")
    res = transfer.copy_files(stop, should_stop=lambda: True)
    assert res.stopped and not list((tmp_path / "STOP").rglob("*.part"))


def test_copia_scrive_l_archivio_sulla_destinazione(tmp_path, qt_app):
    import sqlite3
    from reorder_film import transfer
    from reorder_film.gui.transfer_dialog import TransferDialog, _CopyWorker
    from reorder_film.organizer import scan_folder
    src, dest = tmp_path / "HDD", tmp_path / "USB"
    make_files(src / "Film", ["Heat (1995).mkv"])
    movies = scan_folder(src)
    movies[0].match = match(949, "Heat - La sfida", 1995, ["Crime"])
    dest.mkdir()
    dlg = TransferDialog(movies, src, [], selected=movies)
    dlg.dest = dest
    dlg._refresh()
    assert dlg.go_btn.isEnabled() and "Da copiare: 1 file" in dlg.check.text()
    worker = _CopyWorker(transfer.plan_copy(movies, src, dest), movies, dest, [], archive=True)
    got = []
    worker.finished_with.connect(lambda r, n: got.append((r, n)))
    worker.run()
    result, archived = got[0]
    assert len(result.copied) == 1 and archived == 1
    rows = sqlite3.connect(dest / ".reorderfilm" / "collezione.db").execute("SELECT path, tmdb_id FROM film").fetchall()
    assert rows == [("Heat (1995).mkv", 949)]                            # nella cartella principale
    dlg.close()


# ------------------------------------------------ 4.29: anteprima del «Ciak, si gira!»
def test_anteprima_prima_del_ciak(tmp_path, qt_app):
    from PySide6.QtCore import Qt
    from reorder_film.gui.apply_preview import ApplyPreview, describe_change
    from reorder_film.organizer import pending_changes, plan, scan_folder
    make_files(tmp_path, ["heat.1995.1080p.mkv", "Matrix (1999).mkv", "zzz sconosciuto.avi"])
    movies = scan_folder(tmp_path)
    by = {m.path.name: m for m in movies}
    by["heat.1995.1080p.mkv"].match = match(949, "Heat - La sfida", 1995, ["Crime"])
    by["Matrix (1999).mkv"].match = match(603, "Matrix", 1999, ["Fantascienza"])
    by["zzz sconosciuto.avi"].status = "Non trovato"
    plan(movies, tmp_path, rename=True, organize=True, unmatched_folder=True)
    changes = pending_changes(movies)
    kinds = {m.path.name: describe_change(m) for m in changes}
    assert kinds["heat.1995.1080p.mkv"] >= {"rename", "move"}
    assert "review" in kinds["zzz sconosciuto.avi"]                     # va in «Da verificare»
    dlg = ApplyPreview(changes, [], tmp_path)
    assert "(3)" in dlg.go.text()
    dlg._set_filter("review")
    visible = [i.text(1) for i, _m, _k in dlg.rows if not i.isHidden()]
    assert len(visible) == 1
    dlg._set_filter("all")
    dlg.search.setText("heat")
    assert [i.text(1) for i, _m, _k in dlg.rows if not i.isHidden()][0].startswith("Heat")
    row = next(i for i, m, _k in dlg.rows if m is by["Matrix (1999).mkv"])
    row.setCheckState(0, Qt.CheckState.Unchecked)                       # «questo no»
    assert dlg.excluded_movies() == [by["Matrix (1999).mkv"]] and "(2)" in dlg.go.text()
    dlg.close()


def test_annullare_l_anteprima_non_tocca_niente(window, monkeypatch):
    from reorder_film.gui import window_analysis
    monkeypatch.setattr(window_analysis.ApplyPreview, "exec", lambda self: 0)
    started = []
    monkeypatch.setattr(window_analysis, "start_thread", started.append)
    window._replan()
    window.apply()
    assert started == [] and window.worker is None


# ------------------------------------------------ 4.30: Riorganizza più ordinata
def test_riorganizza_filtri_ordine_e_opzioni(window):
    window._set_mode("organize", save=False)
    window._replan()
    visible = lambda: [window._movie_at(window.proxy.index(r, 0)) for r in range(window.proxy.rowCount())]  # noqa: E731
    rows = visible()
    order = [0 if m.needs_review else (1 if m.target and str(m.target) != str(m.path) else 2) for m in rows]
    assert order == sorted(order)                                  # prima i da verificare, in fondo gli «in ordine»
    assert window.org_chips["all"].isChecked() and "Tutti" in window.org_chips["all"].text()
    window.org_chips["inorder"].click()
    assert all(not m.needs_review and not (m.target and str(m.target) != str(m.path)) for m in visible())
    assert window.org_chips["inorder"].isChecked() and not window.org_chips["all"].isChecked()
    window.org_chips["all"].click()
    assert window.tonight_btn.isHidden() and window.my_lists_btn.isHidden()
    chip = window.opt_chips["Per genere"]
    chip.click()                                                   # interruttore → casella
    assert window.opt_organize.isChecked() == chip.isChecked()
    assert not window.opt_chips["Saghe"].isEnabled() or window.opt_organize.isChecked()
    chip.click()
    window._set_mode("cinema", save=False)
    assert not window.tonight_btn.isHidden() and window.proxy.sort_mode != "organize"


# ------------------------------------------------ 4.31: pulizia, avviso prima del Ciak, salute del disco
def test_pulizia_trova_solo_i_file_inutili(tmp_path):
    from reorder_film.cleanup import empty_dirs, find_junk
    film = tmp_path / "Film"
    make_files(film / "Azione", ["Heat (1995).mkv", "Heat (1995).ita.srt", "Heat (1995).nfo", "LEGGIMI.txt",
                                 "sito.url", "Thumbs.db", "Heat.sample.mkv", "cover.jpg", "setup.exe"])
    (film / "Vuota" / "Dentro").mkdir(parents=True)
    (tmp_path / "Programmi").mkdir()
    make_files(tmp_path / "Programmi", ["leggimi.txt"])            # fuori dalla collezione: non si tocca
    plan = find_junk(tmp_path)
    names = {k: sorted(p.name for p in v) for k, v in plan.files.items() if v}
    assert names["notes"] == ["LEGGIMI.txt", "sito.url"]
    assert names["system"] == ["Thumbs.db"] and names["samples"] == ["Heat.sample.mkv"]
    assert names["images"] == ["cover.jpg"] and names["programs"] == ["setup.exe"]
    assert "nfo" not in names                                       # .nfo con il nome del film: resta
    all_files = [p.name for v in plan.files.values() for p in v]
    assert "Heat (1995).mkv" not in all_files and "Heat (1995).ita.srt" not in all_files
    assert "leggimi.txt" not in all_files
    assert {p.name for p in plan.empty_dirs} == {"Vuota", "Dentro"}
    make_files(film / "Solo note", ["info.txt"])
    again = find_junk(tmp_path)
    assert "Solo note" in {p.name for p in empty_dirs(tmp_path, again, {"notes"})}   # vuota dopo la pulizia


def test_avviso_cercali_prima(tmp_path, qt_app):
    from reorder_film.gui.apply_preview import ApplyPreview
    from reorder_film.organizer import pending_changes, plan, scan_folder
    make_files(tmp_path, ["zzz sconosciuto.avi"])
    movies = scan_folder(tmp_path)
    movies[0].status = "Non trovato"
    plan(movies, tmp_path, rename=True, organize=True, unmatched_folder=True)
    dlg = ApplyPreview(pending_changes(movies), [], tmp_path)
    banner = dlg.findChild(QtWidgets.QFrame, "reviewBanner")
    assert banner is not None
    banner.findChild(QtWidgets.QPushButton).click()
    assert dlg.result() == ApplyPreview.SEARCH_FIRST


def test_salute_del_disco():
    from reorder_film.diskhealth import from_data
    h = from_data({"Name": "JMicron Tech", "Bus": "USB", "Health": "Healthy", "Media": "Unspecified", "Size": 5})
    assert (h.label, h.level, h.kind) == ("Buona", "good", "USB")
    h.free, h.total = 1, 100                                         # spazio quasi finito: attenzione
    assert h.level == "warn"
    bad = from_data({"Name": "X", "Health": "Unhealthy", "Temp": 51, "Hours": 12000})
    assert bad.level == "bad" and bad.temperature == 51 and bad.hours == 12000


def test_file_in_uso_si_riprova(monkeypatch):
    from reorder_film import trash
    calls = []

    def busy_then_ok(paths):
        calls.append(1)
        if len(calls) < 3:
            raise trash.FileInUseError(trash.IN_USE_HINT)
    monkeypatch.setattr(trash, "_send", busy_then_ok)
    trash.send_to_trash([], wait=0)
    assert len(calls) == 3                                           # al terzo tentativo è libero
    calls.clear()
    monkeypatch.setattr(trash, "_send", lambda paths: (calls.append(1), (_ for _ in ()).throw(
        trash.FileInUseError(trash.IN_USE_HINT)))[1])
    with pytest.raises(trash.FileInUseError) as err:
        trash.send_to_trash([], retries=2, wait=0)
    assert len(calls) == 3 and "altro programma" in str(err.value)


def test_copia_nella_cartella_principale(tmp_path):
    from reorder_film import transfer
    from reorder_film.organizer import scan_folder
    src = tmp_path / "HDD"
    make_files(src / "Film" / "Azione", ["Heat (1995).mkv", "Heat (1995).ita.srt"])
    make_files(src / "Film" / "Crime", ["Heat (1995).mkv"])            # un'altra copia, stesso nome
    plan = transfer.plan_copy(scan_folder(src), src, tmp_path / "USB")
    names = sorted(i.dst.name for i in plan.items)
    assert names == ["Heat (1995) [2].mkv", "Heat (1995).ita.srt", "Heat (1995).mkv"]
    assert all(i.dst.parent == tmp_path / "USB" for i in plan.items)    # niente cartelle


def test_finestra_copia_scegli_i_titoli(tmp_path, qt_app):
    from reorder_film.gui.transfer_dialog import TransferDialog
    from reorder_film.organizer import scan_folder
    make_files(tmp_path, ["Heat (1995).mkv", "Matrix (1999).mkv", "Up (2009).mkv"])
    movies = scan_folder(tmp_path)
    matrix = next(m for m in movies if m.path.stem.startswith("Matrix"))
    dlg = TransferDialog(movies, tmp_path, [], selected=[matrix])
    assert [m.display_title() for m in dlg.chosen_titles()] == ["Matrix"]
    assert dlg.items[0][1] is matrix                                    # i già scelti in cima
    dlg.search.setText("up")
    visible = [m.display_title() for item, m in dlg.items if not item.isHidden()]
    assert visible == ["Up"]
    dlg._check_visible(True)                                            # «Tutti i visibili»
    assert {m.display_title() for m in dlg.chosen_titles()} == {"Matrix", "Up"}
    heat_item = next(item for item, m in dlg.items if m.display_title() == "Heat")
    dlg._click_row(heat_item)                                           # un clic sulla riga
    assert len(dlg.chosen_titles()) == 3
    dlg._click_row(heat_item)
    assert len(dlg.chosen_titles()) == 2 and "<b>2</b> titoli" in dlg.total.text()
    dlg.close()


def test_tema_chiaro_rovescia_i_colori_scuri():
    from reorder_film.gui import theme
    light = theme._light(theme._sheet(theme._LIGHT))
    assert theme._LIGHT["BG"] in light and theme._DARK["BG"] not in light
    for dark in theme._LIGHT_SWAPS:
        assert dark not in light                                        # nessun velo bianco o grigio scuro
    assert "#121219" in theme.NIGHT_STYLESHEET                          # il lettore resta al buio
    assert theme.NIGHT.TEXT == theme._DARK["TEXT"]


def test_stile_dei_sottotitoli(qt_app):
    from reorder_film.gui.player import SubtitleOverlay
    from PySide6.QtWidgets import QWidget
    owner = QWidget()
    ov = SubtitleOverlay(owner)
    ov.set_style({"size": "large", "color": "yellow", "box": True, "ignoto": 1})
    assert ov.style == {"size": "large", "color": "yellow", "box": True}
    ov.resize(800, 450)
    ov.set_text("Prima riga\nseconda riga")
    ov.grab()                                                           # si disegna senza errori
    owner.deleteLater()


def test_anteprima_della_barra(qt_app):
    from PySide6.QtCore import QPoint
    from PySide6.QtGui import QImage
    from PySide6.QtWidgets import QWidget
    from reorder_film.gui.seek_preview import PreviewPopup
    owner = QWidget()
    pop = PreviewPopup(owner)
    pop.show_at(QPoint(400, 600), "1:02:03")
    img = QImage(240, 100, QImage.Format.Format_RGB32)
    img.fill(0x334455)
    pop.set_image(img)
    assert pop.height() == 140 and pop.text == "1:02:03"
    pop.grab()
    pop.hide()
    owner.deleteLater()


def test_impostazioni_a_sezioni(qt_app):
    from reorder_film.config import Settings
    from reorder_film.gui.settings_dialog import SettingsDialog
    st = Settings(api_key="abcdef0123456789abcdef0123456789")
    dlg = SettingsDialog(st)
    assert dlg.stack.count() == 6 and dlg.page_title.text() == "GENERALE"
    assert not dlg.key_box.isVisibleTo(dlg) and "····6789" in dlg.key_state.text()   # chiave già collegata
    chiaro = next(b for b in dlg.theme_group.buttons() if b.property("value") == "chiaro")
    chiaro.click()
    assert dlg.restart_note.isVisibleTo(dlg)                            # vale dal prossimo avvio
    next(b for b in dlg.sub_color_group.buttons() if b.property("value") == "yellow").click()
    dlg.sub_box.click()
    assert dlg.sub_preview.style == {"size": "medium", "color": "yellow", "box": True}
    dlg._verify()                                                       # chiave invariata: niente internet
    assert dlg.result() == dlg.DialogCode.Accepted
    assert st.extra["tema"] == "chiaro" and st.extra["sottotitoli"]["color"] == "yellow"
    empty = SettingsDialog(Settings(api_key=""))
    assert empty.page_title.text() == "CHIAVE TMDB" and empty.key_box.isVisibleTo(empty)
    empty._verify()
    assert "Inserisci" in empty.status.text()


def test_chiave_da_file_di_testo(tmp_path, qt_app, monkeypatch):
    from PySide6.QtWidgets import QFileDialog
    from reorder_film.gui.welcome import key_from_file
    good = tmp_path / "chiave.txt"
    good.write_text("Chiave TMDb per Reorder Film (personale)\n0123456789ABCDEF0123456789abcdef\n\nCome usarla…\n",
                    encoding="utf-8")
    bad = tmp_path / "altro.txt"
    bad.write_text("niente qui", encoding="utf-8")
    pick = {"path": str(good)}
    monkeypatch.setattr(QFileDialog, "getOpenFileName", lambda *a, **k: (pick["path"], ""))
    assert key_from_file() == "0123456789abcdef0123456789abcdef"
    pick["path"] = str(bad)
    assert key_from_file() == ""
    pick["path"] = ""
    assert key_from_file() is None                                     # annullato


def test_aggiornamenti_dalla_repo_dell_app():
    from reorder_film import updater
    assert updater.update_repo({}) == "Riki420/reorder-film"


def test_colori_dal_film(qt_app):
    from PySide6.QtGui import QColor, QPixmap
    from PySide6.QtWidgets import QWidget
    from reorder_film.gui.ambient import Ambient, AmbientBackground, ambient_color
    from reorder_film.gui.hero import HomeHero
    from reorder_film.gui.widgets import FilmStripHeader
    amb = Ambient()
    bg = AmbientBackground(amb)
    header = FilmStripHeader()
    header.set_ambient(amb)
    amb.set_target(QColor("#b03030"), animate=False)                     # rosso, come Alien
    assert amb.strength == 1.0 and amb.color.red() > amb.color.green()
    bg.resize(600, 400)
    bg.grab()
    header.resize(600, 64)
    header.grab()                                                       # si disegnano senza errori
    amb.set_target(None, animate=False)                                 # fuori dalla Home: si spegne
    assert amb.strength == 0.0
    amb.set_enabled(False)
    amb.set_target(QColor("#30b030"), animate=False)                    # spento nelle Impostazioni
    assert amb.strength == 0.0
    assert ambient_color(QColor("#20a040")).green() > ambient_color(QColor("#20a040")).red()

    # la vetrina manda il colore del film solo mentre si vede
    pm = QPixmap(160, 90)
    pm.fill(QColor("#2a8a3a"))
    host = QWidget()
    hero = HomeHero(lambda _m: pm, host)
    got = []
    hero.tint_changed.connect(got.append)
    m = type("M", (), {"display_title": lambda self: "Jaws", "match": None, "series_rep": None})()
    hero.set_movies([m])
    host.show()
    assert got and got[-1] is not None and got[-1].green() > got[-1].red()
    host.hide()
    assert got[-1] is None
    host.deleteLater()


def test_interruttore_colori_dal_film(qt_app):
    from reorder_film.config import Settings
    from reorder_film.gui.settings_dialog import SettingsDialog
    st = Settings(api_key="abcdef0123456789abcdef0123456789")
    dlg = SettingsDialog(st)
    assert dlg.ambient_colors.isChecked()                               # acceso di base
    dlg.ambient_colors.click()
    dlg._verify()
    assert st.extra["colori_dal_film"] is False


# ------------------------------------------------ 4.38: la scheda Corti
def _short(tmdb_id, title, year, studio, minutes=7):
    m = match(tmdb_id, title, year, ["Animazione", "Commedia"])
    m.runtime, m.studio = minutes, studio
    return m


def test_di_chi_e_un_corto():
    from reorder_film.tmdb import LOONEY, OTHER_SHORTS, MovieMatch, short_studio
    assert short_studio(["Warner Bros. Cartoons"], True, 1950) == LOONEY
    assert short_studio(["Warner Bros. Pictures"], True, 1955) == LOONEY
    assert short_studio(["Warner Bros. Pictures"], True, 2010) == OTHER_SHORTS       # non è un corto classico
    assert short_studio(["Warner Bros. Pictures"], False, 1950) == OTHER_SHORTS      # non è un cartone
    assert short_studio(["Walt Disney Pictures", "Pixar"], True, 2015) == "Corti Pixar"
    assert short_studio(["Walt Disney Productions"], True, 1942) == "Corti Disney"
    info = TMDbClient._extra_info({"runtime": 8, "release_date": "1950-12-16", "genres": [{"id": 16}],
                                   "production_companies": [{"name": "Warner Bros. Cartoons"}]})
    m = MovieMatch(1, "Il coniglio di Siviglia", "Rabbit of Seville", 1950, "Animazione", ["Animazione"], None, "", 8.0)
    assert not m.is_short                                   # finché la durata non si sa è un film
    TMDbClient._apply_extra(m, info)
    assert m.is_short and m.studio == LOONEY and m.complete
    TMDbClient._apply_extra(m, {**info, "rt": 91})
    assert not m.is_short and m.studio == ""


def test_i_corti_hanno_genere_e_cartella(tmp_path):
    from reorder_film.organizer import plan
    from reorder_film.videoinfo import VideoInfo
    make_files(tmp_path, ["a.mkv", "b.mkv", "c.mkv"])
    a, b, c = scan_folder(tmp_path)
    a.match = _short(1, "Il giardino di Paperino", 1942, "Corti Disney")
    b.match = match(2, "Alien", 1979, ["Horror"])
    c.match = _short(3, "Primos", 2010, "Altri corti", 3)
    c.video = VideoInfo(duration_ms=95 * 60_000)            # un film vero abbinato per sbaglio a un corto
    assert [m.content for m in (a, b, c)] == ["short", "film", "film"]
    assert a.genres() == ["Corti", "Corti Disney"] and c.genre() == "Animazione"
    plan([a, b, c], tmp_path, rename=True, organize=True, unmatched_folder=True)
    assert a.target == tmp_path / "Film" / "Corti" / "Corti Disney" / "Il giardino di Paperino (1942).mkv"
    a.manual_genre, b.manual_genre = "Commedia", "Corti"    # la scelta a mano vince, nei due sensi
    assert not a.is_short and b.is_short and b.genres() == ["Corti", "Altri corti"]


def test_corto_cercato_con_il_giorno_di_uscita(monkeypatch):
    c = TMDbClient("chiave-finta")
    c._genres = {16: "Animazione"}
    items = {"Orme nella sabbia": [], "Sandy claws": [
        {"id": 8, "title": "Un documentario", "release_date": "1955-04-02", "genre_ids": [99]},
        {"id": 9, "title": "Attenti al cane", "original_title": "Sandy Claws", "release_date": "1955-04-02",
         "genre_ids": [16]}]}
    calls = []
    monkeypatch.setattr(c, "_get", lambda path, **p: calls.append(p["query"]) or {"results": items.get(p["query"], [])})
    assert c.short_match("Orme nella sabbia", "Sandy claws", (1955, 4, 2), offline=True) == (False, None)
    found, m = c.short_match("Orme nella sabbia", "Sandy claws", (1955, 4, 2))
    assert found and m.tmdb_id == 9                         # titolo italiano diverso, giorno uguale
    n = len(calls)
    assert c.short_match("Orme nella sabbia", "Sandy claws", (1955, 4, 2), offline=True)[1].tmdb_id == 9
    assert len(calls) == n                                  # la seconda volta dalla memoria
    assert c.short_match("Titolo ignoto", "", (1950, 1, 1)) == (True, None)


def _looney_item(tmdb_id, title, original, date="1950-01-01"):
    return {"id": tmdb_id, "title": title, "original_title": original, "release_date": date, "genre_ids": [16]}


def test_raccolta_numerata_corregge_gli_intrusi(tmp_path, qt_app):
    from reorder_film.gui.workers import AnalyzeWorker
    from reorder_film.library import Library
    from reorder_film.tmdb import LOONEY
    good = ["Il Coniglio di Siviglia", "Solo per te", "La fifa", "Eccoli", "Un coniglietto"]
    names = [f"1_{i:02d}_{n.replace(' ', '_')}_H264_ita.mkv" for i, n in enumerate(good, 1)] + [
        "2_01_Tuffi_spericolari_H264_ita.mkv", "2_02_Titolo_ignoto_H264_ita.mkv", "2_03_Il_cavaliere_Bugs_H264.mkv",
        "2_04_Scelto_da_me_H264_ita.mkv", "2.05.Mi.piace.cantare.H264.mkv", "Fur.of.the.flying.BONUS2.H264.mkv",
        "Heat (1995).mkv"]
    make_files(tmp_path, names)
    movies = scan_folder(tmp_path)
    by = {m.path.name[:4]: m for m in movies}
    for i in range(1, 6):
        by[f"1_{i:02d}"].match = _short(i, "ok", 1950, LOONEY)
    for key in ("2_01", "2_02", "2_04", "2.05", "Fur."):     # metà appena sono corti giusti: 5 su 10
        by[key].match = match(900, "Film a caso", 2004, ["Dramma"])
    by["2_03"].match = _short(77, "Il cavaliere sconfitto", 1949, LOONEY)   # corto sì, ma un altro
    by["2_04"].manual_kind = "film"                          # scelto dall'utente: non si tocca
    by["Heat"].match = heat = match(949, "Heat", 1995, ["Crime"])
    lib = Library(tmp_path)
    lib.open()
    lib.save(movies)

    class Client:
        asked = []

        def looney_short(self, title, offline=False):
            self.asked.append(title)
            return {"Tuffi spericolari": _short(57814, "Tuffi spericolati", 1949, LOONEY),
                    "Il cavaliere Bugs": _short(106927, "Riccardo", 1958, LOONEY),
                    "Mi piace cantare": _short(83797, "Nato per cantare", 1936, LOONEY),
                    "Fur of the flying": _short(48741, "Fur of Flying", 2010, "Altri corti", 3)}.get(title)
    w = AnalyzeWorker(Client(), tmp_path, True)
    w._fix_shorts(movies)
    assert sorted(Client.asked) == ["Fur of the flying", "Il cavaliere Bugs", "Mi piace cantare", "Titolo ignoto",
                                    "Tuffi spericolari"]
    assert [by[k].match.tmdb_id for k in ("2_01", "2_03", "2.05", "Fur.")] == [57814, 106927, 83797, 48741]
    assert by["Fur."].short_group() == LOONEY                # anche il bonus del 2010 sta con gli altri
    lost = by["2_02"]                                        # non trovato: niente locandina a caso
    assert lost.match is None and lost.is_short and lost.short_group() == LOONEY
    assert lost.display_title() == "Titolo ignoto" and lost.needs_review
    assert by["2_04"].match.title == "Film a caso" and by["Heat"].match is heat and not by["Heat"].is_short
    lib.save(movies)
    again = scan_folder(tmp_path)
    lib.load_into(again)
    assert next(m for m in again if m.path == lost.path).match is None   # quello sbagliato è sparito dall'archivio
    lib.close()


def test_raccolte_di_studi_diversi_non_si_mescolano(tmp_path):
    from reorder_film.organizer import numbered_shorts
    from reorder_film.tmdb import LOONEY
    make_files(tmp_path, [f"1_{i:02d}_Bugs_H264.mkv" for i in range(1, 7)] + [f"2_{i:02d}_Paperino_H264.mkv" for i in range(1, 4)])
    movies = scan_folder(tmp_path)
    for m in movies:
        m.match = _short(1, "x", 1950, LOONEY if m.path.name[0] == "1" else "Corti Disney")
    [(studio, members)] = numbered_shorts(movies)
    assert studio == LOONEY and all(m.path.name[0] == "1" for m in members) and len(members) == 6
    for m in movies[:4]:
        m.match = match(3, "Un film", 2000, ["Dramma"])
    assert numbered_shorts(movies) == []                     # troppo pochi corti: non è una raccolta


def test_looney_cercati_solo_fra_i_looney(monkeypatch):
    c = TMDbClient("chiave-finta")
    c._genres = {16: "Animazione"}
    pages = {1: [_looney_item(1, "Cercasi padrone", "Often an Orphan"), _looney_item(88766, "La maschera scarlatta", "The Scarlet Pumpernickel")],
             2: [_looney_item(3, "Uno spuntino veloce", "Daffy's Diner"), _looney_item(4, "Altro nome", "Something")]}
    calls = []

    def get(path, **p):
        calls.append(path)
        if path == "/discover/movie":
            return {"total_pages": 2, "results": pages[p["page"]]}
        if path == "/search/movie":
            return {"results": [{"id": 999}, {"id": 4}] if p["query"] == "vecchio doppiaggio" else [{"id": 999}]}
        return {"runtime": 7, "release_date": "1950-01-01", "genres": [{"id": 16}],
                "production_companies": [{"name": "Warner Bros. Cartoons"}]}
    monkeypatch.setattr(c, "_get", get)
    assert c.looney_short("Cerco padrone", offline=True) is None and not calls
    m = c.looney_short("Cerco padrone")
    assert m.tmdb_id == 1 and m.is_short and m.complete
    assert c.looney_short("Un maritozzo scarlatto").tmdb_id == 88766      # titolo del doppiaggio
    assert c.looney_short("Un vecchio doppiaggio").tmdb_id == 4           # titolo alternativo su TMDb
    assert c.looney_short("Uno strano caso") is None                      # somiglia poco: niente a caso
    assert calls.count("/discover/movie") == 2
    d = TMDbClient("chiave-finta")                                        # la volta dopo, dal disco
    d._genres = c._genres
    assert len(d.looney_index(offline=True)) == 4


def test_righe_dei_corti():
    from pathlib import Path
    from reorder_film.gui.hero import hero_picks
    from reorder_film.gui.home import build_sections
    from reorder_film.organizer import MovieFile
    from reorder_film.parser import ParsedName
    from reorder_film.tmdb import LOONEY
    films = []
    for i, (title, year, mt) in enumerate([
            ("Alien", 1979, match(1, "Alien", 1979, ["Horror"])),
            ("Siviglia", 1950, _short(2, "Siviglia", 1950, LOONEY)), ("Opera", 1957, _short(3, "Opera", 1957, LOONEY)),
            ("Paperino", 1942, _short(4, "Paperino", 1942, "Corti Disney")), ("Primo", 2001, _short(5, "Primo", 2001, "Altri corti"))]):
        m = MovieFile(path=Path(f"{i}.mkv"), parsed=ParsedName(title=title, year=year, part=None), match=mt)
        m.match.backdrop_path, m.match.overview = "/b.jpg", "trama"
        films.append(m)
    home = {s.title: s for s in build_sections(films)}
    assert home["Corti"].total == 4 and home["Corti"].see_all == {"content": "short"}
    assert home["Aggiunti di recente"].rows == [0] and "Anni 1950" not in home
    rows = build_sections(films, "short")
    assert [(s.title, s.total) for s in rows] == [(LOONEY, 2), ("Corti Disney", 1), ("Altri corti", 1)]
    assert rows[0].rows == [1, 2]                            # dal più vecchio
    assert [s.title for s in build_sections(films, "film")] == ["Aggiunti di recente", "Anni 1970"]
    assert hero_picks(films) == [films[0]] and films[0] not in hero_picks(films, "short")


def test_catalogo_converte_i_corti_di_prima(tmp_path):
    from reorder_film.catalog import _deserialize
    old = {"rel": "LT_02_11_1946_La_minaccia_del_topo_Mouse.avi", "kind": "episode", "local": True,
           "parsed": {"title": "Looney Tunes e Merrie Melodies", "year": None, "part": None},
           "episode": {"series": "Looney Tunes e Merrie Melodies", "year": None, "season": 1946, "episodes": [1]},
           "episode_title": "La minaccia del topo  (Looney Tunes)", "short_date": [1946, 11, 2]}
    m = _deserialize(old, tmp_path, "Disco", {})
    assert m.is_short and m.display_title() == "La minaccia del topo" and m.display_year() == 1946


def test_scheda_corti_nella_finestra(tmp_path, qt_app):
    from reorder_film.gui.main_window import MainWindow
    from reorder_film.tmdb import LOONEY
    make_files(tmp_path, ["Alien (1979).mkv", "Siviglia (1950).mkv"])
    movies = scan_folder(tmp_path)
    alien, siv = sorted(movies, key=lambda m: m.path.name)
    alien.match = match(1, "Alien", 1979, ["Horror"])
    win = MainWindow()
    win._on_scanned(movies)
    win._refresh_genres()
    assert win.nav_btns["short"].isHidden()                  # nessun corto: la scheda non c'è
    siv.match = _short(2, "Siviglia", 1950, LOONEY)
    win._refresh_genres()
    assert not win.nav_btns["short"].isHidden()
    win._nav("short")
    assert win.nav_btns["short"].isChecked() and win._view_mode() == "home"
    win._see_all({"content": "short", "genre": LOONEY})      # «Vedi tutti» della raccolta
    assert win.proxy.rowCount() == 1 and win.nav_btns["short"].isChecked()
    win._nav("film")                                         # il filtro dei corti non resta acceso
    assert win.proxy.rowCount() == 1 and win.proxy.index(0, 0).data() is not None
    assert win.genre_combo.currentIndex() == 0
    siv.match = None
    win._nav("short")
    win._refresh_genres()
    assert win.nav_btns["home"].isChecked()                  # spariti i corti si torna alla Home
    win.loader.pool.waitForDone(5000)
    win.close()
    win.deleteLater()
    qt_app.processEvents()


def test_cartelle_dei_corti(tmp_path, qt_app):
    """Film\\Corti\\<raccolta>: una volta sistemati i file non si spostano più, e chi viene messo
    a mano nella cartella di una raccolta ne fa parte."""
    from reorder_film.gui.workers import AnalyzeWorker
    from reorder_film.organizer import plan
    from reorder_film.tmdb import LOONEY
    names = [f"1_{i:02d}_Corto_{c}_H264.mkv" for i, c in enumerate("abcdef", 1)] + [
        "Fur.of.the.flying.BONUS2.H264.mkv", "Paperino (1942).mkv", "Luxo (1986).mkv", "Altro (2001).mkv"]
    make_files(tmp_path, names)
    corti = tmp_path / "Film" / "Corti"

    class Client:
        def looney_short(self, title, offline=False):
            return _short(48741, "Fur of Flying", 2010, "Altri corti", 3) if "Fur" in title else None

        def studio_short(self, title, studio):
            return None

    def give(movies):
        for m in movies:
            n = m.path.name
            m.match = (_short(48741, "Fur of Flying", 2010, "Altri corti", 3) if n.startswith("Fur")
                       else _short(1, "Paperino", 1942, "Corti Disney") if "Paperino" in n
                       else _short(2, "Luxo", 1986, "Corti Pixar") if "Luxo" in n
                       else _short(3, "Altro", 2001, "Altri corti") if "Altro" in n
                       else _short(ord(m.parsed.title[-1]), m.parsed.title[-7:], 1950, LOONEY))
        AnalyzeWorker(Client(), tmp_path, True)._fix_shorts(movies)
        plan(movies, tmp_path, rename=True, organize=True, unmatched_folder=True)
        return movies
    first = give(scan_folder(tmp_path))
    where = {m.target.name: m.target.parent for m in first}
    assert where["Fur of Flying (2010).mkv"] == where["Corto a (1950).mkv"] == corti / LOONEY
    assert where["Paperino (1942).mkv"] == corti / "Corti Disney" and where["Luxo (1986).mkv"] == corti / "Corti Pixar"
    assert where["Altro (2001).mkv"] == corti / "Altri corti"
    for m in first:
        m.target.parent.mkdir(parents=True, exist_ok=True)
        m.path.rename(m.target)
    make_files(corti / "Corti Disney", ["Sconosciuto.mkv"])
    second = scan_folder(tmp_path)
    lost = next(m for m in second if m.path.name == "Sconosciuto.mkv")
    give([m for m in second if m is not lost])
    lost.match = match(5, "Film a caso", 2000, ["Dramma"])
    AnalyzeWorker(Client(), tmp_path, True)._fix_shorts(second)
    plan(second, tmp_path, rename=True, organize=True, unmatched_folder=True)
    assert all(m.target == m.path for m in second), [(m.path, m.target) for m in second if m.target != m.path]
    assert lost.match is None and lost.short_group() == "Corti Disney"
