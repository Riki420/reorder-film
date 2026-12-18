"""«Le mie liste»: tutte le liste in una finestra, ognuna con le sue locandine;
un clic apre quella che interessa."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Callable

from PySide6.QtCore import QRectF, Qt
from PySide6.QtGui import QColor, QImage, QPainter, QPainterPath, QPen, QPixmap
from PySide6.QtWidgets import (QDialog, QFrame, QGridLayout, QHBoxLayout, QLabel, QPushButton, QScrollArea,
                               QVBoxLayout, QWidget)

from ..organizer import MovieFile, split_part
from . import theme
from .icons import set_icon
from .helpers import film_key

FAVORITES = "Preferiti"
COLUMNS = 3
COVER_W, COVER_H = 300, 176          # il ventaglio di locandine in cima alla scheda
POSTER_W, POSTER_H = 104, 156
FAN = 4                              # locandine nel ventaglio


@dataclass
class ListEntry:
    name: str
    movies: list[MovieFile] = field(default_factory=list)  # nella collezione, dal più recente
    missing: int = 0                                        # titoli non più trovati sul disco

    @property
    def favorites(self) -> bool:
        return self.name == FAVORITES

    @property
    def label(self) -> str:
        return f"♥  {self.name}" if self.favorites else f"📋  {self.name}"

    def count_text(self) -> str:
        n = len(self.movies)
        text = "Vuota" if n == 0 else "1 titolo" if n == 1 else f"{n} titoli"
        films = sum(1 for m in self.movies if m.kind != "episode")
        if n and films not in (0, n):
            text += f"  ·  {films} film, {n - films} serie"
        return text


def list_entries(movies: list[MovieFile], lists: dict[str, list[str]],
                 list_key: Callable[[MovieFile], str | None] | None) -> list[ListEntry]:
    """Una scheda per lista, con i titoli che ci sono nella collezione (una sola
    locandina per film o serie: niente CD2 né episodi ripetuti)."""
    by_key: dict[str, MovieFile] = {}
    if list_key is not None:
        order = sorted(movies, key=lambda m: (not m.series_rep, split_part(m) or 0, m.path.name.lower()))
        for m in order:
            key = list_key(m)
            if key is not None:
                by_key.setdefault(key, m)
    out = []
    for name, items in lists.items():
        found, seen, missing = [], set(), 0
        for key in items:
            m = by_key.get(key)
            if m is None:
                missing += 1
            elif film_key(m) not in seen:
                seen.add(film_key(m))
                found.append(m)
        out.append(ListEntry(name, found, missing))
    return out


def paint_fan(posters: list[QPixmap | None], empty_text: str = "Lista vuota") -> QPixmap:
    """Le prime locandine della lista a ventaglio, una sopra l'altra."""
    canvas = QPixmap(COVER_W, COVER_H)
    canvas.fill(Qt.GlobalColor.transparent)
    p = QPainter(canvas)
    p.setRenderHint(QPainter.RenderHint.Antialiasing)
    p.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
    bg = QPainterPath()
    bg.addRoundedRect(QRectF(0, 0, COVER_W, COVER_H), 12, 12)
    p.fillPath(bg, QColor(theme.SURFACE_2))
    if not posters:
        p.setPen(QColor(theme.MUTED))
        p.drawText(QRectF(0, 0, COVER_W, COVER_H), Qt.AlignmentFlag.AlignCenter, f"🎞\n{empty_text}")
        p.end()
        return canvas
    shown = posters[:FAN]
    step = (COVER_W - 24 - POSTER_W) / max(1, len(shown) - 1) if len(shown) > 1 else 0
    x0 = 12 if len(shown) > 1 else (COVER_W - POSTER_W) / 2
    y = (COVER_H - POSTER_H) / 2
    # dall'ultima alla prima: la più recente resta davanti, a sinistra
    for i in reversed(range(len(shown))):
        rect = QRectF(x0 + i * step, y, POSTER_W, POSTER_H)
        path = QPainterPath()
        path.addRoundedRect(rect, 8, 8)
        p.fillPath(path.translated(3, 4), QColor(0, 0, 0, 110))  # ombra
        pm = shown[i]
        if pm is not None and not pm.isNull():
            scaled = pm.scaled(POSTER_W, POSTER_H, Qt.AspectRatioMode.KeepAspectRatioByExpanding,
                               Qt.TransformationMode.SmoothTransformation)
            p.save()
            p.setClipPath(path)
            p.drawPixmap(rect.topLeft(), scaled,
                         QRectF((scaled.width() - POSTER_W) / 2, (scaled.height() - POSTER_H) / 2,
                                POSTER_W, POSTER_H))
            p.restore()
        else:
            p.fillPath(path, QColor(theme.SURFACE_3))
            p.setPen(QColor(theme.MUTED))
            p.drawText(rect, Qt.AlignmentFlag.AlignCenter, "🎬")
        p.setPen(QPen(QColor(255, 255, 255, 40), 1))
        p.drawPath(path)
    p.end()
    return canvas


class ListCard(QFrame):
    def __init__(self, entry: ListEntry, parent: QWidget | None = None):
        super().__init__(parent)
        self.entry = entry
        self.setObjectName("listCard")
        border = theme.GOLD_DARK if entry.favorites else theme.BORDER
        self.setStyleSheet(f"QFrame#listCard {{ background: {theme.SURFACE}; border: 1px solid {border};"
                           f" border-radius: 16px; }}"
                           f"QFrame#listCard:hover {{ border-color: {theme.GOLD}; }}")
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setFixedWidth(COVER_W + 32)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(16, 16, 16, 14)
        lay.setSpacing(6)
        self.cover = QLabel()
        self.cover.setFixedSize(COVER_W, COVER_H)
        lay.addWidget(self.cover)
        self.title = QLabel(entry.label)
        self.title.setFont(theme.display_font(16))
        self.title.setStyleSheet("border: none;")
        lay.addWidget(self.title)
        count = entry.count_text()
        if entry.missing:
            count += f"  ·  {entry.missing} non più sul disco"
        self.count = QLabel(count, objectName="muted")
        self.count.setStyleSheet("border: none;")
        lay.addWidget(self.count)
        names = ", ".join(m.display_title() for m in entry.movies[:3])
        if len(entry.movies) > 3:
            names += "…"
        self.names = QLabel(names or "Aggiungi titoli col tasto destro su una locandina.")
        self.names.setWordWrap(True)
        self.names.setStyleSheet(f"color: {theme.MUTED}; border: none; font-size: 12px;")
        lay.addWidget(self.names)
        lay.addStretch(1)
        row = QHBoxLayout()
        row.setSpacing(6)
        self.open_btn = QPushButton("Apri", objectName="goldButton")
        self.open_btn.setEnabled(bool(entry.movies))
        row.addWidget(self.open_btn, 1)
        self.rename_btn = QPushButton("", objectName="ghostButton")
        set_icon(self.rename_btn, "edit", theme.TEXT)
        self.rename_btn.setToolTip("Rinomina la lista")
        self.delete_btn = QPushButton("", objectName="ghostButton")
        set_icon(self.delete_btn, "trash", theme.TEXT)
        self.delete_btn.setToolTip("Elimina la lista (i film restano dove sono)")
        for b in (self.open_btn, self.rename_btn, self.delete_btn):
            b.setCursor(Qt.CursorShape.PointingHandCursor)
        for b in (self.rename_btn, self.delete_btn):
            b.setFixedWidth(44)
            b.setVisible(not entry.favorites)  # i Preferiti ci sono sempre
            row.addWidget(b)
        lay.addLayout(row)
        self.on_open: Callable[[], None] | None = None

    def set_cover(self, posters: list[QPixmap | None]) -> None:
        self.cover.setPixmap(paint_fan(posters))

    def mouseReleaseEvent(self, event) -> None:  # noqa: N802
        if event.button() == Qt.MouseButton.LeftButton and self.entry.movies and self.on_open:
            self.on_open()
        super().mouseReleaseEvent(event)


class MyListsDialog(QDialog):
    """Tutte le liste; «Apri» mostra le locandine di quella lista nella collezione."""

    def __init__(self, entries: Callable[[], list[ListEntry]], poster: Callable[[MovieFile], QPixmap | None],
                 loader, open_list: Callable[[str], None], new_list: Callable[[], None],
                 rename_list: Callable[[str], None], delete_list: Callable[[str], None],
                 parent: QWidget | None = None):
        super().__init__(parent)
        self._entries = entries
        self._poster = poster
        self._open = open_list
        self._new = new_list
        self._rename = rename_list
        self._delete = delete_list
        self.loader = loader
        self.cards: list[ListCard] = []
        self.chosen: str | None = None
        self.setWindowTitle("Le mie liste")
        self.resize(COLUMNS * (COVER_W + 32) + 2 * 18 + 80, 720)

        lay = QVBoxLayout(self)
        lay.setContentsMargins(26, 22, 26, 22)
        lay.setSpacing(12)
        title = QLabel("📋  Le mie liste")
        title.setFont(theme.display_font(24))
        lay.addWidget(title)
        self.summary = QLabel(objectName="muted")
        self.summary.setWordWrap(True)
        lay.addWidget(self.summary)

        self.scroll = QScrollArea()
        self.scroll.setWidgetResizable(True)
        self.scroll.setFrameShape(QFrame.Shape.NoFrame)
        self.scroll.setStyleSheet("QScrollArea { background: transparent; }")
        self.scroll.viewport().setAutoFillBackground(False)
        lay.addWidget(self.scroll, 1)

        buttons = QHBoxLayout()
        new = QPushButton("Nuova lista", objectName="goldButton")
        set_icon(new, "plus", "#17120a")
        new.setCursor(Qt.CursorShape.PointingHandCursor)
        new.clicked.connect(self._do_new)
        close = QPushButton("Chiudi", objectName="ghostButton")
        close.clicked.connect(self.reject)
        buttons.addWidget(new)
        buttons.addStretch(1)
        buttons.addWidget(close)
        lay.addLayout(buttons)
        if loader is not None:
            loader.loaded.connect(self._poster_loaded)
        self.refresh()

    def refresh(self) -> None:
        entries = self._entries()
        body = QWidget(objectName="listsBody")
        body.setStyleSheet("QWidget#listsBody { background: transparent; }")
        grid = QGridLayout(body)
        grid.setContentsMargins(0, 4, 0, 4)
        grid.setHorizontalSpacing(18)
        grid.setVerticalSpacing(18)
        self.cards = []
        for n, entry in enumerate(entries):
            card = ListCard(entry, body)
            name = entry.name
            card.on_open = lambda nm=name: self._do_open(nm)
            card.open_btn.clicked.connect(lambda _c=False, nm=name: self._do_open(nm))
            card.rename_btn.clicked.connect(lambda _c=False, nm=name: self._do(self._rename, nm))
            card.delete_btn.clicked.connect(lambda _c=False, nm=name: self._do(self._delete, nm))
            card.set_cover(self._covers(entry))
            grid.addWidget(card, n // COLUMNS, n % COLUMNS, Qt.AlignmentFlag.AlignTop)
            self.cards.append(card)
        grid.setRowStretch(len(entries) // COLUMNS + 1, 1)
        grid.setColumnStretch(COLUMNS, 1)
        self.scroll.setWidget(body)
        others = len(entries) - 1
        titles = len({film_key(m) for e in entries for m in e.movies})
        self.summary.setText(
            ("I Preferiti" if others <= 0 else f"I Preferiti e {others} " + ("lista" if others == 1 else "liste"))
            + f"  ·  {titles} " + ("titolo" if titles == 1 else "titoli")
            + "  ·  si aggiungono titoli col tasto destro su una locandina o dalla scheda")

    def _covers(self, entry: ListEntry) -> list[QPixmap | None]:
        return [self._poster(m) for m in entry.movies[:FAN]]

    def _poster_loaded(self, _key: str, _image: QImage) -> None:
        for card in self.cards:
            card.set_cover(self._covers(card.entry))

    def _do_open(self, name: str) -> None:
        self.chosen = name
        self.accept()
        self._open(name)

    def _do_new(self) -> None:
        self._new()
        self.refresh()

    def _do(self, action: Callable[[str], None], name: str) -> None:
        action(name)
        self.refresh()

    def done(self, result: int) -> None:  # noqa: D401
        if self.loader is not None:
            try:
                self.loader.loaded.disconnect(self._poster_loaded)
            except (RuntimeError, TypeError):
                pass
        super().done(result)
