"""Le Impostazioni: un menu a sinistra (Generale, Aspetto, Sottotitoli, TMDb, Catalogo,
Informazioni) e a destra le voci, ognuna con una riga di spiegazione."""

from __future__ import annotations

from pathlib import Path

from PySide6.QtCore import QRectF, QSize, Qt, QTimer, QUrl
from PySide6.QtGui import QColor, QDesktopServices, QIcon, QLinearGradient, QPainter, QPixmap
from PySide6.QtWidgets import (QAbstractButton, QButtonGroup, QDialog, QFileDialog, QFrame, QHBoxLayout, QLabel,
                               QLineEdit, QListWidget, QListWidgetItem, QPushButton, QScrollArea, QStackedWidget,
                               QVBoxLayout, QWidget)

from .. import APP_VERSION
from .. import catalog as catalog_mod
from ..config import Settings
from ..tmdb import TMDbClient
from . import theme
from .icons import icon, set_icon
from .player import paint_subtitles
from .welcome import key_from_file, open_guide
from .widgets import logo_pixmap
from .workers import CallWorker, start_thread

TMDB_API_PAGE = "https://www.themoviedb.org/settings/api"
TEXT_SIZES = (("Normale", 1.0), ("Grande", 1.15), ("Molto grande", 1.3))
SUB_SIZE_CHOICES = (("Piccoli", "small"), ("Normali", "medium"), ("Grandi", "large"), ("Molto grandi", "xlarge"))
SUB_COLOR_CHOICES = (("Bianchi", "white"), ("Gialli", "yellow"))
PAGES = (("general", "Generale", "gear"), ("look", "Aspetto", "eye"), ("subs", "Sottotitoli", "subtitles"),
         ("tmdb", "Chiave TMDb", "search"), ("catalog", "Catalogo e copie", "disk"), ("about", "Informazioni", "info"))


class Switch(QAbstractButton):
    """Un interruttore acceso/spento (più chiaro di una casella)."""

    def __init__(self, checked: bool = False, parent: QWidget | None = None):
        super().__init__(parent)
        self.setCheckable(True)
        self.setChecked(checked)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setFixedSize(44, 24)

    def sizeHint(self) -> QSize:  # noqa: N802
        return QSize(44, 24)

    def paintEvent(self, _event) -> None:  # noqa: N802
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        on = self.isChecked()
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QColor(theme.GOLD) if on else QColor(theme.SURFACE_3))
        p.drawRoundedRect(QRectF(0, 0, 44, 24), 12, 12)
        p.setBrush(QColor("#17120a") if on else QColor(theme.MUTED))
        p.drawEllipse(QRectF(23 if on else 3, 3, 18, 18))
        p.end()


def _theme_preview(pal: dict, w: int = 168, h: int = 96) -> QPixmap:
    """Una finestrella in miniatura dipinta con i colori del tema."""
    pm = QPixmap(w, h)
    pm.fill(Qt.GlobalColor.transparent)
    p = QPainter(pm)
    p.setRenderHint(QPainter.RenderHint.Antialiasing)
    p.setPen(QColor(pal["BORDER"]))
    p.setBrush(QColor(pal["BG"]))
    p.drawRoundedRect(QRectF(0.5, 0.5, w - 1, h - 1), 8, 8)
    p.setPen(Qt.PenStyle.NoPen)
    p.setBrush(QColor(pal["SURFACE"]))
    p.drawRoundedRect(QRectF(1, 1, w - 2, 16), 7, 7)
    p.setBrush(QColor(pal["GOLD"]))
    p.drawRoundedRect(QRectF(w - 34, 5, 26, 7), 3, 3)
    p.setBrush(QColor(pal["TEXT"]))
    p.drawRoundedRect(QRectF(8, 6, 30, 5), 2, 2)
    # la vetrina (sempre scura) e una fila di locandine
    hero = QLinearGradient(0, 22, w, 50)
    hero.setColorAt(0, QColor("#1d3b3a"))
    hero.setColorAt(1, QColor("#0b0b10"))
    p.setBrush(hero)
    p.drawRoundedRect(QRectF(8, 22, w - 16, 30), 4, 4)
    for i in range(5):
        x = 8 + i * ((w - 16) / 5)
        p.setBrush(QColor.fromHsv(i * 55 % 360, 140, 170))
        p.drawRoundedRect(QRectF(x + 1, 57, (w - 16) / 5 - 4, 24), 3, 3)
        p.setBrush(QColor(pal["MUTED"]))
        p.drawRoundedRect(QRectF(x + 1, 84, (w - 16) / 5 - 12, 3), 1.5, 1.5)
    p.end()
    return pm


class SubtitlePreview(QWidget):
    """Una scena finta con i sottotitoli disegnati come nel lettore."""

    def __init__(self, parent: QWidget | None = None):
        super().__init__(parent)
        self.style: dict = {}
        self.setMinimumHeight(210)

    def set_style(self, style: dict) -> None:
        self.style = dict(style)
        self.update()

    def paintEvent(self, _event) -> None:  # noqa: N802
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        r = QRectF(self.rect())
        sky = QLinearGradient(0, 0, 0, r.height())
        sky.setColorAt(0, QColor("#f2c48a"))      # una scena luminosa: la prova più difficile
        sky.setColorAt(0.55, QColor("#c9785a"))
        sky.setColorAt(1, QColor("#3b2232"))
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(sky)
        p.drawRoundedRect(r, 10, 10)
        p.setBrush(QColor(255, 240, 200, 200))
        p.drawEllipse(QRectF(r.width() * 0.68, r.height() * 0.16, 46, 46))
        # come li vedresti da divano: la proporzione di uno schermo guardato a qualche metro
        scale = r.height() / 300
        p.save()
        p.scale(scale, scale)
        paint_subtitles(p, int(r.width() / scale), 300, "Ti ricordi di quella sera al cinema?\nCome potrei dimenticarla.",
                        self.style)
        p.restore()
        p.end()


class SettingsDialog(QDialog):
    def __init__(self, settings: Settings, parent: QWidget | None = None, first_run: bool = False,
                 on_backups=None, on_about=None, on_updates=None):
        super().__init__(parent)
        self.settings = settings
        self.first_run = first_run
        self.on_backups, self.on_about, self.on_updates = on_backups, on_about, on_updates
        self.setWindowTitle("Impostazioni")
        self.resize(940, 640)
        self.setMinimumSize(780, 520)
        self._worker: CallWorker | None = None
        self._start_look = (settings.extra.get("tema", "scuro"), float(settings.extra.get("scala_testo", 1.0)))

        outer = QHBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.setSpacing(0)
        outer.addWidget(self._sidebar())
        right = QVBoxLayout()
        right.setContentsMargins(28, 24, 28, 20)
        right.setSpacing(12)
        self.page_title = QLabel("")
        self.page_title.setFont(theme.display_font(28))
        right.addWidget(self.page_title)
        self.stack = QStackedWidget()
        self._pages: dict[str, int] = {}
        builders = {"general": self._page_general, "look": self._page_look, "subs": self._page_subs,
                    "tmdb": self._page_tmdb, "catalog": self._page_catalog, "about": self._page_about}
        for key, _label, _icon in PAGES:
            self._pages[key] = self.stack.addWidget(self._scroll(builders[key]()))
        right.addWidget(self.stack, 1)

        self.status = QLabel("")
        self.status.setWordWrap(True)
        right.addWidget(self.status)
        buttons = QHBoxLayout()
        self.restart_note = QLabel("Tema e dimensione del testo cambiano al prossimo avvio.", objectName="muted")
        self.restart_note.hide()
        buttons.addWidget(self.restart_note)
        buttons.addStretch(1)
        cancel = QPushButton("Annulla", objectName="ghostButton")
        cancel.clicked.connect(self.reject)
        self.save_btn = QPushButton("Salva", objectName="goldButton")
        self.save_btn.setDefault(True)
        self.save_btn.clicked.connect(self._verify)
        buttons.addWidget(cancel)
        buttons.addWidget(self.save_btn)
        right.addLayout(buttons)
        outer.addLayout(right, 1)

        self.nav.currentRowChanged.connect(self._show_page)
        self.nav.setCurrentRow(self._pages["tmdb"] if first_run or not settings.api_key else 0)

    # ------------------------------------------------------------ struttura
    def _sidebar(self) -> QWidget:
        side = QFrame(objectName="settingsSide")
        side.setFixedWidth(230)
        v = QVBoxLayout(side)
        v.setContentsMargins(16, 22, 12, 18)
        v.setSpacing(14)
        head = QHBoxLayout()
        logo = QLabel()
        logo.setPixmap(logo_pixmap(40))
        head.addWidget(logo)
        name = QLabel("Benvenuto in sala!" if self.first_run else "Impostazioni")
        name.setFont(theme.display_font(20))
        head.addWidget(name, 1)
        v.addLayout(head)
        self.nav = QListWidget(objectName="settingsNav")
        self.nav.setIconSize(QSize(18, 18))
        for key, label, ic in PAGES:
            item = QListWidgetItem(icon(ic, theme.MUTED, size=18), label)
            item.setData(Qt.ItemDataRole.UserRole, key)
            item.setSizeHint(QSize(0, 40))
            self.nav.addItem(item)
        v.addWidget(self.nav, 1)
        ver = QLabel(f"Reorder Film {APP_VERSION}", objectName="muted")
        v.addWidget(ver)
        return side

    @staticmethod
    def _scroll(page: QWidget) -> QScrollArea:
        area = QScrollArea()
        area.setWidgetResizable(True)
        area.setFrameShape(QFrame.Shape.NoFrame)
        area.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        area.setWidget(page)
        return area

    def _show_page(self, row: int) -> None:
        self.stack.setCurrentIndex(row)
        self.page_title.setText(PAGES[row][1].upper())

    def show_page(self, key: str) -> None:
        self.nav.setCurrentRow(self._pages[key])

    @staticmethod
    def _page() -> tuple[QWidget, QVBoxLayout]:
        page = QWidget()
        v = QVBoxLayout(page)
        v.setContentsMargins(0, 0, 8, 0)
        v.setSpacing(10)
        return page, v

    @staticmethod
    def _card(v: QVBoxLayout, title: str | None = None) -> QVBoxLayout:
        if title:
            label = QLabel(title.upper(), objectName="sectionTitle")
            v.addWidget(label)
        card = QFrame(objectName="settingsCard")
        inner = QVBoxLayout(card)
        inner.setContentsMargins(18, 14, 18, 14)
        inner.setSpacing(12)
        v.addWidget(card)
        return inner

    @staticmethod
    def _row(card: QVBoxLayout, title: str, desc: str, control: QWidget | None) -> None:
        row = QHBoxLayout()
        row.setSpacing(16)
        texts = QVBoxLayout()
        texts.setSpacing(2)
        t = QLabel(f"<b>{title}</b>")
        texts.addWidget(t)
        if desc:
            d = QLabel(desc, objectName="muted")
            d.setWordWrap(True)
            texts.addWidget(d)
        row.addLayout(texts, 1)
        if control is not None:
            row.addWidget(control, 0, Qt.AlignmentFlag.AlignVCenter)
        card.addLayout(row)

    @staticmethod
    def _chips(choices, current, on_change=None) -> tuple[QWidget, QButtonGroup]:
        box = QWidget()
        h = QHBoxLayout(box)
        h.setContentsMargins(0, 0, 0, 0)
        h.setSpacing(6)
        group = QButtonGroup(box)
        group.setExclusive(True)
        for label, value in choices:
            b = QPushButton(label, objectName="orgChip", checkable=True)
            b.setCursor(Qt.CursorShape.PointingHandCursor)
            b.setProperty("value", value)
            b.setChecked(value == current)
            group.addButton(b)
            h.addWidget(b)
        if not group.checkedButton() and group.buttons():
            group.buttons()[0].setChecked(True)
        if on_change is not None:
            group.buttonClicked.connect(lambda _b: on_change())
        return box, group

    @staticmethod
    def _value(group: QButtonGroup):
        b = group.checkedButton()
        return b.property("value") if b is not None else None

    # ------------------------------------------------------------- pagine
    def _page_general(self) -> QWidget:
        page, v = self._page()
        card = self._card(v, "Collezione")
        self.subfolders = Switch(self.settings.include_subfolders)
        self._row(card, "Cerca anche nelle sottocartelle",
                  "Analizza i film dentro tutte le cartelle, non solo quelli in primo piano.", self.subfolders)
        card = self._card(v, "Lettore")
        self.external_player = Switch(bool(self.settings.extra.get("lettore_esterno")))
        self._row(card, "Usa il lettore di Windows",
                  "VLC, Film e TV… al posto di quello integrato. Quello integrato ricorda dove eri rimasto, "
                  "passa da solo all'episodio dopo e ha l'anteprima sulla barra del tempo.", self.external_player)
        v.addStretch(1)
        return page

    def _page_look(self) -> QWidget:
        page, v = self._page()
        card = self._card(v, "Tema")
        row = QHBoxLayout()
        row.setSpacing(14)
        self.theme_group = QButtonGroup(self)
        current = self.settings.extra.get("tema", "scuro")
        for value, label, pal in (("scuro", "Scuro · la sala", theme._DARK), ("chiaro", "Chiaro · il foyer",
                                                                                  theme._LIGHT)):
            b = QPushButton(label, objectName="themeCard", checkable=True)
            b.setIcon(QIcon(_theme_preview(pal)))
            b.setIconSize(QSize(168, 96))
            b.setCursor(Qt.CursorShape.PointingHandCursor)
            b.setProperty("value", value)
            b.setChecked(value == current)
            self.theme_group.addButton(b)
            row.addWidget(b)
        row.addStretch(1)
        self.theme_group.buttonClicked.connect(lambda _b: self._look_changed())
        card.addLayout(row)
        note = QLabel("Il lettore, la modalità TV e la vetrina del Cineportale restano sempre al buio.",
                      objectName="muted")
        note.setWordWrap(True)
        card.addWidget(note)
        self.ambient_colors = Switch(bool(self.settings.extra.get("colori_dal_film", True)))
        self._row(card, "Colori dal film",
                  "Nella Home lo sfondo e la barra in alto si tingono piano del colore del titolo in vetrina.",
                  self.ambient_colors)
        card = self._card(v, "Testo")
        box, self.size_group = self._chips(TEXT_SIZES, float(self.settings.extra.get("scala_testo", 1.0)),
                                           self._look_changed)
        self._row(card, "Dimensione del testo",
                  "Ingrandisce testi, pulsanti e locandine; in modalità TV vale subito.", box)
        v.addStretch(1)
        return page

    def _page_subs(self) -> QWidget:
        page, v = self._page()
        sub = dict(self.settings.extra.get("sottotitoli") or {})
        self.sub_preview = SubtitlePreview()
        v.addWidget(self.sub_preview)
        card = self._card(v)
        box, self.sub_size_group = self._chips(SUB_SIZE_CHOICES, sub.get("size", "medium"), self._subs_changed)
        self._row(card, "Dimensione", "", box)
        box, self.sub_color_group = self._chips(SUB_COLOR_CHOICES, sub.get("color", "white"), self._subs_changed)
        self._row(card, "Colore", "Il giallo si legge meglio sulle scene chiare.", box)
        self.sub_box = Switch(bool(sub.get("box")))
        self.sub_box.toggled.connect(lambda _on: self._subs_changed())
        self._row(card, "Riquadro scuro dietro il testo", "Come i sottotitoli della TV.", self.sub_box)
        note = QLabel("Valgono per i sottotitoli in file .srt. Quelli dentro il file video li disegna il lettore "
                      "e restano com'è.", objectName="muted")
        note.setWordWrap(True)
        v.addWidget(note)
        v.addStretch(1)
        self._subs_changed()
        return page

    def _page_tmdb(self) -> QWidget:
        page, v = self._page()
        intro = QLabel("Titoli, generi, trame e locandine arrivano da The Movie Database: serve una chiave "
                       "gratuita, una volta sola.", objectName="muted")
        intro.setWordWrap(True)
        v.addWidget(intro)
        card = self._card(v)
        key = self.settings.api_key
        self.key_state = QLabel("")
        self.key_state.setTextFormat(Qt.TextFormat.RichText)
        self.change_key = QPushButton("Cambia chiave", objectName="ghostButton")
        state_row = QHBoxLayout()
        state_row.addWidget(self.key_state, 1)
        state_row.addWidget(self.change_key)
        card.addLayout(state_row)
        # l'inserimento della chiave: aperto se manca, altrimenti dietro «Cambia chiave»
        self.key_box = QWidget()
        kb = QVBoxLayout(self.key_box)
        kb.setContentsMargins(0, 4, 0, 0)
        kb.setSpacing(10)
        steps = QLabel(
            "<ol style='margin-left:-20px; line-height:150%'>"
            "<li>Crea un account gratuito su <b>themoviedb.org</b></li>"
            "<li>Vai su <i>Impostazioni → API</i> e richiedi una chiave (uso personale)</li>"
            "<li>Copia la <b>Chiave API</b> oppure il <b>Token di accesso in lettura</b> e incollalo qui sotto</li>"
            "</ol>")
        steps.setTextFormat(Qt.TextFormat.RichText)
        steps.setWordWrap(True)
        kb.addWidget(steps)
        links = QHBoxLayout()
        open_btn = QPushButton("Apri la pagina delle chiavi TMDb  ↗", objectName="ghostButton")
        open_btn.clicked.connect(lambda: QDesktopServices.openUrl(QUrl(TMDB_API_PAGE)))
        guide_btn = QPushButton("Guida illustrata (PDF)", objectName="ghostButton")
        guide_btn.setToolTip("Ogni passaggio con le immagini: dove cliccare e cosa scrivere")
        guide_btn.clicked.connect(open_guide)
        links.addWidget(open_btn)
        links.addWidget(guide_btn)
        links.addStretch(1)
        kb.addLayout(links)
        row = QHBoxLayout()
        self.key_edit = QLineEdit(key)
        self.key_edit.setPlaceholderText("Incolla qui la chiave…")
        self.key_edit.setEchoMode(QLineEdit.EchoMode.Password)
        row.addWidget(self.key_edit, 1)
        self.show_btn = QPushButton("", objectName="iconButton", checkable=True)
        set_icon(self.show_btn, "eye", theme.TEXT, size=18)
        self.show_btn.setToolTip("Mostra/nascondi")
        self.show_btn.toggled.connect(
            lambda on: self.key_edit.setEchoMode(QLineEdit.EchoMode.Normal if on else QLineEdit.EchoMode.Password))
        row.addWidget(self.show_btn)
        load = QPushButton("Carica da file…", objectName="ghostButton")
        load.setToolTip("La chiave in un file di testo, per esempio su una chiavetta")
        load.clicked.connect(self._load_key_file)
        row.addWidget(load)
        kb.addLayout(row)
        card.addWidget(self.key_box)
        self.change_key.clicked.connect(self._open_key_box)
        self.key_box.setVisible(not key)
        self.change_key.setVisible(bool(key))
        self._key_state()
        v.addStretch(1)
        return page

    def _page_catalog(self) -> QWidget:
        page, v = self._page()
        card = self._card(v, "Catalogo di tutti i dischi")
        note = QLabel("Ogni disco analizzato entra nel catalogo: i suoi film si vedono e si cercano anche con il "
                      "disco scollegato e senza internet. I dati di TMDb si rinnovano ogni 6 mesi.",
                      objectName="muted")
        note.setWordWrap(True)
        card.addWidget(note)
        self._catalog_dir = self.settings.extra.get("catalogo_dir") or ""
        self.catalog_label = QLabel(objectName="muted")
        self.catalog_label.setWordWrap(True)
        self._show_catalog_dir()
        change = QPushButton("Cambia cartella…", objectName="ghostButton")
        set_icon(change, "folder", theme.TEXT)
        change.clicked.connect(self._choose_catalog)
        self._row(card, "Cartella", "", change)
        card.addWidget(self.catalog_label)
        if not self.first_run:
            disks = catalog_mod.Catalog(Path(self._catalog_dir) if self._catalog_dir else None)
            try:
                known = disks.disks() if (disks.folder / catalog_mod.DB_NAME).exists() else []
            finally:
                disks.close()
            for d in known:
                line = QHBoxLayout()
                ic = QLabel()
                ic.setPixmap(icon("disk", theme.MUTED, size=16).pixmap(16, 16))
                line.addWidget(ic)
                line.addWidget(QLabel(f"<b>{d['label']}</b>"))
                line.addStretch(1)
                line.addWidget(QLabel(f"{d['films']} file", objectName="muted"))
                card.addLayout(line)
        if self.on_backups is not None:
            card = self._card(v, "Copie di sicurezza dell'archivio")
            backups_btn = QPushButton("Ripristina…", objectName="ghostButton")
            set_icon(backups_btn, "undo", theme.TEXT)
            backups_btn.clicked.connect(lambda: self._leave_to(self.on_backups))
            self._row(card, "Le tue scelte sono al sicuro",
                      "Ogni analisi salva sul PC una copia dei tuoi dati (quale film è ogni file e le scelte fatte "
                      "a mano), non dei video. Si tengono le ultime 10.", backups_btn)
        v.addStretch(1)
        return page

    def _page_about(self) -> QWidget:
        page, v = self._page()
        card = self._card(v)
        if self.on_updates is not None:
            updates = QPushButton("Controlla aggiornamenti", objectName="ghostButton")
            set_icon(updates, "down", theme.TEXT)
            updates.clicked.connect(lambda: self._leave_to(self.on_updates))
            self._row(card, f"Versione {APP_VERSION}", "Cerca su GitHub se c'è una versione più nuova.", updates)
        else:
            self._row(card, f"Versione {APP_VERSION}", "", None)
        if self.on_about is not None:
            # «Informazioni» sta qui, non più nell'intestazione della finestra
            about = QPushButton("Informazioni su Reorder Film", objectName="ghostButton")
            set_icon(about, "info", theme.TEXT)
            about.clicked.connect(lambda: self._leave_to(self.on_about))
            self._row(card, "Crediti e licenze", "I programmi e i caratteri usati dall'app.", about)
        from .attribution import notice_widget

        v.addWidget(notice_widget(self))
        v.addStretch(1)
        return page

    # ------------------------------------------------------------ reazioni
    def _leave_to(self, action) -> None:
        self.reject()
        QTimer.singleShot(0, action)

    def _look_changed(self) -> None:
        now = (self._value(self.theme_group), float(self._value(self.size_group) or 1.0))
        self.restart_note.setVisible(now != self._start_look)

    def _subs_style(self) -> dict:
        return {"size": self._value(self.sub_size_group), "color": self._value(self.sub_color_group),
                "box": self.sub_box.isChecked()}

    def _subs_changed(self) -> None:
        self.sub_preview.set_style(self._subs_style())

    def _key_state(self) -> None:
        key = self.settings.api_key
        if key:
            self.key_state.setText(f"<span style='color:{theme.GREEN}'>✓</span>  <b>Chiave collegata</b>"
                                   f"  <span style='color:{theme.MUTED}'>····{key[-4:]}</span>")
        else:
            self.key_state.setText(f"<span style='color:{theme.GOLD_TEXT}'>●</span>  <b>Manca la chiave</b>  "
                                   f"<span style='color:{theme.MUTED}'>senza, l'app non riconosce i film</span>")

    def _open_key_box(self) -> None:
        self.key_box.show()
        self.change_key.hide()
        self.key_edit.selectAll()
        self.key_edit.setFocus()

    def _load_key_file(self) -> None:
        key = key_from_file(self)
        if key is None:
            return
        if key:
            self.key_edit.setText(key)
            self._set_status("✓ Chiave caricata dal file: premi «Salva» per verificarla.", theme.GREEN)
        else:
            self._set_status("✖ In quel file non c'è una chiave TMDb.", theme.RED)

    def _set_status(self, text: str, color: str) -> None:
        self.status.setText(text)
        self.status.setStyleSheet(f"color: {color};")

    def _verify(self) -> None:
        key = self.key_edit.text().strip()
        if not key:
            self.show_page("tmdb")
            self._open_key_box()
            self._set_status("Inserisci la chiave API.", theme.RED)
            return
        self._pending_key = key
        if key == self.settings.api_key:
            self._ok()                       # chiave invariata: si salva anche senza internet
            return
        self.save_btn.setEnabled(False)
        self._set_status("Verifico la chiave…", theme.GOLD_TEXT)
        client = TMDbClient(key)
        self._worker = CallWorker(client.validate)
        self._worker.result.connect(self._ok)
        self._worker.error.connect(self._fail)
        start_thread(self._worker)

    def _ok(self, _result=None) -> None:
        self.settings.api_key = self._pending_key
        self.settings.include_subfolders = self.subfolders.isChecked()
        self.settings.extra["lettore_esterno"] = self.external_player.isChecked()
        self.settings.extra["scala_testo"] = float(self._value(self.size_group) or 1.0)
        self.settings.extra["tema"] = self._value(self.theme_group) or "scuro"
        self.settings.extra["colori_dal_film"] = self.ambient_colors.isChecked()
        self.settings.extra["sottotitoli"] = self._subs_style()
        if self._catalog_dir:
            self.settings.extra["catalogo_dir"] = self._catalog_dir
        else:
            self.settings.extra.pop("catalogo_dir", None)
        self.settings.save()
        self.accept()

    def _choose_catalog(self) -> None:
        folder = QFileDialog.getExistingDirectory(self, "Cartella del catalogo di tutti i dischi",
                                                  self._catalog_dir or str(catalog_mod.default_folder()))
        if folder:
            self._catalog_dir = folder.replace("/", "\\")
            self._show_catalog_dir()

    def _show_catalog_dir(self) -> None:
        path = self._catalog_dir or str(catalog_mod.default_folder())
        self.catalog_label.setText(path.replace("\\", "\\\u200b"))   # può andare a capo dopo ogni «\»
        self.catalog_label.setToolTip(path)

    def _fail(self, message: str) -> None:
        self.save_btn.setEnabled(True)
        self.show_page("tmdb")
        self._set_status(f"✖ {message}", theme.RED)
