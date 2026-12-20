"""Il titolo grande di un film: il suo logo (da TMDb) se c'è, altrimenti il titolo scritto,
che si rimpicciolisce finché ci sta tutto (niente righe tagliate a metà)."""

from __future__ import annotations

from PySide6.QtCore import QRect, Qt
from PySide6.QtGui import QColor, QPainter, QPixmap

from . import theme

LOGO_SIZE = "w500"   # loghi dei titoli di TMDb: PNG trasparenti, nitidi anche in grande
_bright: dict[int, bool] = {}


def logo_is_visible(logo: QPixmap) -> bool:
    """Alcuni loghi sono neri: su uno sfondo scuro non si vedrebbero, meglio il testo."""
    key = logo.cacheKey()
    if key not in _bright:
        small = logo.toImage().scaled(32, 32, Qt.AspectRatioMode.IgnoreAspectRatio,
                                      Qt.TransformationMode.SmoothTransformation)
        total, count = 0.0, 0
        for y in range(small.height()):
            for x in range(small.width()):
                col = small.pixelColor(x, y)
                if col.alpha() > 128:
                    total += 0.2126 * col.redF() + 0.7152 * col.greenF() + 0.0722 * col.blueF()
                    count += 1
        _bright[key] = count > 0 and total / count > 0.32
    return _bright[key]


def paint_title(p: QPainter, rect: QRect, title: str, logo: QPixmap | None, size: int, minimum: int,
                color: QColor | str = theme.NIGHT.TEXT) -> int:
    """Disegna il titolo in `rect` e ritorna l'altezza usata."""
    if logo is not None and not logo.isNull() and logo_is_visible(logo):
        lw, lh = logo.width(), logo.height()
        scale = min(rect.width() / lw, rect.height() / lh)
        w, h = int(lw * scale), int(lh * scale)
        p.save()
        p.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
        p.drawPixmap(QRect(rect.left(), rect.top(), w, h), logo)
        p.restore()
        return h
    px = size
    flags = Qt.TextFlag.TextWordWrap | Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignTop
    while True:
        p.setFont(theme.display_font(px))
        bound = p.boundingRect(QRect(rect.left(), rect.top(), rect.width(), 10_000), flags, title)
        if bound.height() <= rect.height() or px <= minimum:
            break
        px = max(minimum, int(px * 0.88))
    p.setPen(color if isinstance(color, QColor) else QColor(color))
    p.drawText(rect, flags, title)
    return min(bound.height(), rect.height())
