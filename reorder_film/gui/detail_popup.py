"""La scheda del titolo come pop-up sopra la collezione: si apre con un clic sulla
locandina, si chiude con Esc o con un clic fuori; ← → passano al titolo vicino."""

from __future__ import annotations

from PySide6.QtCore import (QEasingCurve, QEvent, QObject, QParallelAnimationGroup, QPoint, QPropertyAnimation, QRect,
                            Qt, Signal)
from PySide6.QtGui import QColor, QPainter
from PySide6.QtWidgets import (QFrame, QGraphicsDropShadowEffect, QGraphicsOpacityEffect, QPushButton, QVBoxLayout,
                               QWidget)

from . import theme
from .frost import blurred
from .icons import set_icon

CARD_W = 820       # larghezza massima della scheda
MARGIN = 36        # spazio minimo attorno alla scheda
FADE_MS = 200      # comparsa della scheda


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
        appearing = not self.isVisible()
        if appearing:
            # vetro: dietro la scheda la collezione si vede sfocata (foto presa prima di comparire)
            parent = self.parentWidget()
            self._backdrop = blurred(parent.grab(), factor=16)
        self._place()
        self.show()
        self.raise_()
        self.setFocus()
        if appearing:
            self._animate_in()

    def _animate_in(self) -> None:
        """Dissolvenza della scheda, che sale di poco mentre compare."""
        effect = QGraphicsOpacityEffect(self)
        effect.setOpacity(0.0)
        self.setGraphicsEffect(effect)
        final = self.card.pos()
        group = QParallelAnimationGroup(self)
        fade = QPropertyAnimation(effect, b"opacity", self)
        fade.setDuration(FADE_MS)
        fade.setStartValue(0.0)
        fade.setEndValue(1.0)
        fade.setEasingCurve(QEasingCurve.Type.OutCubic)
        slide = QPropertyAnimation(self.card, b"pos", self)
        slide.setDuration(FADE_MS)
        slide.setStartValue(QPoint(final.x(), final.y() + 26))
        slide.setEndValue(final)
        slide.setEasingCurve(QEasingCurve.Type.OutCubic)
        group.addAnimation(fade)
        group.addAnimation(slide)
        # finita l'animazione si toglie l'effetto: il disegno torna veloce
        group.finished.connect(lambda: self.setGraphicsEffect(None))
        group.finished.connect(self._place)
        self._anim = group
        group.start()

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
        backdrop = getattr(self, "_backdrop", None)
        if backdrop is not None and not backdrop.isNull():
            p.drawPixmap(self.rect(), backdrop)
            p.fillRect(self.rect(), QColor(5, 5, 8, 150))  # sfocata e velata
        else:
            p.fillRect(self.rect(), QColor(5, 5, 8, 190))  # la collezione resta visibile, scurita

    def mousePressEvent(self, event) -> None:  # noqa: N802
        if not self.card.geometry().contains(event.position().toPoint()):
            self.closed.emit()  # clic fuori dalla scheda

    key_hook = None  # tasti per gli episodi di una serie (frecce e Invio), se servono

    def keyPressEvent(self, event) -> None:  # noqa: N802
        key = event.key()
        if self.key_hook is not None and self.key_hook(key):
            return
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
