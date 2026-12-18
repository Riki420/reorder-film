"""La scheda del titolo come pop-up sopra la collezione: si apre con un clic sulla
locandina, si chiude con Esc o con un clic fuori; ← → passano al titolo vicino."""

from __future__ import annotations

from PySide6.QtCore import QEvent, QObject, QRect, Qt, Signal
from PySide6.QtGui import QColor, QPainter
from PySide6.QtWidgets import QFrame, QGraphicsDropShadowEffect, QPushButton, QVBoxLayout, QWidget

from . import theme
from .icons import set_icon

CARD_W = 820       # larghezza massima della scheda
MARGIN = 36        # spazio minimo attorno alla scheda


class DetailPopup(QWidget):
    closed = Signal()
    step = Signal(int)   # -1 titolo precedente, +1 successivo
    play = Signal()

    def __init__(self, content: QWidget, parent: QWidget):
        super().__init__(parent)
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self.card = QFrame(self, objectName="detailPopup")
        self.card.setStyleSheet(f"QFrame#detailPopup {{ background: {theme.SURFACE}; border: 1px solid {theme.BORDER};"
                                f" border-radius: 18px; }}")
        shadow = QGraphicsDropShadowEffect(self.card)
        shadow.setBlurRadius(60)
        shadow.setOffset(0, 12)
        shadow.setColor(QColor(0, 0, 0, 200))
        self.card.setGraphicsEffect(shadow)
        lay = QVBoxLayout(self.card)
        lay.setContentsMargins(1, 1, 1, 1)
        lay.addWidget(content)
        self.content = content

        self.close_btn = QPushButton("", self.card, objectName="popupClose")
        set_icon(self.close_btn, "x", theme.TEXT, size=18)
        self.close_btn.setToolTip("Chiudi (Esc)")
        self.prev_btn = QPushButton("", self, objectName="popupNav")
        set_icon(self.prev_btn, "left", theme.TEXT, size=26)
        self.prev_btn.setToolTip("Titolo precedente (←)")
        self.next_btn = QPushButton("", self, objectName="popupNav")
        set_icon(self.next_btn, "right", theme.TEXT, size=26)
        self.next_btn.setToolTip("Titolo successivo (→)")
        for b in (self.close_btn, self.prev_btn, self.next_btn):
            b.setCursor(Qt.CursorShape.PointingHandCursor)
            b.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.close_btn.clicked.connect(self.closed)
        self.prev_btn.clicked.connect(lambda: self.step.emit(-1))
        self.next_btn.clicked.connect(lambda: self.step.emit(1))
        parent.installEventFilter(self)
        self.hide()

    # ------------------------------------------------------------ apertura
    def open(self) -> None:
        self._place()
        self.show()
        self.raise_()
        self.setFocus()

    def set_nav(self, has_prev: bool, has_next: bool) -> None:
        self.prev_btn.setVisible(has_prev)
        self.next_btn.setVisible(has_next)

    def _place(self) -> None:
        parent = self.parentWidget()
        self.setGeometry(parent.rect())
        w = min(CARD_W, self.width() - 2 * MARGIN - 120)
        h = self.height() - 2 * MARGIN
        card = QRect((self.width() - w) // 2, MARGIN, w, h)
        self.card.setGeometry(card)
        self.close_btn.setGeometry(card.width() - 50, 12, 38, 38)
        self.close_btn.raise_()
        y = card.center().y() - 32
        self.prev_btn.setGeometry(card.left() - 72, y, 56, 64)
        self.next_btn.setGeometry(card.right() + 17, y, 56, 64)

    def eventFilter(self, obj: QObject, event: QEvent) -> bool:  # noqa: N802
        if obj is self.parentWidget() and event.type() == QEvent.Type.Resize and self.isVisible():
            self._place()
        return False

    # -------------------------------------------------------------- eventi
    def paintEvent(self, _event) -> None:  # noqa: N802
        p = QPainter(self)
        p.fillRect(self.rect(), QColor(5, 5, 8, 190))  # la collezione resta visibile, scurita

    def mousePressEvent(self, event) -> None:  # noqa: N802
        if not self.card.geometry().contains(event.position().toPoint()):
            self.closed.emit()  # clic fuori dalla scheda

    def keyPressEvent(self, event) -> None:  # noqa: N802
        key = event.key()
        if key == Qt.Key.Key_Escape:
            self.closed.emit()
        elif key == Qt.Key.Key_Left and self.prev_btn.isVisible():
            self.step.emit(-1)
        elif key == Qt.Key.Key_Right and self.next_btn.isVisible():
            self.step.emit(1)
        elif key in (Qt.Key.Key_Return, Qt.Key.Key_Enter):
            self.play.emit()
        else:
            super().keyPressEvent(event)
