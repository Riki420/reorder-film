"""Prima configurazione guidata: benvenuto, chiave TMDb, cartella dei film e via."""

from __future__ import annotations

from pathlib import Path

from PySide6.QtCore import Qt, QUrl
from PySide6.QtGui import QDesktopServices, QPainter
from PySide6.QtWidgets import (QDialog, QFileDialog, QHBoxLayout, QLabel, QLineEdit, QPushButton, QStackedWidget,
                               QVBoxLayout, QWidget)

from ..config import Settings
from ..tmdb import TMDbClient
from . import theme
from .icons import set_icon
from .theme import c
from .widgets import logo_pixmap
from .workers import CallWorker, start_thread

TMDB_API_PAGE = "https://www.themoviedb.org/settings/api"
STEPS = ("Benvenuto", "Chiave TMDb", "Cartella", "Pronti")


class _Dots(QWidget):
    """I passaggi in alto: quello attuale in oro, quelli fatti pieni."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.step = 0
        self.setFixedHeight(34)

    def paintEvent(self, _event) -> None:  # noqa: N802
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        n = len(STEPS)
        w = self.width() / n
        f = p.font()
        f.setPixelSize(11)
        p.setFont(f)
        for i, name in enumerate(STEPS):
            x = int(i * w)
            color = theme.GOLD if i == self.step else (theme.TEXT if i < self.step else theme.MUTED)
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(c(color, 255 if i <= self.step else 90))
            p.drawRoundedRect(x + 4, 4, int(w) - 8, 4, 2, 2)
            p.setPen(c(color))
            p.drawText(x + 4, 12, int(w) - 8, 20, Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter,
                       f"{i + 1}. {name}")


class WelcomeWizard(QDialog):
    """Quattro passaggi; alla fine `folder` è la cartella scelta e la chiave è salvata."""

    def __init__(self, settings: Settings, parent: QWidget | None = None):
        super().__init__(parent)
        self.settings = settings
        self.folder: Path | None = None
        self._worker = None
        self.setWindowTitle("Benvenuto in Reorder Film")
        self.setMinimumSize(640, 520)

        lay = QVBoxLayout(self)
        lay.setContentsMargins(34, 26, 34, 26)
        lay.setSpacing(16)
        self.dots = _Dots(self)
        lay.addWidget(self.dots)
        self.pages = QStackedWidget()
        lay.addWidget(self.pages, 1)
        nav = QHBoxLayout()
        self.back_btn = QPushButton("Indietro", objectName="ghostButton")
        set_icon(self.back_btn, "left", theme.TEXT)
        self.back_btn.clicked.connect(lambda: self.go(self.pages.currentIndex() - 1))
        self.next_btn = QPushButton("Iniziamo", objectName="goldButton")
        self.next_btn.setMinimumWidth(170)
        self.next_btn.setDefault(True)
        self.next_btn.clicked.connect(self._next)
        nav.addWidget(self.back_btn)
        nav.addStretch(1)
        nav.addWidget(self.next_btn)
        lay.addLayout(nav)

        self.pages.addWidget(self._page_welcome())
        self.pages.addWidget(self._page_key())
        self.pages.addWidget(self._page_folder())
        self.pages.addWidget(self._page_ready())
        self.go(0)

    # ------------------------------------------------------------- pagine
    @staticmethod
    def _title(text: str, sub: str) -> QWidget:
        box = QWidget()
        v = QVBoxLayout(box)
        v.setContentsMargins(0, 0, 0, 0)
        v.setSpacing(6)
        t = QLabel(text)
        t.setFont(theme.display_font(28))
        v.addWidget(t)
        s = QLabel(sub, objectName="muted")
        s.setWordWrap(True)
        v.addWidget(s)
        return box

    def _page_welcome(self) -> QWidget:
        page = QWidget()
        v = QVBoxLayout(page)
        v.setSpacing(18)
        logo = QLabel()
        logo.setPixmap(logo_pixmap(96))
        v.addWidget(logo, 0, Qt.AlignmentFlag.AlignLeft)
        v.addWidget(self._title("Benvenuto in sala!",
                                "Reorder Film riconosce i tuoi film e le tue serie, dà loro il nome giusto, li "
                                "mette in ordine sul disco e te li mostra come al cinema."))
        points = QLabel(
            "<p style='line-height:160%'>In tre passaggi:<br>"
            "<b>1.</b> una chiave gratuita di The Movie Database, per titoli, locandine e trame;<br>"
            "<b>2.</b> la cartella con i tuoi film (anche su un hard disk esterno);<br>"
            "<b>3.</b> la prima analisi. Nessun file viene toccato senza il tuo «Ciak, si gira!».</p>")
        points.setTextFormat(Qt.TextFormat.RichText)
        points.setWordWrap(True)
        v.addWidget(points)
        v.addStretch(1)
        return page

    def _page_key(self) -> QWidget:
        page = QWidget()
        v = QVBoxLayout(page)
        v.setSpacing(14)
        v.addWidget(self._title("La chiave di TMDb",
                                "Serve per riconoscere i titoli. È gratuita e si richiede una volta sola."))
        steps = QLabel(
            "<ol style='margin-left:-20px; line-height:160%'>"
            "<li>Crea un account gratuito su <b>themoviedb.org</b></li>"
            "<li>Vai su <i>Impostazioni → API</i> e richiedi una chiave (uso personale)</li>"
            "<li>Copia la <b>Chiave API</b> o il <b>Token di accesso in lettura</b> e incollalo qui sotto</li></ol>")
        steps.setTextFormat(Qt.TextFormat.RichText)
        steps.setWordWrap(True)
        v.addWidget(steps)
        open_btn = QPushButton("Apri la pagina delle chiavi TMDb", objectName="ghostButton")
        set_icon(open_btn, "external", theme.TEXT)
        open_btn.clicked.connect(lambda: QDesktopServices.openUrl(QUrl(TMDB_API_PAGE)))
        v.addWidget(open_btn, 0, Qt.AlignmentFlag.AlignLeft)
        self.key_edit = QLineEdit(self.settings.api_key)
        self.key_edit.setPlaceholderText("Incolla qui la chiave…")
        self.key_edit.returnPressed.connect(self._next)
        v.addWidget(self.key_edit)
        self.key_status = QLabel("")
        self.key_status.setWordWrap(True)
        v.addWidget(self.key_status)
        v.addStretch(1)
        return page

    def _page_folder(self) -> QWidget:
        page = QWidget()
        v = QVBoxLayout(page)
        v.setSpacing(14)
        v.addWidget(self._title("Dove sono i tuoi film?",
                                "Scegli la cartella principale: l'app guarda anche nelle sottocartelle. "
                                "Va bene anche un intero hard disk esterno, per esempio E:\\."))
        row = QHBoxLayout()
        self.folder_edit = QLineEdit(self.settings.last_folder or "")
        self.folder_edit.setPlaceholderText("es.  E:\\")
        self.folder_edit.textChanged.connect(lambda _t: self._check_folder())
        row.addWidget(self.folder_edit, 1)
        browse = QPushButton("Sfoglia…")
        set_icon(browse, "folder", theme.TEXT)
        browse.clicked.connect(self._browse)
        row.addWidget(browse)
        v.addLayout(row)
        self.folder_status = QLabel("", objectName="muted")
        self.folder_status.setWordWrap(True)
        v.addWidget(self.folder_status)
        v.addStretch(1)
        return page

    def _page_ready(self) -> QWidget:
        page = QWidget()
        v = QVBoxLayout(page)
        v.setSpacing(14)
        v.addWidget(self._title("Tutto pronto!",
                                "Premi «Analizza ora»: l'app riconosce titoli e serie e scarica le locandine. "
                                "La prima volta ci vuole qualche minuto, le volte dopo pochi secondi."))
        self.ready_label = QLabel("")
        self.ready_label.setTextFormat(Qt.TextFormat.RichText)
        self.ready_label.setWordWrap(True)
        v.addWidget(self.ready_label)
        tips = QLabel(
            "<p style='line-height:160%; color:#8e8a9c'>Dopo l'analisi: un clic su una locandina apre la "
            "scheda; in <b>Riorganizza</b> vedi dove finirà ogni file e con «Ciak, si gira!» li sistemi; "
            "<b>Modalità TV</b> mostra la collezione a schermo intero.</p>")
        tips.setTextFormat(Qt.TextFormat.RichText)
        tips.setWordWrap(True)
        v.addWidget(tips)
        v.addStretch(1)
        return page

    # ---------------------------------------------------------- navigazione
    def go(self, index: int) -> None:
        index = max(0, min(self.pages.count() - 1, index))
        self.pages.setCurrentIndex(index)
        self.dots.step = index
        self.dots.update()
        self.back_btn.setVisible(index > 0)
        self.next_btn.setText(("Iniziamo", "Verifica e continua", "Continua", "Analizza ora")[index])
        self.next_btn.setEnabled(True)
        if index == 2:
            self._check_folder()
        if index == 3:
            self.ready_label.setText(f"Cartella: <b>{self.folder}</b><br>Chiave TMDb: "
                                     f"<span style='color:{theme.GREEN}'>✓ verificata</span>")

    def _next(self) -> None:
        index = self.pages.currentIndex()
        if index == 1:
            self._verify_key()
        elif index == 2:
            if self._check_folder():
                self.go(3)
        elif index == 3:
            self.settings.last_folder = str(self.folder)
            self.settings.save()
            self.accept()
        else:
            self.go(index + 1)

    def _verify_key(self) -> None:
        key = self.key_edit.text().strip()
        if not key:
            self._key_status("Incolla la chiave per continuare.", theme.RED)
            return
        self.next_btn.setEnabled(False)
        self._key_status("Verifica in corso…", theme.GOLD)
        self._pending_key = key
        self._worker = CallWorker(TMDbClient(key).validate)
        self._worker.result.connect(self._key_ok)
        self._worker.error.connect(self._key_fail)
        start_thread(self._worker)

    def _key_ok(self, _result=None) -> None:
        self.settings.api_key = self._pending_key
        self.settings.save()
        self._key_status("✓ Chiave valida", theme.GREEN)
        self.go(2)

    def _key_fail(self, message: str) -> None:
        self.next_btn.setEnabled(True)
        self._key_status(f"✖ {message}", theme.RED)

    def _key_status(self, text: str, color: str) -> None:
        self.key_status.setText(text)
        self.key_status.setStyleSheet(f"color: {color};")

    def _browse(self) -> None:
        folder = QFileDialog.getExistingDirectory(self, "Scegli la cartella dei film", self.folder_edit.text())
        if folder:
            self.folder_edit.setText(folder.replace("/", "\\"))

    def _check_folder(self) -> bool:
        text = self.folder_edit.text().strip().strip('"')
        ok = bool(text) and Path(text).is_dir()
        self.folder = Path(text) if ok else None
        if self.pages.currentIndex() == 2:
            self.next_btn.setEnabled(ok)
        if not text:
            self.folder_status.setText("Scrivi il percorso o premi «Sfoglia…».")
        elif not ok:
            self.folder_status.setText("Questa cartella non esiste (o il disco non è collegato).")
        else:
            self.folder_status.setText("✓ Cartella trovata.")
        return ok
