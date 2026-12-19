"""Effetto vetro smerigliato: quello che sta sotto un pannello si vede sfocato e velato.

Qt non sfoca lo sfondo da solo: si fotografa la parte della finestra coperta dal pannello
(quando il pannello compare) e la si sfoca rimpicciolendola e ingrandendola di nuovo."""

from __future__ import annotations

from PySide6.QtCore import QPointF, QRect, QRectF, Qt
from PySide6.QtGui import QColor, QPainter, QPainterPath, QPixmap
from PySide6.QtWidgets import QFrame, QMenu, QWidget

TINT = QColor(18, 18, 26, 168)   # velo scuro sopra lo sfocato: il testo resta leggibile


def blurred(pm: QPixmap, factor: int = 12) -> QPixmap:
    """Sfocatura veloce: giù di `factor` volte e su di nuovo, due passaggi morbidi."""
    if pm.isNull():
        return pm
    w, h = pm.width(), pm.height()
    small = pm.scaled(max(1, w // factor), max(1, h // factor), Qt.AspectRatioMode.IgnoreAspectRatio,
                      Qt.TransformationMode.SmoothTransformation)
    mid = small.scaled(max(1, w // 3), max(1, h // 3), Qt.AspectRatioMode.IgnoreAspectRatio,
                       Qt.TransformationMode.SmoothTransformation)
    out = mid.scaled(w, h, Qt.AspectRatioMode.IgnoreAspectRatio, Qt.TransformationMode.SmoothTransformation)
    out.setDevicePixelRatio(pm.devicePixelRatio())
    return out


def snapshot_under(widget: QWidget, area: QRect | None = None) -> QPixmap:
    """Quello che c'è sotto `widget` nella finestra genitore, senza il widget stesso."""
    parent = widget.parentWidget()
    if parent is None:
        return QPixmap()
    area = area or widget.geometry()
    was_visible = widget.isVisible()
    if was_visible:
        widget.setVisible(False)   # non deve finire nella foto
    pm = parent.grab(area)
    if was_visible:
        widget.setVisible(True)
    return blurred(pm)


def paint_frost(p: QPainter, rect: QRectF, backdrop: QPixmap, radius: float, tint: QColor = TINT) -> None:
    path = QPainterPath()
    path.addRoundedRect(rect, radius, radius)
    p.save()
    p.setClipPath(path)
    if not backdrop.isNull():
        p.drawPixmap(rect.toRect(), backdrop)
    p.fillPath(path, tint)
    # un filo di luce in alto, come il bordo di un vetro
    p.setPen(QColor(255, 255, 255, 28))
    p.drawLine(QPointF(rect.left() + radius, rect.top() + 1), QPointF(rect.right() - radius, rect.top() + 1))
    p.restore()


class FrostedFrame(QFrame):
    """Un pannello a vetro smerigliato (bordo e angoli dal foglio di stile)."""

    radius = 12

    def __init__(self, parent: QWidget | None = None, **kwargs):
        super().__init__(parent, **kwargs)
        self._backdrop = QPixmap()

    def refresh_backdrop(self) -> None:
        """Da chiamare subito prima di mostrarlo (o dopo averlo spostato)."""
        self._backdrop = snapshot_under(self)
        self.update()

    def paintEvent(self, event) -> None:  # noqa: N802
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        paint_frost(p, QRectF(self.rect()).adjusted(0.5, 0.5, -0.5, -0.5), self._backdrop, self.radius)
        p.end()
        super().paintEvent(event)


def glass_menu(menu: QMenu) -> QMenu:
    """Menu semitrasparente con gli angoli arrotondati."""
    menu.setWindowFlags(menu.windowFlags() | Qt.WindowType.FramelessWindowHint
                        | Qt.WindowType.NoDropShadowWindowHint)
    menu.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
    return menu
