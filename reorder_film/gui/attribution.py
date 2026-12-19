"""Attribuzione TMDb richiesta dai termini d'uso dell'API (par. 3).

Il logo è quello ufficiale, non modificato, scaricato da
https://www.themoviedb.org/about/logos-attribution (variante "blue_short").
"""

from __future__ import annotations

from PySide6.QtCore import QByteArray, QRectF, QSize, Qt, QUrl, Signal
from PySide6.QtGui import QDesktopServices, QPainter, QPixmap
from PySide6.QtSvg import QSvgRenderer
from PySide6.QtWidgets import QDialog, QHBoxLayout, QLabel, QPushButton, QVBoxLayout, QWidget

from .icons import on_cleanup

from .. import APP_NAME, APP_VERSION
from . import theme
from .widgets import logo_pixmap

TMDB_SITE = "https://www.themoviedb.org"
TMDB_TERMS = "https://www.themoviedb.org/api-terms-of-use"

# Testo richiesto dal par. 3 dei termini d'uso (originale inglese) e traduzione
NOTICE_EN = ("This program uses TMDB and the TMDB APIs but is not endorsed, certified, "
             "or otherwise approved by TMDB.")
NOTICE_IT = ("Questo programma usa TMDB e le API di TMDB ma non è approvato, certificato "
             "o altrimenti autorizzato da TMDB.")

TMDB_LOGO_SVG = '<svg xmlns="http://www.w3.org/2000/svg" xmlns:xlink="http://www.w3.org/1999/xlink" viewBox="0 0 273.42 35.52"><defs><style>.cls-1{fill:url(#linear-gradient);}</style><linearGradient id="linear-gradient" y1="17.76" x2="273.42" y2="17.76" gradientUnits="userSpaceOnUse"><stop offset="0" stop-color="#90cea1"/><stop offset="0.56" stop-color="#3cbec9"/><stop offset="1" stop-color="#00b3e5"/></linearGradient></defs><title>Asset 3</title><g id="Layer_2" data-name="Layer 2"><g id="Layer_1-2" data-name="Layer 1"><path class="cls-1" d="M191.85,35.37h63.9A17.67,17.67,0,0,0,273.42,17.7h0A17.67,17.67,0,0,0,255.75,0h-63.9A17.67,17.67,0,0,0,174.18,17.7h0A17.67,17.67,0,0,0,191.85,35.37ZM10.1,35.42h7.8V6.92H28V0H0v6.9H10.1Zm28.1,0H46V8.25h.1L55.05,35.4h6L70.3,8.25h.1V35.4h7.8V0H66.45l-8.2,23.1h-.1L50,0H38.2ZM89.14.12h11.7a33.56,33.56,0,0,1,8.08,1,18.52,18.52,0,0,1,6.67,3.08,15.09,15.09,0,0,1,4.53,5.52,18.5,18.5,0,0,1,1.67,8.25,16.91,16.91,0,0,1-1.62,7.58,16.3,16.3,0,0,1-4.38,5.5,19.24,19.24,0,0,1-6.35,3.37,24.53,24.53,0,0,1-7.55,1.15H89.14Zm7.8,28.2h4a21.66,21.66,0,0,0,5-.55A10.58,10.58,0,0,0,110,26a8.73,8.73,0,0,0,2.68-3.35,11.9,11.9,0,0,0,1-5.08,9.87,9.87,0,0,0-1-4.52,9.17,9.17,0,0,0-2.63-3.18A11.61,11.61,0,0,0,106.22,8a17.06,17.06,0,0,0-4.68-.63h-4.6ZM133.09.12h13.2a32.87,32.87,0,0,1,4.63.33,12.66,12.66,0,0,1,4.17,1.3,7.94,7.94,0,0,1,3,2.72,8.34,8.34,0,0,1,1.15,4.65,7.48,7.48,0,0,1-1.67,5,9.13,9.13,0,0,1-4.43,2.82V17a10.28,10.28,0,0,1,3.18,1,8.51,8.51,0,0,1,2.45,1.85,7.79,7.79,0,0,1,1.57,2.62,9.16,9.16,0,0,1,.55,3.2,8.52,8.52,0,0,1-1.2,4.68,9.32,9.32,0,0,1-3.1,3A13.38,13.38,0,0,1,152.32,35a22.5,22.5,0,0,1-4.73.5h-14.5Zm7.8,14.15h5.65a7.65,7.65,0,0,0,1.78-.2,4.78,4.78,0,0,0,1.57-.65,3.43,3.43,0,0,0,1.13-1.2,3.63,3.63,0,0,0,.42-1.8A3.3,3.3,0,0,0,151,8.6a3.42,3.42,0,0,0-1.23-1.13A6.07,6.07,0,0,0,148,6.9a9.9,9.9,0,0,0-1.85-.18h-5.3Zm0,14.65h7a8.27,8.27,0,0,0,1.83-.2,4.67,4.67,0,0,0,1.67-.7,3.93,3.93,0,0,0,1.23-1.3,3.8,3.8,0,0,0,.47-1.95,3.16,3.16,0,0,0-.62-2,4,4,0,0,0-1.58-1.18,8.23,8.23,0,0,0-2-.55,15.12,15.12,0,0,0-2.05-.15h-5.9Z"/></g></g></svg>'

_cache: dict[int, QPixmap] = {}
on_cleanup(_cache.clear)  # anche questi via prima dell'applicazione Qt


def tmdb_logo_pixmap(height: int, dpr: float = 2.0) -> QPixmap:
    """Logo ufficiale alla altezza indicata (proporzioni originali, colori originali)."""
    key = height
    if key in _cache:
        return _cache[key]
    renderer = QSvgRenderer(QByteArray(TMDB_LOGO_SVG.encode("utf-8")))
    vb = renderer.viewBoxF()
    width = round(height * vb.width() / vb.height())
    pm = QPixmap(QSize(round(width * dpr), round(height * dpr)))
    pm.fill(Qt.GlobalColor.transparent)
    p = QPainter(pm)
    p.setRenderHint(QPainter.RenderHint.Antialiasing)
    renderer.render(p, QRectF(0, 0, pm.width(), pm.height()))
    p.end()
    pm.setDevicePixelRatio(dpr)
    _cache[key] = pm
    return pm


class TmdbBadge(QWidget):
    """Piccolo "Dati e locandine: [logo TMDB]" sempre visibile; clic = Informazioni."""

    clicked = Signal()

    def __init__(self, parent: QWidget | None = None):
        super().__init__(parent)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setToolTip(NOTICE_IT + "\n\nClic per i dettagli")
        lay = QHBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(8)
        text = QLabel("Dati e locandine:")
        text.setObjectName("muted")
        text.setStyleSheet("font-size: 11px;")
        logo = QLabel()
        logo.setPixmap(tmdb_logo_pixmap(11))
        lay.addWidget(text)
        lay.addWidget(logo)

    def mouseReleaseEvent(self, event) -> None:  # noqa: N802
        if event.button() == Qt.MouseButton.LeftButton:
            self.clicked.emit()
        super().mouseReleaseEvent(event)


def notice_widget(parent: QWidget | None = None) -> QWidget:
    """Logo + avviso completo, per Impostazioni e Informazioni."""
    box = QWidget(parent)
    lay = QVBoxLayout(box)
    lay.setContentsMargins(0, 0, 0, 0)
    lay.setSpacing(8)
    logo = QLabel()
    logo.setPixmap(tmdb_logo_pixmap(16))
    lay.addWidget(logo)
    text = QLabel(
        f"{NOTICE_IT}<br><span style='color:{theme.MUTED}; font-size:11px'><i>{NOTICE_EN}</i></span>"
    )
    text.setTextFormat(Qt.TextFormat.RichText)
    text.setWordWrap(True)
    text.setStyleSheet("font-size: 12px;")
    lay.addWidget(text)
    return box


class AboutDialog(QDialog):
    def __init__(self, parent: QWidget | None = None):
        super().__init__(parent)
        self.setWindowTitle(f"Informazioni su {APP_NAME}")
        self.setMinimumWidth(520)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(28, 24, 28, 24)
        lay.setSpacing(14)

        head = QHBoxLayout()
        logo = QLabel()
        logo.setPixmap(logo_pixmap(56))
        head.addWidget(logo)
        titles = QVBoxLayout()
        t = QLabel(APP_NAME.upper())
        t.setFont(theme.display_font(24))
        v = QLabel(f"Versione {APP_VERSION}  ·  rinomina e organizza la tua collezione di film")
        v.setObjectName("muted")
        titles.addWidget(t)
        titles.addWidget(v)
        head.addLayout(titles, 1)
        lay.addLayout(head)

        sec = QLabel("FONTE DEI DATI")
        sec.setObjectName("sectionTitle")
        lay.addWidget(sec)
        lay.addWidget(notice_widget(self))
        info = QLabel(
            "Titoli, anni, generi, trame e locandine provengono da The Movie Database (TMDB) "
            "e vengono scaricati con la <b>tua</b> chiave API personale, per uso non commerciale.<br><br>"
            "Come chiedono i termini di TMDB, i dati salvati sul tuo PC scadono dopo 6 mesi "
            "e vengono riscaricati quando servono."
        )
        info.setTextFormat(Qt.TextFormat.RichText)
        info.setWordWrap(True)
        info.setStyleSheet("color: #cfcbd8;")
        lay.addWidget(info)

        links = QHBoxLayout()
        site = QPushButton("themoviedb.org  ↗", objectName="ghostButton")
        site.clicked.connect(lambda: QDesktopServices.openUrl(QUrl(TMDB_SITE)))
        terms = QPushButton("Termini d'uso dell'API  ↗", objectName="ghostButton")
        terms.clicked.connect(lambda: QDesktopServices.openUrl(QUrl(TMDB_TERMS)))
        links.addWidget(site)
        links.addWidget(terms)
        licenses = QPushButton("Licenze di terze parti", objectName="ghostButton")
        licenses.clicked.connect(lambda: LicensesDialog(self).exec())
        links.addWidget(licenses)
        links.addStretch(1)
        lay.addLayout(links)

        close = QPushButton("Chiudi", objectName="goldButton")
        close.setDefault(True)
        close.clicked.connect(self.accept)
        row = QHBoxLayout()
        row.addStretch(1)
        row.addWidget(close)
        lay.addLayout(row)


def licenses_text() -> str:
    """LICENZE.txt: dentro l'exe (accanto ai file estratti) o nella cartella del progetto."""
    import sys
    from pathlib import Path
    base = Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parents[2]))
    for path in (base / "LICENZE.txt", Path(sys.executable).parent / "LICENZE.txt"):
        try:
            return path.read_text(encoding="utf-8")
        except OSError:
            continue
    return "Il file LICENZE.txt non è stato trovato."


class LicensesDialog(QDialog):
    """Componenti di terze parti e testo delle loro licenze."""

    def __init__(self, parent: QWidget | None = None):
        from PySide6.QtWidgets import QPlainTextEdit
        super().__init__(parent)
        self.setWindowTitle("Licenze di terze parti")
        self.resize(760, 620)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(22, 20, 22, 20)
        self.text = QPlainTextEdit(licenses_text())
        self.text.setReadOnly(True)
        self.text.setStyleSheet("font-family: Consolas, monospace; font-size: 12px;")
        lay.addWidget(self.text, 1)
        close = QPushButton("Chiudi", objectName="goldButton")
        close.clicked.connect(self.accept)
        row = QHBoxLayout()
        row.addStretch(1)
        row.addWidget(close)
        lay.addLayout(row)
