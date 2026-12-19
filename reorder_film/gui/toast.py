"""Messaggi a comparsa: in basso a destra per qualche secondo, poi svaniscono.
Prendono il posto della riga di stato nel Cineportale."""

from __future__ import annotations

from PySide6.QtCore import QEasingCurve, QEvent, QObject, QPropertyAnimation, QRectF, Qt, QTimer, Signal
from PySide6.QtGui import QColor, QPainter, QPixmap
from PySide6.QtWidgets import QGraphicsOpacityEffect, QLabel, QWidget

from .frost import paint_frost, snapshot_under

SHOW_MS = 3400
FADE_MS = 220
MARGIN = 26
MAX_W = 460           # oltre, il messaggio va a capo


class StatusLabel(QLabel):
    """Etichetta di stato che avvisa quando il testo cambia (per i messaggi a comparsa)."""

    changed = Signal(str)

    def setText(self, text: str) -> None:  # noqa: N802
        changed = text != self.text()
        super().setText(text)
        if changed:
            self.changed.emit(text)


class Toast(QLabel):
    def __init__(self, parent: QWidget):
        super().__init__(parent, objectName="toast")
        self.setWordWrap(True)
        self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        self._effect = QGraphicsOpacityEffect(self)
        self._effect.setOpacity(0.0)
        self.setGraphicsEffect(self._effect)
        self._anim = QPropertyAnimation(self._effect, b"opacity", self)
        self._anim.setDuration(FADE_MS)
        self._anim.setEasingCurve(QEasingCurve.Type.OutCubic)
        self._anim.finished.connect(self._after_fade)
        self._timer = QTimer(self, singleShot=True, interval=SHOW_MS, timeout=self._fade_out)
        parent.installEventFilter(self)
        self.hide()

    def show_message(self, text: str) -> None:
        text = " ".join(text.split())
        if not text:
            return
        self.setText(text)
        # larga quanto il testo (fino a un massimo), poi va a capo
        self.ensurePolished()  # il carattere del foglio di stile, per misurare giusto
        width = min(MAX_W, self.fontMetrics().horizontalAdvance(text) + 40)
        self.setFixedWidth(width)
        self.setFixedHeight(self.heightForWidth(width))
        self._place()
        self._backdrop = snapshot_under(self)   # vetro: quello che c'è sotto, sfocato
        self.show()
        self.raise_()
        self._anim.stop()
        self._anim.setStartValue(self._effect.opacity())
        self._anim.setEndValue(1.0)
        self._anim.start()
        self._timer.start()

    def paintEvent(self, event) -> None:  # noqa: N802
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        paint_frost(p, QRectF(self.rect()).adjusted(0.5, 0.5, -0.5, -0.5), getattr(self, "_backdrop", QPixmap()), 10,
                    QColor(24, 24, 34, 190))
        p.end()
        super().paintEvent(event)

    def _fade_out(self) -> None:
        self._anim.stop()
        self._anim.setStartValue(self._effect.opacity())
        self._anim.setEndValue(0.0)
        self._anim.start()

    def _after_fade(self) -> None:
        if self._effect.opacity() <= 0.01:
            self.hide()

    def _place(self) -> None:
        parent = self.parentWidget()
        self.move(parent.width() - self.width() - MARGIN, parent.height() - self.height() - MARGIN)

    def eventFilter(self, obj: QObject, event: QEvent) -> bool:  # noqa: N802
        if obj is self.parentWidget() and event.type() == QEvent.Type.Resize and self.isVisible():
            self._place()
        return False
