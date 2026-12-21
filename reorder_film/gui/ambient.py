"""Colori dal film: lo sfondo della finestra e la barra in alto prendono piano il colore
dell'immagine in vetrina (rosso per Alien, verde per Jaws…), come sulle app delle TV.

`Ambient` tiene il colore e lo fa scivolare da uno all'altro; `AmbientBackground` è il
fondo della finestra che lo dipinge dietro a tutto."""
from __future__ import annotations

from PySide6.QtCore import QEasingCurve, QObject, QPointF, QVariantAnimation, Signal
from PySide6.QtGui import QColor, QPainter, QRadialGradient
from PySide6.QtWidgets import QWidget

from . import theme

FADE_MS = 900


def ambient_color(tint: QColor) -> QColor:
    """Il colore da stendere sullo sfondo: con il tema scuro è il tono del film, scurito;
    con il chiaro un pastello dello stesso tono (lo scuro sul chiaro farebbe grigio sporco)."""
    hue = tint.hsvHueF() if tint.hsvHueF() >= 0 else 0.0
    sat = tint.hsvSaturationF()
    if theme.MODE == "chiaro":
        return QColor.fromHsvF(hue, min(0.55, sat * 0.8), 0.93)
    return QColor.fromHsvF(hue, min(0.75, sat), 0.55)


class Ambient(QObject):
    """Il colore del momento (con la sua intensità, da 0 a 1) e il passaggio morbido al nuovo."""

    changed = Signal()

    def __init__(self, parent=None):
        super().__init__(parent)
        self.enabled = True
        self.color = QColor(theme.RED)
        self.strength = 0.0
        self._from = (self.color, 0.0)
        self._to = (self.color, 0.0)
        self._anim = QVariantAnimation(self)
        self._anim.setDuration(FADE_MS)
        self._anim.setStartValue(0.0)
        self._anim.setEndValue(1.0)
        self._anim.setEasingCurve(QEasingCurve.Type.InOutQuad)
        self._anim.valueChanged.connect(self._step)

    def set_enabled(self, enabled: bool) -> None:
        self.enabled = bool(enabled)
        if not self.enabled:
            self.set_target(None, animate=False)

    def set_target(self, tint: QColor | None, animate: bool = True) -> None:
        """`tint`: il colore dell'immagine in vetrina; None per tornare allo sfondo di sempre."""
        if tint is None or not self.enabled:
            target = (self.color, 0.0)  # sfuma via restando dello stesso colore
        else:
            target = (ambient_color(tint), 1.0)
        if target[1] == self._to[1] and target[0] == self._to[0]:
            return
        self._anim.stop()
        self._from = (QColor(self.color), self.strength)
        self._to = target
        if animate and self.enabled:
            self._anim.start()
        else:
            self._step(1.0)

    def _step(self, value) -> None:
        t = float(value)
        (a, sa), (b, sb) = self._from, self._to
        if sa == 0.0:       # dal nulla: il colore arriva già giusto, cresce solo l'intensità
            a = b
        elif sb == 0.0:     # verso il nulla: il colore resta, cala l'intensità
            b = a
        self.color = QColor.fromRgbF(a.redF() + (b.redF() - a.redF()) * t,
                                     a.greenF() + (b.greenF() - a.greenF()) * t,
                                     a.blueF() + (b.blueF() - a.blueF()) * t)
        self.strength = sa + (sb - sa) * t
        self.changed.emit()

    def glow(self, alpha: int) -> QColor:
        """Il colore con la trasparenza già pesata dall'intensità del momento."""
        col = QColor(self.color)
        col.setAlpha(max(0, min(255, int(alpha * self.strength))))
        return col


class AmbientBackground(QWidget):
    """Il fondo della finestra: il colore di sempre e, sopra, una luce del colore del film
    che scende dall'alto e si spegne verso il basso."""

    def __init__(self, ambient: Ambient, parent=None, object_name: str = "central"):
        super().__init__(parent)
        self.setObjectName(object_name)
        self.ambient = ambient
        ambient.changed.connect(self.update)

    def paintEvent(self, _event) -> None:  # noqa: N802
        p = QPainter(self)
        r = self.rect()
        p.fillRect(r, QColor(theme.BG))
        if self.ambient.strength > 0.001:
            light = theme.MODE == "chiaro"
            w, h = r.width(), r.height()
            # una luce larga che parte da sopra la vetrina e una più raccolta a sinistra, dietro al titolo
            for center, radius, alpha in ((QPointF(w * 0.5, -h * 0.1), max(w, h) * 0.75, 80 if light else 95),
                                          (QPointF(w * 0.12, h * 0.25), max(w, h) * 0.45, 50 if light else 60)):
                g = QRadialGradient(center, radius)
                g.setColorAt(0.0, self.ambient.glow(alpha))
                g.setColorAt(0.55, self.ambient.glow(alpha // 3))
                g.setColorAt(1.0, self.ambient.glow(0))
                p.fillRect(r, g)
        p.end()


def paint_header_glow(p: QPainter, ambient: Ambient | None, width: int, height: int) -> None:
    """Nella barra in alto: la stessa luce, un poco più leggera, su tutta la larghezza."""
    if ambient is None or ambient.strength <= 0.001:
        return
    light = theme.MODE == "chiaro"
    g = QRadialGradient(QPointF(width * 0.5, height * 2.2), width * 0.7)
    g.setColorAt(0.0, ambient.glow(70 if light else 80))
    g.setColorAt(1.0, ambient.glow(0))
    p.fillRect(0, 0, width, height, g)
    side = QRadialGradient(QPointF(width * 0.08, height * 0.5), width * 0.32)
    side.setColorAt(0.0, ambient.glow(45 if light else 60))
    side.setColorAt(1.0, ambient.glow(0))
    p.fillRect(0, 0, width, height, side)


__all__ = ["Ambient", "AmbientBackground", "ambient_color", "paint_header_glow"]
