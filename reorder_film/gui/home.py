"""Vista Home "stile Netflix": una riga scorrevole di locandine per ogni categoria."""

from __future__ import annotations

from collections import Counter
from dataclasses import dataclass, field

from PySide6.QtCore import QModelIndex, QSortFilterProxyModel, Qt, Signal
from PySide6.QtWidgets import (
    QAbstractItemView, QFrame, QHBoxLayout, QLabel, QListView, QPushButton, QScrollArea, QVBoxLayout, QWidget,
)

from ..organizer import MovieFile, split_part
from ..tmdb import OTHER_SHORTS
from . import theme
from .hero import HomeHero
from .icons import set_icon
from .widgets import MOVIE_ROLE, PosterDelegate, RankDelegate

ROW_LIMIT = 20  # locandine per riga; le altre con «Vedi tutti»
TOP_N = 10      # «I più votati»: la classifica (solo se ci sono almeno 10 titoli con un voto)


@dataclass
class Section:
    title: str
    rows: list[int]          # righe del modello, già nell'ordine da mostrare
    total: int               # film in tutto nella categoria
    see_all: dict = field(default_factory=dict)  # filtri/ordinamento per «Vedi tutti»
    ranked: bool = False     # «I più votati»: con il numero di classifica


def _film_key(m: MovieFile):
    if m.kind == "episode":  # una scheda per serie
        return ("serie", m.match.tmdb_id) if m.match else ("serie", m.display_title().lower())
    return ("tmdb", m.match.tmdb_id) if m.match else ("file", str(m.path).lower())


def _added(m: MovieFile) -> float:
    """Per una serie conta l'ultimo episodio arrivato."""
    if m.kind == "episode" and m.series_group:
        return max((e.added or 0) for e in m.series_group)
    return m.added or 0


def saga_ids(movies: list[MovieFile]) -> set[int]:
    """Saghe con almeno due film diversi nella collezione."""
    films: dict[int, set[int]] = {}
    for m in movies:
        if m.match and m.match.collection_id:
            films.setdefault(m.match.collection_id, set()).add(m.match.tmdb_id)
    return {cid for cid, ids in films.items() if len(ids) > 1}


def unfinished_series(movies: list[MovieFile], films: list[int], file_watched, skip: set = frozenset()) -> list[int]:
    """Le serie iniziate e non finite (alcuni episodi visti, altri no), dall'ultima guardata.
    Quelle con un episodio a metà sono già in «Continua a guardare»."""
    found = []
    for i in films:
        m = movies[i]
        if not (m.series_rep and m.series_group) or (m.match and m.match.tmdb_id in skip):
            continue
        times = [file_watched(e) for e in m.series_group]
        seen = [t for t in times if t]
        if seen and len(seen) < len(times):
            found.append((max(seen), i))
    return [i for _t, i in sorted(found, reverse=True)]


def unfinished_sagas(movies: list[MovieFile], films: list[int], watched_when) -> list[int]:
    """Per ogni saga iniziata e non finita (fra i film che hai) il prossimo film da vedere,
    in ordine di uscita; le saghe guardate più di recente per prime."""
    sagas: dict[int, list[int]] = {}
    for i in films:
        m = movies[i]
        if m.kind == "film" and m.match and m.match.collection_id:
            sagas.setdefault(m.match.collection_id, []).append(i)
    found = []
    for rows in sagas.values():
        if len(rows) < 2:
            continue
        times = {i: watched_when(movies[i]) for i in rows}
        seen = [t for t in times.values() if t]
        todo = sorted((i for i in rows if not times[i]),
                      key=lambda i: (movies[i].display_year() or 9999, movies[i].display_title().lower()))
        if seen and todo:
            found.append((max(seen), todo[0]))
    return [i for _t, i in sorted(found, reverse=True)]


def short_sections(movies: list[MovieFile], films: list[int]) -> list[Section]:
    """La scheda Corti: una riga per raccolta, dal corto più vecchio al più nuovo."""
    groups: dict[str, list[int]] = {}
    for i in films:
        groups.setdefault(movies[i].short_group(), []).append(i)
    result = []
    for name in sorted(groups, key=lambda g: (g == OTHER_SHORTS, -len(groups[g]), g)):
        rows = sorted(groups[name], key=lambda i: (movies[i].display_year() or 9999,
                                                   movies[i].display_title().lower()))
        result.append(Section(name, rows[:ROW_LIMIT], len(rows), {"content": "short", "genre": name}))
    return result


def build_sections(movies: list[MovieFile], content: str = "", lists: dict[str, list[str]] | None = None,
                   list_key=None, continue_rows: list[int] | None = None,
                   watched_when=None, file_watched=None) -> list[Section]:
    """Le righe della Home: «Aggiunti di recente», le liste personali (♥ Preferiti per
    prima, ognuna dal titolo aggiunto più di recente) e poi un decennio per riga.
    Una locandina per film: niente CD2 né doppioni ripetuti."""
    seen: set = set()
    films: list[int] = []  # una riga del modello per film (la prima: CD1 o il file intero)
    order = sorted(range(len(movies)), key=lambda i: (not movies[i].series_rep, split_part(movies[i]) or 0,
                                                      movies[i].path.name.lower()))
    for i in order:
        m = movies[i]
        if content and m.content != content:
            continue
        key = _film_key(m)
        if key not in seen:
            seen.add(key)
            films.append(i)

    def section(title: str, rows: list[int], see_all: dict, minimum: int = 1) -> Section | None:
        if len(rows) < minimum:
            return None
        return Section(title, rows[:ROW_LIMIT], len(rows), see_all)

    by = movies.__getitem__
    sections: list[Section | None] = []
    # dal lettore integrato: i titoli iniziati e non finiti, per primi
    resume = [i for i in (continue_rows or []) if not content or movies[i].content == content]
    if resume:
        sections.append(Section("Continua a guardare", resume[:ROW_LIMIT], len(resume), {}))
    if content == "short":
        return [s for s in sections + short_sections(movies, films) if s is not None]
    # nella Home i corti hanno una riga sola: decine di titoli da 7 minuti coprirebbero i film
    everything = films
    shorts = sorted((i for i in films if by(i).is_short), key=lambda i: -_added(by(i)))
    films = [i for i in films if not by(i).is_short]
    if file_watched is not None:
        in_resume = {by(i).match.tmdb_id for i in resume if by(i).kind == "episode" and by(i).match}
        sections.append(section("Serie da finire", unfinished_series(movies, films, file_watched, in_resume), {}))
    if watched_when is not None:
        sections.append(section("Saghe da finire", unfinished_sagas(movies, films, watched_when), {}))
    recent = sorted(films, key=lambda i: -_added(by(i)))
    sections.append(section("Aggiunti di recente", recent, {"sort": "added"}))

    voted = [i for i in films if by(i).match and by(i).match.vote]
    if len(voted) >= TOP_N:
        top = sorted(voted, key=lambda i: (-by(i).match.vote, by(i).display_title().lower()))[:TOP_N]
        sections.append(Section("I più votati", top, len(voted), {"sort": "vote"}, ranked=True))

    sections.append(section("Corti", shorts, {"content": "short"}))

    if lists and list_key is not None:
        by_key: dict[str, int] = {}
        for i in everything:
            key = list_key(by(i))
            if key is not None:
                by_key.setdefault(key, i)
        for name, items in lists.items():
            rows = [by_key[k] for k in items if k in by_key]
            label = f"♥ {name}" if name == "Preferiti" else name
            sections.append(section(label, rows, {"status": f"list:{name}"}))

    # I titoli già visti, dall'ultimo guardato
    if watched_when is not None:
        seen = [(t, i) for i in everything if (t := watched_when(by(i)))]
        rows = [i for _t, i in sorted(seen, reverse=True)]
        sections.append(section("Già visti", rows, {"status": "watched"}))

    # Poi un decennio per riga, dal più recente; dentro, dal film più vecchio al più nuovo
    decades = Counter((by(i).display_year() or 0) // 10 * 10 for i in films if by(i).display_year())
    for decade in sorted(decades, reverse=True):
        rows = sorted((i for i in films if (by(i).display_year() or 0) // 10 * 10 == decade),
                      key=lambda i: (by(i).display_year() or 0, by(i).display_title().lower()))
        sections.append(section(f"Anni {decade}", rows, {"period": f"d{decade}"}))
    # I film senza anno non spariscono dalla Home
    unknown = [i for i in films if not by(i).display_year()]
    sections.append(section("Anno sconosciuto", unknown, {"period": "none"}))
    return [s for s in sections if s is not None]


# ------------------------------------------------------------------- vista
class _RowProxy(QSortFilterProxyModel):
    """Solo le righe di una categoria, nell'ordine scelto."""

    def __init__(self, source, rows: list[int], parent=None):
        super().__init__(parent)
        self._rank = {r: n for n, r in enumerate(rows)}
        self.setSourceModel(source)
        self.sort(0)

    def filterAcceptsRow(self, row, _parent) -> bool:  # noqa: N802
        return row in self._rank

    def lessThan(self, left, right) -> bool:  # noqa: N802
        return self._rank.get(left.row(), 0) < self._rank.get(right.row(), 0)


class _Carousel(QListView):
    """Riga orizzontale di locandine. La rotella scorre la pagina; Maiusc+rotella la riga."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setViewMode(QListView.ViewMode.IconMode)
        self.setFlow(QListView.Flow.LeftToRight)
        self.setWrapping(False)
        self.setMovement(QListView.Movement.Static)
        self.setUniformItemSizes(True)
        self.setMouseTracking(True)
        self.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
        self.setHorizontalScrollMode(QAbstractItemView.ScrollMode.ScrollPerPixel)
        self.horizontalScrollBar().setSingleStep(40)
        self.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        # niente barra sotto la riga: si scorre con le frecce sui bordi (o Maiusc + rotella)
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.setFrameShape(QFrame.Shape.NoFrame)
        self.setFixedHeight(PosterDelegate.CARD_H + 16 + 16)
        self.setStyleSheet("QListView { background: transparent; }")
        # frecce sui bordi, come nelle app di streaming: compaiono passando sopra la riga
        self.left_btn = QPushButton("", self, objectName="edgeArrow")
        self.right_btn = QPushButton("", self, objectName="edgeArrow")
        set_icon(self.left_btn, "left", theme.TEXT, size=26)
        set_icon(self.right_btn, "right", theme.TEXT, size=26)
        for b, d in ((self.left_btn, -1), (self.right_btn, 1)):
            b.setCursor(Qt.CursorShape.PointingHandCursor)
            b.setFocusPolicy(Qt.FocusPolicy.NoFocus)
            b.clicked.connect(lambda _c=False, d=d: self.page(d))
            b.hide()
        self.horizontalScrollBar().valueChanged.connect(lambda _v: self._update_arrows())
        self.horizontalScrollBar().rangeChanged.connect(lambda _a, _b: self._update_arrows())
        self._hovered = False

    def _update_arrows(self) -> None:
        bar = self.horizontalScrollBar()
        self.left_btn.setVisible(self._hovered and bar.value() > bar.minimum())
        self.right_btn.setVisible(self._hovered and bar.value() < bar.maximum())

    def enterEvent(self, event) -> None:  # noqa: N802
        self._hovered = True
        self._update_arrows()
        super().enterEvent(event)

    def leaveEvent(self, event) -> None:  # noqa: N802
        self._hovered = False
        self._update_arrows()
        super().leaveEvent(event)

    def resizeEvent(self, event) -> None:  # noqa: N802
        super().resizeEvent(event)
        h = PosterDelegate.POSTER_H
        y = 8 + (h - 96) // 2
        self.left_btn.setGeometry(4, y, 46, 96)
        self.right_btn.setGeometry(self.width() - 50, y, 46, 96)

    def wheelEvent(self, event) -> None:  # noqa: N802
        if event.modifiers() & Qt.KeyboardModifier.ShiftModifier:
            super().wheelEvent(event)
        else:
            event.ignore()  # alla pagina, che scorre in verticale

    def page(self, direction: int) -> None:
        bar = self.horizontalScrollBar()
        bar.setValue(bar.value() + direction * max(self.viewport().width() - 120, 200))


class HomeView(QScrollArea):
    current_changed = Signal(object)    # MovieFile
    activated = Signal(object)          # MovieFile (doppio clic / Invio)
    open_requested = Signal(object)     # MovieFile: clic sulla locandina
    favorite_requested = Signal(object)  # MovieFile: clic sul cuore della locandina
    see_all = Signal(dict)
    context_menu = Signal(object, object)  # vista, posizione

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWidgetResizable(True)
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.setFrameShape(QFrame.Shape.NoFrame)
        self.verticalScrollBar().setSingleStep(40)
        self._carousels: list[_Carousel] = []
        self._arrows: list[tuple[QPushButton, QPushButton]] = []
        self.current_movie: MovieFile | None = None
        # la vetrina in cima: resta la stessa fra una ricostruzione e l'altra
        self.hero = HomeHero()
        self.hero.open_requested.connect(self.open_requested)
        self.hero.setVisible(False)
        self._inner = QWidget()
        self.setWidget(self._inner)

    def rebuild(self, model, sections: list[Section], hero: list[MovieFile] | None = None) -> None:
        self._carousels = []
        self._arrows = []
        self.current_movie = None
        inner = QWidget()
        lay = QVBoxLayout(inner)
        lay.setContentsMargins(8, 8, 8, 24)
        lay.setSpacing(4)
        lay.addWidget(self.hero)  # la toglie dal contenuto vecchio, che setWidget elimina
        self.hero.set_movies(hero or [])
        for sec in sections:
            lay.addLayout(self._header(sec))
            view = _Carousel(inner)
            delegate = (RankDelegate if sec.ranked else PosterDelegate)(view)
            delegate.open_requested.connect(self.open_requested)
            delegate.favorite_requested.connect(self.favorite_requested)
            view.setItemDelegate(delegate)
            view.setModel(_RowProxy(model, sec.rows, view))
            view.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
            view.customContextMenuRequested.connect(lambda pos, v=view: self.context_menu.emit(v, pos))
            view.activated.connect(lambda idx: self.activated.emit(idx.data(MOVIE_ROLE)))
            view.selectionModel().currentChanged.connect(lambda cur, _p, v=view: self._on_current(v, cur))
            self._carousels.append(view)
            lay.addWidget(view)
            self._arrows.append((view.left_btn, view.right_btn))
        lay.addStretch(1)
        self._inner = inner
        self.setWidget(inner)  # QScrollArea elimina da sé il contenuto precedente

    def _header(self, sec: Section) -> QHBoxLayout:
        row = QHBoxLayout()
        row.setContentsMargins(6, 14, 6, 0)
        title = QLabel(f"{sec.title}  <span style='color:{theme.MUTED}; font-size:13px'>{sec.total}</span>")
        title.setTextFormat(Qt.TextFormat.RichText)
        title.setFont(theme.display_font(18))
        row.addWidget(title)
        row.addStretch(1)
        if not sec.see_all:
            return row  # «Continua a guardare»: niente «Vedi tutti»
        see = QPushButton(f"Vedi tutti ({sec.total})  ›" if sec.total > len(sec.rows) else "Vedi tutti  ›")
        see.setObjectName("ghostButton")
        see.setCursor(Qt.CursorShape.PointingHandCursor)
        see.clicked.connect(lambda _c=False, spec=dict(sec.see_all): self.see_all.emit(spec))
        row.addWidget(see)
        return row

    def _on_current(self, view: _Carousel, index: QModelIndex) -> None:
        if not index.isValid():
            return
        # una sola locandina evidenziata in tutta la Home
        for other in self._carousels:
            if other is not view:
                other.selectionModel().blockSignals(True)
                other.clearSelection()
                other.setCurrentIndex(QModelIndex())
                other.selectionModel().blockSignals(False)
        self.current_movie = index.data(MOVIE_ROLE)
        self.current_changed.emit(self.current_movie)
