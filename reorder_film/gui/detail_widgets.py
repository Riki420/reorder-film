"""Pezzi della scheda laterale: etichette a capo automatico (dati, generi) e strisce
di piccole locandine (saga, film simili)."""

from __future__ import annotations

from typing import Callable

from PySide6.QtCore import QPoint, QRect, QSize, Qt
from PySide6.QtGui import QColor, QIcon, QPainter, QPixmap
from PySide6.QtWidgets import QLabel, QLayout, QPushButton, QSizePolicy, QToolButton, QWidget, QWidgetItem

from ..organizer import MovieFile
from . import theme
from .helpers import rounded
from .icons import on_cleanup

THUMB_W, THUMB_H = 66, 99


class FlowLayout(QLayout):
    """Mette i widget uno dopo l'altro e va a capo quando la riga è piena."""

    def __init__(self, parent: QWidget | None = None, spacing: int = 6):
        super().__init__(parent)
        self._items: list = []
        self._spacing = spacing
        self.setContentsMargins(0, 0, 0, 0)

    def addItem(self, item) -> None:  # noqa: N802
        self._items.append(item)

    def count(self) -> int:
        return len(self._items)

    def itemAt(self, i: int):  # noqa: N802
        return self._items[i] if 0 <= i < len(self._items) else None

    def takeAt(self, i: int):  # noqa: N802
        return self._items.pop(i) if 0 <= i < len(self._items) else None

    def expandingDirections(self):  # noqa: N802
        return Qt.Orientation(0)

    def hasHeightForWidth(self) -> bool:  # noqa: N802
        return True

    def heightForWidth(self, width: int) -> int:  # noqa: N802
        return self._place(QRect(0, 0, width, 0), move=False)

    def setGeometry(self, rect: QRect) -> None:  # noqa: N802
        super().setGeometry(rect)
        self._place(rect, move=True)

    def sizeHint(self) -> QSize:  # noqa: N802
        return self.minimumSize()

    def minimumSize(self) -> QSize:  # noqa: N802
        size = QSize()
        for item in self._items:
            size = size.expandedTo(item.minimumSize())
        return size

    def _place(self, rect: QRect, move: bool) -> int:
        x, y, line = rect.x(), rect.y(), 0
        for item in self._items:
            hint = item.sizeHint()
            if x + hint.width() > rect.right() + 1 and line > 0:
                x, y, line = rect.x(), y + line + self._spacing, 0
            if move:
                item.setGeometry(QRect(QPoint(x, y), hint))
            x += hint.width() + self._spacing
            line = max(line, hint.height())
        return y + line - rect.y()


class FlowBox(QWidget):
    """Un riquadro di etichette che vanno a capo (dati del video, generi, regia)."""

    def __init__(self, parent: QWidget | None = None, spacing: int = 6):
        super().__init__(parent)
        self.flow = FlowLayout(self, spacing)
        policy = QSizePolicy(QSizePolicy.Policy.Preferred, QSizePolicy.Policy.Preferred)
        policy.setHeightForWidth(True)
        self.setSizePolicy(policy)

    def clear(self) -> None:
        while self.flow.count():
            item = self.flow.takeAt(0)
            w = item.widget()
            if w is not None:
                w.hide()
                w.setParent(None)  # via subito: non resta fra i figli fino al prossimo giro
                w.deleteLater()

    def add(self, widget: QWidget) -> QWidget:
        widget.setParent(self)
        self.flow.addItem(QWidgetItem(widget))
        widget.show()
        self.flow.invalidate()
        self.updateGeometry()
        return widget

    def count(self) -> int:
        return self.flow.count()


def info_chip(text: str, color: str | None = None, tooltip: str = "") -> QLabel:
    """Etichetta tonda con un dato (4K, durata, audio…)."""
    chip = QLabel(text, objectName="infoChip")
    if color:
        chip.setStyleSheet(f"color: {color}; border-color: {color};")
    if tooltip:
        chip.setToolTip(tooltip)
    return chip


def link_chip(text: str, on_click: Callable[[], None], tooltip: str = "", accent: bool = False) -> QPushButton:
    """Etichetta tonda cliccabile (un genere, il regista): filtra la collezione."""
    btn = QPushButton(text, objectName="chipLinkAccent" if accent else "chipLink")
    btn.setCursor(Qt.CursorShape.PointingHandCursor)
    btn.setToolTip(tooltip)
    btn.clicked.connect(on_click)
    return btn


def _elide(text: str, n: int = 11) -> str:
    return text if len(text) <= n else text[: n - 1].rstrip() + "…"


class PosterStrip(FlowBox):
    """Piccole locandine cliccabili: i film della saga, i film simili che hai."""

    def set_movies(self, movies: list[MovieFile], poster: Callable[[MovieFile], QPixmap | None],
                   on_click: Callable[[MovieFile], None], current: MovieFile | None = None) -> None:
        self.clear()
        for m in movies:
            btn = QToolButton(objectName="posterThumb")
            btn.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonTextUnderIcon)
            btn.setIconSize(QSize(THUMB_W, THUMB_H))
            btn.setFixedWidth(THUMB_W + 10)
            year = m.display_year()
            btn.setText(_elide(m.display_title()) + (f"\n{year}" if year else ""))
            btn.setToolTip(m.display_title() + (f" ({year})" if year else ""))
            pm = poster(m)
            if pm is not None and not pm.isNull():
                scaled = pm.scaled(THUMB_W, THUMB_H, Qt.AspectRatioMode.KeepAspectRatioByExpanding,
                                   Qt.TransformationMode.SmoothTransformation)
                btn.setIcon(QIcon(rounded(scaled, THUMB_W, THUMB_H, 6)))
            else:
                btn.setIcon(QIcon(_blank()))
            if m is current:
                btn.setObjectName("posterThumbCurrent")
                btn.setToolTip(btn.toolTip() + "  ·  è questo")
            else:
                btn.setCursor(Qt.CursorShape.PointingHandCursor)
                btn.clicked.connect(lambda _c=False, target=m: on_click(target))
            self.add(btn)


_BLANK: QPixmap | None = None


def _blank() -> QPixmap:
    global _BLANK
    if _BLANK is None:
        pm = QPixmap(THUMB_W, THUMB_H)
        pm.fill(Qt.GlobalColor.transparent)
        p = QPainter(pm)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.setBrush(QColor(theme.SURFACE_3))
        p.setPen(Qt.PenStyle.NoPen)
        p.drawRoundedRect(pm.rect(), 6, 6)
        p.setPen(QColor(theme.MUTED))
        p.drawText(pm.rect(), Qt.AlignmentFlag.AlignCenter, "🎬")
        p.end()
        _BLANK = pm
        on_cleanup(_forget_blank)
    return _BLANK


def _forget_blank() -> None:
    global _BLANK
    _BLANK = None
