"""Prima configurazione guidata: benvenuto, chiave TMDb, cartella dei film e via."""

from __future__ import annotations

from pathlib import Path

import sys

from PySide6.QtCore import Qt, QUrl
from PySide6.QtGui import QDesktopServices, QGuiApplication, QPainter
from PySide6.QtWidgets import (QDialog, QFileDialog, QFrame, QGridLayout, QHBoxLayout, QLabel, QLineEdit,
                               QPushButton, QStackedWidget, QVBoxLayout, QWidget)

from ..config import Settings
from ..tmdb import TMDbClient, find_api_key
from . import theme
from .icons import set_icon
from .theme import c
from .widgets import logo_pixmap
from .workers import CallWorker, start_thread

TMDB_API_PAGE = "https://www.themoviedb.org/settings/api"
TMDB_SIGNUP_PAGE = "https://www.themoviedb.org/signup"
GUIDE_NAME = "Guida chiave TMDb.pdf"

# I testi da mettere nel modulo di richiesta della chiave (i nomi dei campi come su TMDb)
FORM_TEXTS = (
    ("Nome Applicazione", "Reorder Film"),
    ("URL Applicazione", "http://localhost"),
    ("Sommario Applicazione", "Personal desktop app to organize my own movie collection: it shows titles, "
                            "posters and plots from TMDB for the video files on my hard disk. "
                            "Non-commercial, personal use only."),
)


def guide_path() -> Path | None:
    """La guida illustrata: accanto all'exe, dentro l'exe o nella cartella del progetto."""
    places = [Path(sys.executable).parent / GUIDE_NAME]
    if getattr(sys, "_MEIPASS", None):
        places.append(Path(sys._MEIPASS) / "docs" / GUIDE_NAME)
    places.append(Path(__file__).resolve().parents[2] / "docs" / GUIDE_NAME)
    return next((p for p in places if p.is_file()), None)


def open_guide() -> bool:
    path = guide_path()
    if path is None:
        QDesktopServices.openUrl(QUrl(TMDB_API_PAGE))
        return False
    return QDesktopServices.openUrl(QUrl.fromLocalFile(str(path)))
STEPS = ("Benvenuto", "Chiave TMDb", "Cartella", "Pronti")



def key_from_file(parent=None) -> str | None:
    """Fa scegliere un file di testo e ci cerca una chiave TMDb. None se si annulla,
    "" se il file non ne contiene."""
    path, _f = QFileDialog.getOpenFileName(parent, "Il file con la chiave TMDb", "",
                                          "File di testo (*.txt);;Tutti i file (*)")
    if not path:
        return None
    try:
        with open(path, encoding="utf-8-sig", errors="replace") as f:
            text = f.read(5000)
    except OSError:
        return ""
    for line in text.splitlines():            # anche con un'intestazione o due righe di spiegazione
        key = find_api_key(line)
        if key:
            return key
    return find_api_key(text) or ""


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
        self.setMinimumSize(660, 700)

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

    def _step(self, number: int, title: str, text: str, button: QPushButton | None = None) -> QFrame:
        box = QFrame(objectName="wizardStep")
        h = QHBoxLayout(box)
        h.setContentsMargins(14, 10, 14, 10)
        h.setSpacing(14)
        num = QLabel(str(number), objectName="wizardNumber")
        num.setFixedSize(30, 30)
        num.setAlignment(Qt.AlignmentFlag.AlignCenter)
        h.addWidget(num, 0, Qt.AlignmentFlag.AlignTop)
        col = QVBoxLayout()
        col.setSpacing(2)
        head = QLabel(f"<b>{title}</b>")
        head.setTextFormat(Qt.TextFormat.RichText)
        col.addWidget(head)
        body = QLabel(text, objectName="muted")
        body.setWordWrap(True)
        body.setTextFormat(Qt.TextFormat.RichText)
        col.addWidget(body)
        h.addLayout(col, 1)
        if button is not None:
            h.addWidget(button, 0, Qt.AlignmentFlag.AlignVCenter)
        return box

    def _page_key(self) -> QWidget:
        page = QWidget()
        v = QVBoxLayout(page)
        v.setSpacing(10)
        v.addWidget(self._title("La chiave di TMDb",
                                "Serve per riconoscere i titoli. È gratuita, ci vogliono circa 5 minuti e si "
                                "fa una volta sola."))
        guide = QPushButton("Guida illustrata (PDF)", objectName="ghostButton")
        set_icon(guide, "info", theme.TEXT)
        guide.setToolTip("Ogni passaggio con le immagini: dove cliccare e cosa scrivere")
        guide.clicked.connect(open_guide)
        v.addWidget(guide, 0, Qt.AlignmentFlag.AlignLeft)

        signup = QPushButton("Apri TMDb")
        set_icon(signup, "external", theme.TEXT)
        signup.clicked.connect(lambda: QDesktopServices.openUrl(QUrl(TMDB_SIGNUP_PAGE)))
        v.addWidget(self._step(1, "Crea l'account gratuito",
                               "Il modo più semplice: <i>Continue with Google</i>, oppure <i>Email me a sign-in "
                               "link</i> (ti arriva un'email con un link, niente password).", signup))
        request = QPushButton("Pagina API")
        set_icon(request, "external", theme.TEXT)
        request.clicked.connect(lambda: QDesktopServices.openUrl(QUrl(TMDB_API_PAGE)))
        v.addWidget(self._step(2, "Richiedi la chiave",
                               "<i>Impostazioni → API → + Creare</i>; rispondi <i>Yes</i> (uso personale) e "
                               "conferma. Nel modulo copia questi testi; i tuoi dati li scrivi tu, poi "
                               "<i>Subscribe</i>:", request))
        texts = QGridLayout()
        texts.setContentsMargins(58, 0, 0, 0)
        texts.setHorizontalSpacing(10)
        texts.setVerticalSpacing(4)
        self.copy_buttons: list[QPushButton] = []
        for row, (label, value) in enumerate(FORM_TEXTS):
            name = QLabel(label, objectName="muted")
            shown = QLabel(value if len(value) < 46 else value[:44] + "…")
            shown.setToolTip(value)
            copy = QPushButton("Copia", objectName="ghostButton")
            copy.setCursor(Qt.CursorShape.PointingHandCursor)
            copy.clicked.connect(lambda _c=False, val=value, b=copy: self._copy(val, b))
            self.copy_buttons.append(copy)
            texts.addWidget(name, row, 0)
            texts.addWidget(shown, row, 1)
            texts.addWidget(copy, row, 2)
        texts.setColumnStretch(1, 1)
        v.addLayout(texts)
        v.addWidget(self._step(3, "Copia la chiave",
                               "Nella pagina API copia la <b>Chiave API</b> (o l'<b>API Read Access Token</b>, "
                               "va bene anche quello): l'app se ne accorge da sola e la inserisce qui sotto."))
        self.key_edit = QLineEdit(self.settings.api_key)
        self.key_edit.setPlaceholderText("La chiave comparirà qui (oppure incollala con Ctrl+V)")
        self.key_edit.returnPressed.connect(self._next)
        key_row = QHBoxLayout()
        key_row.addWidget(self.key_edit, 1)
        from_file = QPushButton("Carica da file…", objectName="ghostButton")
        from_file.setToolTip("Hai già la chiave in un file di testo (per esempio su una chiavetta)? Sceglilo qui")
        from_file.clicked.connect(self._key_from_file)
        key_row.addWidget(from_file)
        v.addLayout(key_row)
        self.key_status = QLabel("")
        self.key_status.setWordWrap(True)
        v.addWidget(self.key_status)
        v.addStretch(1)
        # la chiave copiata dalla pagina di TMDb: la si prende dagli appunti
        clipboard = QGuiApplication.clipboard()
        if clipboard is not None:
            clipboard.dataChanged.connect(self._clipboard_changed)
        return page

    def _key_from_file(self) -> None:
        key = key_from_file(self)
        if key is None:
            return
        if not key:
            self._key_status("✖ In quel file non c'è una chiave TMDb.", theme.RED)
            return
        self.key_edit.setText(key)
        self._key_status("✓ Chiave trovata nel file: la verifico…", theme.GOLD)
        self._verify_key()

    def _copy(self, value: str, button: QPushButton) -> None:
        clipboard = QGuiApplication.clipboard()
        if clipboard is not None:
            self._own_copy = value
            clipboard.setText(value)
        for b in self.copy_buttons:
            b.setText("Copia")
        button.setText("✓ Copiato")

    def _clipboard_changed(self) -> None:
        """Appena l'utente copia la chiave da TMDb, la si mette nella casella e la si verifica."""
        if self.pages.currentIndex() != 1 or not self.isVisible():
            return
        clipboard = QGuiApplication.clipboard()
        text = clipboard.text() if clipboard is not None else ""
        if text == getattr(self, "_own_copy", None):
            return  # è uno dei testi del modulo copiati con «Copia»
        key = find_api_key(text)
        if key and key != self.key_edit.text().strip():
            self.key_edit.setText(key)
            self._key_status("✓ Chiave trovata negli appunti: la verifico…", theme.GOLD)
            self._verify_key()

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
        if index == 1 and not self.key_edit.text().strip():
            # copiata prima di arrivare qui? la si prende subito
            clipboard = QGuiApplication.clipboard()
            key = find_api_key(clipboard.text() if clipboard is not None else "")
            if key:
                self.key_edit.setText(key)
                self._key_status("Ho trovato una chiave negli appunti: premi «Verifica e continua».", theme.GOLD)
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
