"""Piccole animazioni delle icone: il cuore che pulsa, la spunta che si disegna."""

from __future__ import annotations

import math

from PySide6.QtCore import QEasingCurve, QPointF, QSize, Qt, QVariantAnimation
from PySide6.QtGui import QColor, QIcon, QPainter, QPainterPath, QPen, QPixmap
from PySide6.QtWidgets import QAbstractButton

PULSE_MS = 380
CHECK_MS = 340
# la spunta, in un quadrato 24×24 (come le icone a linea)
_CHECK = (QPointF(5, 12.5), QPointF(9.5, 17), QPointF(19, 7.5))


def pulse(button: QAbstractButton, size: int = 18, grow: float = 0.45) -> QVariantAnimation:
    """L'icona si ingrandisce e torna com'era (un battito)."""
    anim = QVariantAnimation(button)
    anim.setDuration(PULSE_MS)
    anim.setStartValue(0.0)
    anim.setEndValue(1.0)
    anim.setEasingCurve(QEasingCurve.Type.OutCubic)

    def step(t) -> None:
        s = round(size * (1 + grow * math.sin(math.pi * float(t))))
        button.setIconSize(QSize(s, s))

    anim.valueChanged.connect(step)
    anim.finished.connect(lambda: button.setIconSize(QSize(size, size)))
    anim.start(QVariantAnimation.DeletionPolicy.DeleteWhenStopped)
    return anim


def check_pixmap(progress: float, color: str, size: int = 18, ratio: float = 2.0) -> QPixmap:
    """La spunta disegnata fino a `progress` (0-1) della sua lunghezza."""
    px = round(size * ratio)
    pm = QPixmap(px, px)
    pm.fill(Qt.GlobalColor.transparent)
    p = QPainter(pm)
    p.setRenderHint(QPainter.RenderHint.Antialiasing)
    p.scale(px / 24, px / 24)
    p.setPen(QPen(QColor(color), 2.4, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin))
    path = QPainterPath(_CHECK[0])
    for pt in _CHECK[1:]:
        path.lineTo(pt)
    length = path.length()
    drawn = QPainterPath(_CHECK[0])
    if progress > 0:
        # si percorre la spunta fino al punto raggiunto
        steps = 40
        for i in range(1, steps + 1):
            frac = min(progress, i / steps)
            drawn.lineTo(path.pointAtPercent(path.percentAtLength(length * frac)))
            if i / steps >= progress:
                break
        p.drawPath(drawn)
    p.end()
    pm.setDevicePixelRatio(ratio)
    return pm


def draw_check(button: QAbstractButton, color: str, size: int = 18) -> QVariantAnimation:
    """La spunta si disegna da sinistra a destra (quando si segna come visto)."""
    anim = QVariantAnimation(button)
    anim.setDuration(CHECK_MS)
    anim.setStartValue(0.0)
    anim.setEndValue(1.0)
    anim.setEasingCurve(QEasingCurve.Type.OutQuad)
    anim.valueChanged.connect(lambda t: button.setIcon(QIcon(check_pixmap(float(t), color, size))))
    anim.start(QVariantAnimation.DeletionPolicy.DeleteWhenStopped)
    return anim
