"""La schermata di avvio: logo e nome su fondo scuro mentre si apre la collezione,
poi sfuma e la finestra entra in dissolvenza."""

from __future__ import annotations

import math
import time
from typing import Callable

from PySide6.QtCore import QEasingCurve, QPointF, QPropertyAnimation, QRect, QRectF, Qt, QTimer
from PySide6.QtGui import QColor, QGuiApplication, QLinearGradient, QPainter, QPainterPath, QRadialGradient
from PySide6.QtWidgets import QWidget

from .. import APP_VERSION
from . import theme
from .widgets import app_icon

MIN_S = 1.2     # resta almeno così (non un lampo)…
MAX_S = 6.0     # …e al massimo così, anche se l'hard disk è lento a svegliarsi
FADE_MS = 420


class Splash(QWidget):
    def __init__(self):
        super().__init__(None, Qt.WindowType.FramelessWindowHint | Qt.WindowType.SplashScreen
                         | Qt.WindowType.WindowStaysOnTopHint)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.setAttribute(Qt.WidgetAttribute.WA_DeleteOnClose)
        self.resize(640, 380)
        screen = QGuiApplication.primaryScreen()
        if screen is not None:
            self.move(screen.availableGeometry().center() - self.rect().center())
        self.status = "Apro la collezione…"
        self._t0 = time.monotonic()
        self._icon = app_icon().pixmap(112, 112)
        self._tick = QTimer(self, interval=16, timeout=self.update)  # la barretta che scorre
        self._tick.start()
        self._poll: QTimer | None = None
        self._anims: list[QPropertyAnimation] = []
        self.done = False

    # ------------------------------------------------------------ chiusura
    def finish(self, window: QWidget, ready: Callable[[], bool], min_s: float = MIN_S, max_s: float = MAX_S) -> None:
        """Quando la collezione è pronta (o dopo max_s): lo splash sfuma e la finestra compare."""
        def check() -> None:
            elapsed = time.monotonic() - self._t0
            try:
                ok = ready()
            except Exception:  # noqa: BLE001 - nel dubbio si va avanti
                ok = True
            if elapsed >= max_s or (elapsed >= min_s and ok):
                self._poll.stop()
                self._fade(window)
        self._poll = QTimer(self, interval=100, timeout=check)
        self._poll.start()

    def _fade(self, window: QWidget) -> None:
        self.status = "Pronto"
        out = QPropertyAnimation(self, b"windowOpacity", self)
        out.setDuration(FADE_MS)
        out.setStartValue(1.0)
        out.setEndValue(0.0)
        out.setEasingCurve(QEasingCurve.Type.InOutQuad)
        out.finished.connect(self._closed)
        show = QPropertyAnimation(window, b"windowOpacity", window)
        show.setDuration(FADE_MS + 120)
        show.setStartValue(window.windowOpacity())
        show.setEndValue(1.0)
        show.setEasingCurve(QEasingCurve.Type.OutCubic)
        show.finished.connect(lambda: window.setWindowOpacity(1.0))
        self._anims = [out, show]
        out.start()
        show.start()
        window.raise_()
        window.activateWindow()

    def _closed(self) -> None:
        self.done = True
        self._tick.stop()
        self.close()

    # ------------------------------------------------------------ disegno
    def paintEvent(self, _event) -> None:  # noqa: N802
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
        w, h = self.width(), self.height()
        card = QRectF(8, 8, w - 16, h - 16)
        path = QPainterPath()
        path.addRoundedRect(card, 22, 22)
        bg = QLinearGradient(0, 0, 0, h)
        bg.setColorAt(0.0, QColor("#17141f"))
        bg.setColorAt(1.0, QColor(theme.NIGHT.BG))
        p.fillPath(path, bg)
        p.save()
        p.setClipPath(path)
        glow = QRadialGradient(QPointF(w / 2, h * 0.28), w * 0.55)
        glow.setColorAt(0.0, QColor(232, 176, 74, 70))
        glow.setColorAt(1.0, QColor(232, 176, 74, 0))
        p.fillRect(self.rect(), glow)
        p.restore()
        p.setPen(QColor(255, 255, 255, 22))
        p.drawPath(path)

        size = 96
        p.drawPixmap(QRect((w - size) // 2, int(h * 0.12), size, size), self._icon)
        p.setPen(QColor(theme.NIGHT.TEXT))
        p.setFont(theme.display_font(54))
        p.drawText(QRect(0, int(h * 0.42), w, 70), Qt.AlignmentFlag.AlignCenter, "REORDER FILM")
        p.setPen(QColor(theme.GOLD))
        p.setFont(theme.display_font(18, bold=False))
        p.drawText(QRect(0, int(h * 0.42) + 66, w, 26), Qt.AlignmentFlag.AlignCenter, "IL TUO CINEMA, IN ORDINE")

        # barretta che scorre (non si sa quanto ci vuole: va avanti e indietro)
        track = QRectF(w * 0.30, h * 0.80, w * 0.40, 4)
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QColor(255, 255, 255, 28))
        p.drawRoundedRect(track, 2, 2)
        t = (time.monotonic() - self._t0) * 0.9
        pos = (math.sin(t * math.pi) + 1) / 2
        seg = track.width() * 0.28
        x = track.left() + (track.width() - seg) * pos
        bar = QLinearGradient(x, 0, x + seg, 0)
        bar.setColorAt(0.0, QColor(232, 176, 74, 0))
        bar.setColorAt(0.5, QColor(theme.GOLD))
        bar.setColorAt(1.0, QColor(232, 176, 74, 0))
        p.setBrush(bar)
        p.drawRoundedRect(QRectF(x, track.top(), seg, track.height()), 2, 2)

        p.setPen(QColor(theme.NIGHT.MUTED))
        font = p.font()
        font.setPixelSize(13)
        p.setFont(font)
        p.drawText(QRect(0, int(h * 0.80) + 12, w, 22), Qt.AlignmentFlag.AlignCenter, self.status)
        p.drawText(QRect(24, h - 40, w - 48, 20), Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter,
                   f"v{APP_VERSION}")
