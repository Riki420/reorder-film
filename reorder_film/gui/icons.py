"""Icone a linea, disegnate qui (SVG 24x24) e colorate a richiesta: al posto delle
emoji nei pulsanti, per un aspetto uniforme e nitido a qualsiasi scala."""

from __future__ import annotations

from functools import lru_cache

from PySide6.QtCore import QByteArray, QRectF, QSize, Qt
from PySide6.QtGui import QIcon, QPainter, QPixmap
from PySide6.QtSvg import QSvgRenderer

_F = 'fill="{c}" stroke="none"'

_SHAPES = {
    "play": f'<path d="M8 5.2v13.6a.8.8 0 0 0 1.2.7l10.6-6.8a.8.8 0 0 0 0-1.4L9.2 4.5A.8.8 0 0 0 8 5.2z" {_F}/>',
    "pause": f'<rect x="6.5" y="5" width="3.8" height="14" rx="1" {_F}/><rect x="13.7" y="5" width="3.8" height="14" rx="1" {_F}/>',
    "play-circle": '<circle cx="12" cy="12" r="9"/>'
                   f'<path d="M10.2 8.6v6.8l5.4-3.4z" {_F}/>',
    "heart": '<path d="M12 20.2s-7.8-4.7-7.8-10.4A4.4 4.4 0 0 1 12 7.1a4.4 4.4 0 0 1 7.8 2.7c0 5.7-7.8 10.4-7.8 10.4z"/>',
    "heart-fill": f'<path d="M12 20.2s-7.8-4.7-7.8-10.4A4.4 4.4 0 0 1 12 7.1a4.4 4.4 0 0 1 7.8 2.7c0 5.7-7.8 10.4-7.8 10.4z" {_F}/>',
    "list": '<path d="M9 6.5h11M9 12h11M9 17.5h11"/>'
            f'<circle cx="4.6" cy="6.5" r="1.2" {_F}/><circle cx="4.6" cy="12" r="1.2" {_F}/>'
            f'<circle cx="4.6" cy="17.5" r="1.2" {_F}/>',
    "search": '<circle cx="10.8" cy="10.8" r="6.3"/><path d="M15.5 15.5 20 20"/>',
    "folder": '<path d="M3.5 7a1.5 1.5 0 0 1 1.5-1.5h4.2l2 2.3H19a1.5 1.5 0 0 1 1.5 1.5v8.2A1.5 1.5 0 0 1 19 19H5'
              'a1.5 1.5 0 0 1-1.5-1.5z"/>',
    "tag": '<path d="M3.8 12.4V5.3a1.5 1.5 0 0 1 1.5-1.5h7.1l8 8-8.6 8.6z"/><circle cx="8.3" cy="8.3" r="1.4"/>',
    "dice": '<rect x="4" y="4" width="16" height="16" rx="3.5"/>'
            f'<circle cx="8.8" cy="8.8" r="1.3" {_F}/><circle cx="15.2" cy="15.2" r="1.3" {_F}/>'
            f'<circle cx="12" cy="12" r="1.3" {_F}/>',
    "tv": '<rect x="3" y="5" width="18" height="12" rx="2"/><path d="M8.5 20.5h7M12 17v3.5"/>',
    "film": '<rect x="3.5" y="4" width="17" height="16" rx="2"/>'
            '<path d="M7.5 4v16M16.5 4v16M3.5 9h4M3.5 15h4M16.5 9h4M16.5 15h4M7.5 12h9"/>',
    "clapper": '<path d="M4 10h16v8.5a1.5 1.5 0 0 1-1.5 1.5h-13A1.5 1.5 0 0 1 4 18.5z"/>'
               '<path d="m4 10-.6-3.1 15.2-3 .6 3.1z"/><path d="m8.3 6 2 3M13.2 5l2 3"/>',
    "gear": '<circle cx="12" cy="12" r="3"/>'
            '<path d="M10.3 3.5h3.4l.5 2.4 1.6.9 2.3-.8 1.7 2.9-1.8 1.6v1.9l1.8 1.6-1.7 2.9-2.3-.8-1.6.9-.5 2.4h-3.4'
            'l-.5-2.4-1.6-.9-2.3.8-1.7-2.9 1.8-1.6v-1.9L4.2 8.9l1.7-2.9 2.3.8 1.6-.9z"/>',
    "info": f'<circle cx="12" cy="12" r="9"/><path d="M12 11v5.5"/><circle cx="12" cy="7.9" r="1.1" {_F}/>',
    "x": '<path d="M6.5 6.5l11 11M17.5 6.5l-11 11"/>',
    "left": '<path d="M14.5 5.5 8 12l6.5 6.5"/>',
    "right": '<path d="M9.5 5.5 16 12l-6.5 6.5"/>',
    "down": '<path d="M6.5 9.5 12 15l5.5-5.5"/>',
    "trash": '<path d="M4.5 7h15M9.5 7V4.8h5V7M6.5 7l.9 12.2a1 1 0 0 0 1 .8h7.2a1 1 0 0 0 1-.8L17.5 7M10 11v5.5M14 11v5.5"/>',
    "home": '<path d="M4 11 12 4.5l8 6.5"/><path d="M6.2 9.4V19.5h11.6V9.4"/><path d="M10 19.5v-5h4v5"/>',
    "grid": '<rect x="4" y="4" width="6.5" height="6.5" rx="1.4"/><rect x="13.5" y="4" width="6.5" height="6.5" rx="1.4"/>'
            '<rect x="4" y="13.5" width="6.5" height="6.5" rx="1.4"/><rect x="13.5" y="13.5" width="6.5" height="6.5" rx="1.4"/>',
    "rows": '<path d="M4 6.5h16M4 12h16M4 17.5h16"/>',
    "plus": '<path d="M12 5v14M5 12h14"/>',
    "edit": '<path d="M4.5 19.5h4l10.3-10.3a2 2 0 0 0 0-2.8l-1.2-1.2a2 2 0 0 0-2.8 0L4.5 15.5z"/><path d="m13.5 6.5 4 4"/>',
    "undo": '<path d="M8.5 5.5 4 10l4.5 4.5"/><path d="M4 10h10a5.5 5.5 0 0 1 0 11h-3"/>',
    "sliders": '<path d="M4 6.5h9M17.5 6.5H20M4 12h3M11.5 12H20M4 17.5h11M19.5 17.5H20"/>'
               '<circle cx="15.2" cy="6.5" r="2"/><circle cx="9.2" cy="12" r="2"/><circle cx="17.5" cy="17.5" r="2"/>',
    "star": f'<path d="m12 3.8 2.5 5.2 5.7.8-4.1 4 1 5.6-5.1-2.7-5.1 2.7 1-5.6-4.1-4 5.7-.8z" {_F}/>',
    "check": '<path d="m5 12.5 4.5 4.5L19 7.5"/>',
    "warning": '<path d="M12 4 2.8 19.5h18.4z"/><path d="M12 10v4.5"/>'
               f'<circle cx="12" cy="17" r="1" {_F}/>',
    "disk": '<rect x="3.5" y="6" width="17" height="12" rx="2"/><path d="M7 14.5h4"/>'
            f'<circle cx="16.5" cy="14.5" r="1.1" {_F}/>',
    "clock": '<circle cx="12" cy="12" r="8.5"/><path d="M12 7.5V12l3 2"/>',
    "audio": '<path d="M4.5 9.5h3l4.5-4v13l-4.5-4h-3z"/><path d="M15.5 9a4 4 0 0 1 0 6M18 6.5a7.5 7.5 0 0 1 0 11"/>',
    "subtitles": '<rect x="3.5" y="5.5" width="17" height="13" rx="2"/><path d="M7 14.5h4M13.5 14.5H17M7 11h10"/>',
    "external": '<path d="M13.5 4.5h6v6M19.5 4.5l-8 8"/><path d="M17.5 13.5v5a1 1 0 0 1-1 1h-11a1 1 0 0 1-1-1v-11a1 1 0 0 1 1-1h5"/>',
    "phone": '<rect x="6.5" y="2.8" width="11" height="18.4" rx="2.4"/><path d="M10.5 18h3"/>',
    "usb": '<rect x="7" y="9" width="10" height="12" rx="2"/><path d="M9 9V4h6v5"/><path d="M11 6.2h.01M13 6.2h.01"/>',
    "eye": '<path d="M2.5 12S6 5.5 12 5.5 21.5 12 21.5 12 18 18.5 12 18.5 2.5 12 2.5 12z"/><circle cx="12" cy="12" r="3"/>',
    "user": '<circle cx="12" cy="8.5" r="3.8"/><path d="M4.8 20a7.2 7.2 0 0 1 14.4 0"/>',
}


def _svg(name: str, color: str) -> bytes:
    body = _SHAPES[name].replace("{c}", color)
    return (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24" fill="none" stroke="{color}" '
            f'stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round">{body}</svg>').encode()


_cleanups: list = []


def on_cleanup(fn) -> None:
    """Altre immagini tenute in memoria da svuotare insieme alle icone (stessa ragione)."""
    _cleanups.append(fn)


def clear_cache() -> None:
    """Le icone in memoria vanno via prima dell'applicazione Qt: distrutte dopo, la fanno
    andare in crash all'uscita."""
    pixmap.cache_clear()
    for fn in _cleanups:
        fn()


def _on_first_use() -> None:
    import atexit
    from PySide6.QtCore import QCoreApplication
    atexit.register(clear_cache)                 # prima che Python distrugga l'applicazione
    app = QCoreApplication.instance()
    if app is not None:
        app.aboutToQuit.connect(clear_cache)     # e alla chiusura normale dell'app


_registered = False


@lru_cache(maxsize=512)
def pixmap(name: str, color: str, size: int = 18, ratio: float = 2.0) -> QPixmap:
    """L'icona come immagine nitida (disegnata al doppio della dimensione)."""
    global _registered
    if not _registered:
        _registered = True
        _on_first_use()
    px = max(1, round(size * ratio))
    pm = QPixmap(px, px)
    pm.fill(Qt.GlobalColor.transparent)
    renderer = QSvgRenderer(QByteArray(_svg(name, color)))
    p = QPainter(pm)
    p.setRenderHint(QPainter.RenderHint.Antialiasing)
    renderer.render(p, QRectF(0, 0, px, px))
    p.end()
    pm.setDevicePixelRatio(ratio)
    return pm


def icon(name: str, color: str, disabled: str | None = "#55525f", size: int = 18) -> QIcon:
    """QIcon con il colore normale e quello per il pulsante disattivato."""
    ic = QIcon()
    ic.addPixmap(pixmap(name, color, size), QIcon.Mode.Normal)
    ic.addPixmap(pixmap(name, color, size), QIcon.Mode.Active)
    if disabled:
        ic.addPixmap(pixmap(name, disabled, size), QIcon.Mode.Disabled)
    return ic


def names() -> list[str]:
    return list(_SHAPES)


def set_icon(button, name: str, color: str, on_color: str | None = None, size: int = 16) -> None:
    """Mette l'icona a un pulsante; per quelli a interruttore, on_color quando è attivo."""
    ic = icon(name, color, size=size)
    if on_color:
        ic.addPixmap(pixmap(name, on_color, size), QIcon.Mode.Normal, QIcon.State.On)
        ic.addPixmap(pixmap(name, on_color, size), QIcon.Mode.Active, QIcon.State.On)
    button.setIcon(ic)
    button.setIconSize(QSize(size, size))
    spaced(button, button.text())


def spaced(button, text: str) -> None:
    """Il testo di un pulsante con icona, staccato un poco dall'icona."""
    text = text.strip()
    button.setText(f"  {text}" if text and not button.icon().isNull() else text)
