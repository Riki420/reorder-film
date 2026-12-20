"""Finestre di dialogo: impostazioni (chiave TMDb), ricerca manuale di un film o di un episodio."""

from __future__ import annotations

from pathlib import Path


from PySide6.QtCore import QSize, Qt, QTimer, QUrl
from PySide6.QtGui import QDesktopServices, QIcon, QImage, QPixmap
from PySide6.QtWidgets import (
    QButtonGroup, QCheckBox, QComboBox, QDialog, QFileDialog, QFrame, QGridLayout, QHBoxLayout, QLabel, QLineEdit,
    QListWidget,
    QListWidgetItem, QPushButton, QSpinBox, QStackedWidget, QVBoxLayout, QWidget,
)

from .. import catalog as catalog_mod
from ..config import Settings
from ..organizer import MovieFile, episode_order, is_generic_title, new_base_name, season_listing
from ..parser import safe_filename, season_name
from ..tmdb import MovieMatch, TMDbClient
from . import theme
from .icons import set_icon
from .widgets import logo_pixmap
from .welcome import open_guide
from .workers import CallWorker, PosterLoader, start_thread

TMDB_API_PAGE = "https://www.themoviedb.org/settings/api"
TEXT_SIZES = (("Normale", 1.0), ("Grande", 1.15), ("Molto grande", 1.3))


class SettingsDialog(QDialog):
    def __init__(self, settings: Settings, parent: QWidget | None = None, first_run: bool = False,
                 on_backups=None, on_about=None, on_updates=None):
        super().__init__(parent)
        self.settings = settings
        self.setWindowTitle("Impostazioni")
        self.setMinimumWidth(560)
        self._worker: CallWorker | None = None

        lay = QVBoxLayout(self)
        lay.setContentsMargins(28, 24, 28, 24)
        lay.setSpacing(14)

        head = QHBoxLayout()
        logo = QLabel()
        logo.setPixmap(logo_pixmap(56))
        head.addWidget(logo)
        titles = QVBoxLayout()
        t = QLabel("Benvenuto in sala!" if first_run else "Impostazioni")
        t.setFont(theme.display_font(24))
        s = QLabel("Per riconoscere titoli e generi serve una chiave gratuita di The Movie Database.")
        s.setObjectName("muted")
        s.setWordWrap(True)
        titles.addWidget(t)
        titles.addWidget(s)
        head.addLayout(titles, 1)
        lay.addLayout(head)

        steps = QLabel(
            "<ol style='margin-left:-20px; line-height:150%'>"
            "<li>Crea un account gratuito su <b>themoviedb.org</b></li>"
            "<li>Vai su <i>Impostazioni → API</i> e richiedi una chiave (uso personale)</li>"
            "<li>Copia la <b>Chiave API</b> oppure il <b>Token di accesso in lettura</b> e incollalo qui</li>"
            "</ol>"
        )
        steps.setTextFormat(Qt.TextFormat.RichText)
        steps.setWordWrap(True)
        lay.addWidget(steps)

        open_btn = QPushButton("Apri la pagina delle chiavi TMDb  ↗")
        open_btn.setObjectName("ghostButton")
        open_btn.clicked.connect(lambda: QDesktopServices.openUrl(QUrl(TMDB_API_PAGE)))
        guide_btn = QPushButton("Guida illustrata (PDF)")
        guide_btn.setObjectName("ghostButton")
        guide_btn.setToolTip("Ogni passaggio con le immagini: dove cliccare e cosa scrivere")
        guide_btn.clicked.connect(open_guide)
        links = QHBoxLayout()
        links.addWidget(open_btn)
        links.addWidget(guide_btn)
        links.addStretch(1)
        lay.addLayout(links)

        label = QLabel("CHIAVE API TMDB")
        label.setObjectName("sectionTitle")
        lay.addWidget(label)
        row = QHBoxLayout()
        self.key_edit = QLineEdit(settings.api_key)
        self.key_edit.setPlaceholderText("Incolla qui la chiave…")
        self.key_edit.setEchoMode(QLineEdit.EchoMode.Password)
        row.addWidget(self.key_edit, 1)
        self.show_btn = QPushButton("")
        set_icon(self.show_btn, "eye", theme.TEXT, size=18)
        self.show_btn.setObjectName("iconButton")
        self.show_btn.setCheckable(True)
        self.show_btn.setToolTip("Mostra/nascondi")
        self.show_btn.toggled.connect(
            lambda on: self.key_edit.setEchoMode(QLineEdit.EchoMode.Normal if on else QLineEdit.EchoMode.Password)
        )
        row.addWidget(self.show_btn)
        lay.addLayout(row)

        self.subfolders = QCheckBox("Cerca i film anche nelle sottocartelle")
        self.subfolders.setChecked(settings.include_subfolders)
        lay.addWidget(self.subfolders)
        self.external_player = QCheckBox("Guarda i film con il lettore di Windows (VLC, Film e TV…) invece di "
                                         "quello integrato")
        self.external_player.setToolTip("Il lettore integrato ricorda dove eri rimasto e passa da solo "
                                        "all'episodio successivo")
        self.external_player.setChecked(bool(settings.extra.get("lettore_esterno")))
        lay.addWidget(self.external_player)
        text_row = QHBoxLayout()
        text_row.addWidget(QLabel("Dimensione del testo"))
        self.text_size = QComboBox()
        for label, value in TEXT_SIZES:
            self.text_size.addItem(label, value)
        current = float(settings.extra.get("scala_testo", 1.0))
        self.text_size.setCurrentIndex(max(0, self.text_size.findData(current)))
        self.text_size.setToolTip("Ingrandisce testi, pulsanti e locandine (dal prossimo avvio) e i testi della "
                                  "modalità TV (subito)")
        text_row.addWidget(self.text_size)
        text_row.addSpacing(18)
        text_row.addWidget(QLabel("Tema"))
        self.theme_mode = QComboBox()
        self.theme_mode.addItem("Scuro (sala)", "scuro")
        self.theme_mode.addItem("Chiaro (foyer)", "chiaro")
        self.theme_mode.setCurrentIndex(max(0, self.theme_mode.findData(settings.extra.get("tema", "scuro"))))
        self.theme_mode.setToolTip("Vale dal prossimo avvio. Il lettore e la modalità TV restano sempre al buio")
        text_row.addWidget(self.theme_mode)
        text_row.addStretch(1)
        lay.addLayout(text_row)
        # sottotitoli (.srt): dimensione, colore, riquadro scuro
        sub = dict(settings.extra.get("sottotitoli") or {})
        sub_row = QHBoxLayout()
        sub_row.addWidget(QLabel("Sottotitoli"))
        self.sub_size = QComboBox()
        for label, value in (("Piccoli", "small"), ("Normali", "medium"), ("Grandi", "large"),
                             ("Molto grandi", "xlarge")):
            self.sub_size.addItem(label, value)
        self.sub_size.setCurrentIndex(max(0, self.sub_size.findData(sub.get("size", "medium"))))
        self.sub_color = QComboBox()
        self.sub_color.addItem("Bianchi", "white")
        self.sub_color.addItem("Gialli", "yellow")
        self.sub_color.setCurrentIndex(max(0, self.sub_color.findData(sub.get("color", "white"))))
        self.sub_box = QCheckBox("Riquadro scuro dietro il testo")
        self.sub_box.setChecked(bool(sub.get("box")))
        for w in (self.sub_size, self.sub_color, self.sub_box):
            sub_row.addWidget(w)
        sub_row.addStretch(1)
        lay.addLayout(sub_row)
        sub_note = QLabel("Valgono per i sottotitoli in file .srt; quelli dentro il file video li disegna il "
                          "lettore e restano com'è.", objectName="muted")
        sub_note.setWordWrap(True)
        lay.addWidget(sub_note)

        if not first_run:
            label = QLabel("CATALOGO DI TUTTI I DISCHI")
            label.setObjectName("sectionTitle")
            lay.addWidget(label)
            note = QLabel("Ogni disco analizzato entra nel catalogo: i suoi film si vedono e si cercano anche con il "
                          "disco scollegato e senza internet. I dati di TMDb si rinnovano ogni 6 mesi.")
            note.setObjectName("muted")
            note.setWordWrap(True)
            lay.addWidget(note)
            cat_row = QHBoxLayout()
            self._catalog_dir = settings.extra.get("catalogo_dir") or ""
            self.catalog_label = QLabel(self._catalog_dir or str(catalog_mod.default_folder()))
            self.catalog_label.setWordWrap(True)
            cat_row.addWidget(self.catalog_label, 1)
            change = QPushButton("Cambia cartella…")
            change.setObjectName("ghostButton")
            change.clicked.connect(self._choose_catalog)
            cat_row.addWidget(change)
            lay.addLayout(cat_row)
            disks = catalog_mod.Catalog(Path(self._catalog_dir) if self._catalog_dir else None)
            known = disks.disks() if (disks.folder / catalog_mod.DB_NAME).exists() else []
            disks.close()
            if known:
                summary = QLabel("Dischi nel catalogo:  " + "   ·   ".join(
                    f"{d['label']} ({d['films']} file)" for d in known))
                summary.setObjectName("muted")
                summary.setWordWrap(True)
                lay.addWidget(summary)

        if on_backups is not None:
            label = QLabel("COPIE DI SICUREZZA DELL'ARCHIVIO")
            label.setObjectName("sectionTitle")
            lay.addWidget(label)
            note = QLabel("Ogni analisi salva sul PC una copia dei tuoi dati (quale film è ogni file e le scelte "
                          "fatte a mano), non dei video. Si tengono le ultime 10.")
            note.setObjectName("muted")
            note.setWordWrap(True)
            lay.addWidget(note)
            backups_btn = QPushButton("Ripristina una copia di sicurezza…")
            set_icon(backups_btn, "undo", theme.TEXT)
            backups_btn.setObjectName("ghostButton")

            def open_backups() -> None:
                self.reject()
                QTimer.singleShot(0, on_backups)

            backups_btn.clicked.connect(open_backups)
            lay.addWidget(backups_btn, 0, Qt.AlignmentFlag.AlignLeft)

        self.status = QLabel("")
        self.status.setWordWrap(True)
        lay.addWidget(self.status)

        from .attribution import notice_widget

        lay.addWidget(notice_widget(self))

        buttons = QHBoxLayout()
        if on_updates is not None:
            updates = QPushButton("Controlla aggiornamenti", objectName="ghostButton")
            set_icon(updates, "down", theme.TEXT)

            def open_updates() -> None:
                self.reject()
                QTimer.singleShot(0, on_updates)

            updates.clicked.connect(open_updates)
            buttons.addWidget(updates)
        if on_about is not None:
            # «Informazioni» sta qui, non più nell'intestazione della finestra
            about = QPushButton("Informazioni su Reorder Film", objectName="ghostButton")
            set_icon(about, "info", theme.TEXT)

            def open_about() -> None:
                self.reject()
                QTimer.singleShot(0, on_about)

            about.clicked.connect(open_about)
            buttons.addWidget(about)
        buttons.addStretch(1)
        cancel = QPushButton("Annulla")
        cancel.setObjectName("ghostButton")
        cancel.clicked.connect(self.reject)
        self.save_btn = QPushButton("Verifica e salva")
        self.save_btn.setObjectName("goldButton")
        self.save_btn.setDefault(True)
        self.save_btn.clicked.connect(self._verify)
        buttons.addWidget(cancel)
        buttons.addWidget(self.save_btn)
        lay.addLayout(buttons)

    def _set_status(self, text: str, color: str) -> None:
        self.status.setText(text)
        self.status.setStyleSheet(f"color: {color};")

    def _verify(self) -> None:
        key = self.key_edit.text().strip()
        if not key:
            self._set_status("Inserisci la chiave API.", theme.RED)
            return
        self.save_btn.setEnabled(False)
        self._set_status("Verifica in corso…", theme.GOLD)
        self._pending_key = key
        client = TMDbClient(key)
        self._worker = CallWorker(client.validate)
        self._worker.result.connect(self._ok)
        self._worker.error.connect(self._fail)
        start_thread(self._worker)

    def _ok(self, _result=None) -> None:
        self.settings.api_key = self._pending_key
        self.settings.include_subfolders = self.subfolders.isChecked()
        self.settings.extra["lettore_esterno"] = self.external_player.isChecked()
        self.settings.extra["scala_testo"] = self.text_size.currentData()
        self.settings.extra["tema"] = self.theme_mode.currentData()
        self.settings.extra["sottotitoli"] = {"size": self.sub_size.currentData(),
                                              "color": self.sub_color.currentData(),
                                              "box": self.sub_box.isChecked()}
        if hasattr(self, "_catalog_dir"):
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
            self.catalog_label.setText(self._catalog_dir)

    def _fail(self, message: str) -> None:
        self.save_btn.setEnabled(True)
        self._set_status(f"✖ {message}", theme.RED)


class ManualSearchDialog(QDialog):
    """Correzione a mano di un file: è un film o un episodio di una serie TV? Per un
    episodio, dopo la serie si scelgono stagione ed episodio (con i titoli italiani)."""

    def __init__(self, movie: MovieFile, client: TMDbClient, loader: PosterLoader, parent: QWidget | None = None,
                 media: str = "movie", pick_episode: bool = True, allow_film: bool = True,
                 known_shows: dict[int, MovieMatch] | None = None):
        super().__init__(parent)
        self.movie = movie
        self.client = client
        self.loader = loader
        self.media = media
        self.pick_episode = pick_episode        # un file solo: si sceglie anche l'episodio
        self.known_shows = known_shows or {}    # serie già nella collezione (stessa numerazione)
        self.chosen: MovieMatch | None = None
        self.season: int | None = None
        self.episode_num: int | None = None
        self.episode_name: str | None = None
        self.cleared = False
        self._worker: CallWorker | None = None
        self._ep_worker: CallWorker | None = None
        self._results: list[MovieMatch] = []
        self._show: MovieMatch | None = None
        self.resize(760, 640)

        lay = QVBoxLayout(self)
        lay.setContentsMargins(24, 20, 24, 20)
        lay.setSpacing(12)
        head = QHBoxLayout()
        self.title = QLabel()
        self.title.setFont(theme.display_font(22))
        head.addWidget(self.title, 1)
        kind_box = QFrame(objectName="segmentBox")
        kl = QHBoxLayout(kind_box)
        kl.setContentsMargins(3, 3, 3, 3)
        kl.setSpacing(2)
        group = QButtonGroup(self)
        group.setExclusive(True)
        self.media_btns: dict[str, QPushButton] = {}
        for key, label in (("movie", "Film"), ("tv", "Serie TV")):
            b = QPushButton(label, objectName="segment", checkable=True)
            set_icon(b, "film" if key == "movie" else "tv", theme.MUTED, theme.GOLD)
            b.setCursor(Qt.CursorShape.PointingHandCursor)
            b.clicked.connect(lambda _c=False, k=key: self._set_media(k))
            group.addButton(b)
            kl.addWidget(b)
            self.media_btns[key] = b
        if not allow_film:
            self.media_btns["movie"].setEnabled(False)
            self.media_btns["movie"].setToolTip("Si corregge una serie intera: scegli la serie giusta")
        head.addWidget(kind_box, 0, Qt.AlignmentFlag.AlignVCenter)
        lay.addLayout(head)
        f = QLabel(f"File: {movie.path.name}")
        f.setObjectName("muted")
        f.setWordWrap(True)
        lay.addWidget(f)

        self.pages = QStackedWidget()
        lay.addWidget(self.pages, 1)

        # --- pagina 1: ricerca del film o della serie
        search_page = QWidget()
        sl = QVBoxLayout(search_page)
        sl.setContentsMargins(0, 0, 0, 0)
        sl.setSpacing(12)
        row = QHBoxLayout()
        guess = movie.manual_title or movie.parsed.title if movie.kind == "episode" else movie.parsed.title
        self.query = QLineEdit(guess or "")
        self.query.returnPressed.connect(self._search)
        self.year = QSpinBox()
        self.year.setRange(0, 2100)
        self.year.setSpecialValueText("Anno")
        self.year.setValue(movie.parsed.year or 0)
        self.year.setFixedWidth(90)
        btn = QPushButton("Cerca")
        btn.setObjectName("goldButton")
        btn.clicked.connect(self._search)
        row.addWidget(self.query, 1)
        row.addWidget(self.year)
        row.addWidget(btn)
        sl.addLayout(row)
        self.results = self._list_widget()
        self.results.setIconSize(QSize(46, 69))
        self.results.itemDoubleClicked.connect(lambda _i: self._next())
        sl.addWidget(self.results, 1)
        self.pages.addWidget(search_page)

        # --- pagina 2: stagione ed episodio
        ep_page = QWidget()
        el = QVBoxLayout(ep_page)
        el.setContentsMargins(0, 0, 0, 0)
        el.setSpacing(12)
        srow = QHBoxLayout()
        self.show_label = QLabel()
        self.show_label.setFont(theme.display_font(17))
        self.show_label.setWordWrap(True)
        srow.addWidget(self.show_label, 1)
        srow.addWidget(QLabel("Stagione"))
        self.season_combo = QComboBox()
        self.season_combo.setMinimumWidth(170)
        self.season_combo.currentIndexChanged.connect(self._load_season)
        srow.addWidget(self.season_combo)
        el.addLayout(srow)
        self.episodes = self._list_widget()
        self.episodes.itemDoubleClicked.connect(lambda _i: self._next())
        el.addWidget(self.episodes, 1)
        self.pages.addWidget(ep_page)

        self.status = QLabel("")
        self.status.setObjectName("muted")
        lay.addWidget(self.status)

        buttons = QHBoxLayout()
        self.clear_btn = QPushButton("Segna come non riconosciuto")
        self.clear_btn.setObjectName("ghostButton")
        self.clear_btn.clicked.connect(self._clear)
        buttons.addWidget(self.clear_btn)
        self.back_btn = QPushButton("Indietro")
        set_icon(self.back_btn, "left", theme.TEXT)
        self.back_btn.setObjectName("ghostButton")
        self.back_btn.clicked.connect(self._back)
        buttons.addWidget(self.back_btn)
        buttons.addStretch(1)
        cancel = QPushButton("Annulla")
        cancel.setObjectName("ghostButton")
        cancel.clicked.connect(self.reject)
        self.ok_btn = QPushButton()
        self.ok_btn.setObjectName("goldButton")
        self.ok_btn.clicked.connect(self._next)
        buttons.addWidget(cancel)
        buttons.addWidget(self.ok_btn)
        lay.addLayout(buttons)

        self.loader.loaded.connect(self._poster_loaded)
        self._set_media(media if allow_film else "tv")

    @staticmethod
    def _list_widget() -> QListWidget:
        w = QListWidget()
        w.setSpacing(3)
        w.setStyleSheet(
            f"QListWidget {{ background: {theme.SURFACE}; border: 1px solid {theme.BORDER}; border-radius: 12px; padding: 6px; }}"
            f"QListWidget::item {{ padding: 6px; border-radius: 8px; }}"
            f"QListWidget::item:selected {{ background: {theme.SURFACE_3}; color: {theme.GOLD}; }}"
            f"QListWidget::item:hover {{ background: {theme.SURFACE_2}; }}"
        )
        return w

    # ------------------------------------------------------------ pagine
    def _set_media(self, media: str) -> None:
        self.media = media
        self.media_btns[media].setChecked(True)
        tv = media == "tv"
        noun = "la serie" if tv else "il film"
        self.setWindowTitle(f"Cerca {noun}")
        self.title.setText(f"Cerca {noun} giust{'a' if tv else 'o'}")
        self.query.setPlaceholderText("Titolo della serie" if tv else "Titolo del film")
        self._show_page(0)
        self._search()

    def _show_page(self, page: int) -> None:
        self.pages.setCurrentIndex(page)
        on_episodes = page == 1
        self.back_btn.setVisible(on_episodes)
        self.clear_btn.setVisible(not on_episodes)
        for b in self.media_btns.values():
            b.parentWidget().setVisible(not on_episodes)
        if on_episodes:
            self.ok_btn.setText("Usa questo episodio")
        elif self.media == "movie":
            self.ok_btn.setText("Usa questo film")
        else:
            self.ok_btn.setText("Avanti: scegli l'episodio  →" if self.pick_episode else "Usa questa serie")

    def _next(self) -> None:
        if self.pages.currentIndex() == 1:
            self._choose_episode()
            return
        item = self.results.currentItem()
        if item is None:
            return
        match: MovieMatch = item.data(Qt.ItemDataRole.UserRole)
        if self.media == "tv" and self.pick_episode:
            self._open_show(self.known_shows.get(match.tmdb_id, match))
            return
        self.chosen = match
        self.accept()

    def _back(self) -> None:
        self._show_page(0)
        self.status.setText(f"{len(self._results)} risultati" if self._results else "")

    # ----------------------------------------------------------- ricerca
    def _search(self) -> None:
        q = self.query.text().strip()
        if not q:
            return
        year = self.year.value() or None
        self.status.setText("Ricerca…")
        self.results.clear()
        self._results = []
        client = self.client
        search = client.search_tv if self.media == "tv" else client.search
        self._worker = CallWorker(lambda: search(q, year) or (search(q) if year else []))
        self._worker.result.connect(self._show_results)
        self._worker.error.connect(self._on_error)
        start_thread(self._worker)

    def _on_error(self, message: str) -> None:
        if self.sender() in (self._worker, self._ep_worker):
            self.status.setText(f"Errore: {message}")

    def _show_results(self, results: list[MovieMatch]) -> None:
        if self.sender() is not self._worker:
            return  # risultato di una ricerca precedente, ormai superata
        self._results = results
        self.results.clear()
        self.status.setText(f"{len(results)} risultati" if results else "Nessun risultato: prova con il titolo originale.")
        for m in results:
            year = f" ({m.year})" if m.year else ""
            genre = f"   ·   {m.genre}" if m.genre else ""
            orig = f"\n{m.original_title}" if m.original_title and m.original_title != m.title else ""
            item = QListWidgetItem(f"{m.title}{year}{genre}{orig}")
            item.setData(Qt.ItemDataRole.UserRole, m)
            placeholder = QPixmap(46, 69)
            placeholder.fill(Qt.GlobalColor.transparent)
            item.setIcon(QIcon(placeholder))
            self.results.addItem(item)
            if m.poster_path:
                self.loader.request(m.poster_path, "w92")
        if results:
            self.results.setCurrentRow(0)

    def _poster_loaded(self, key: str, image: QImage) -> None:
        if not key.startswith("w92") or image.isNull():
            return
        path = key[3:]
        for i in range(self.results.count()):
            item = self.results.item(i)
            m: MovieMatch = item.data(Qt.ItemDataRole.UserRole)
            if m.poster_path == path:
                item.setIcon(QIcon(QPixmap.fromImage(image)))

    # --------------------------------------------------- stagione ed episodio
    def _open_show(self, show: MovieMatch) -> None:
        self._show = show
        year = f" ({show.year})" if show.year else ""
        self.show_label.setText(f"{show.title}{year}")
        self.season_combo.blockSignals(True)
        self.season_combo.clear()
        self.season_combo.blockSignals(False)
        self.episodes.clear()
        self._show_page(1)
        if show.season_counts:
            self._fill_seasons(show)
            return
        self.status.setText("Carico le stagioni…")
        client = self.client

        def details():
            full = client.tv_details(show.tmdb_id)
            if full is not None:
                show.season_counts = full.season_counts
            return show

        self._ep_worker = CallWorker(details)
        self._ep_worker.result.connect(self._on_details)
        self._ep_worker.error.connect(self._on_details_error)
        start_thread(self._ep_worker)

    def _on_details(self, show: MovieMatch) -> None:
        if self.sender() is self._ep_worker and show is self._show:
            self._fill_seasons(show)

    def _on_details_error(self, _message: str) -> None:
        if self.sender() is self._ep_worker and self._show is not None:
            self._fill_seasons(self._show)  # senza internet: stagioni ed episodi a numero

    def _fill_seasons(self, show: MovieMatch) -> None:
        counts = {int(k): v for k, v in (show.season_counts or {}).items() if str(k).lstrip("-").isdigit()}
        seasons = sorted(counts, key=lambda s: (s == 0, s)) or list(range(1, 11))
        current = self.movie.episode.season if self.movie.episode and self.movie.episode.season is not None else None
        self.season_combo.blockSignals(True)
        self.season_combo.clear()
        for s in seasons:
            self.season_combo.addItem(season_name(s), s)
        index = seasons.index(current) if current in seasons else (seasons.index(1) if 1 in seasons else 0)
        self.season_combo.setCurrentIndex(index)
        self.season_combo.blockSignals(False)
        self._load_season()

    def _load_season(self) -> None:
        show, season = self._show, self.season_combo.currentData()
        if show is None or season is None:
            return
        self.episodes.clear()
        self.status.setText("Carico gli episodi…")
        client = self.client

        def listing():
            try:
                client.season_episodes(show, season)
            except Exception:  # noqa: BLE001 - offline: si mostrano i numeri
                pass
            return season

        self._ep_worker = CallWorker(listing)
        self._ep_worker.result.connect(self._fill_episodes)
        self._ep_worker.error.connect(lambda _m: None)
        start_thread(self._ep_worker)

    def _fill_episodes(self, season: int) -> None:
        if self.sender() is not self._ep_worker or season != self.season_combo.currentData():
            return
        show = self._show
        listing = season_listing(show, season)
        if listing is None:
            count = int((show.season_counts or {}).get(str(season)) or 0) or 30
            listing = [[n, "", ""] for n in range(1, count + 1)]
            self.status.setText("Titoli degli episodi non disponibili (senza internet): scegli il numero.")
        else:
            order = " (numerazione italiana)" if episode_order(show) == "ita" else ""
            self.status.setText(f"{len(listing)} episodi{order}")
        self.episodes.clear()
        current = None
        if self.movie.episode and self.movie.episode.season == season and self.movie.episode.episodes:
            current = self.movie.episode.episodes[0]
        for num, name, date in listing:
            text = f"{num:>3}   {name}" if name and not is_generic_title(name) else f"{num:>3}   Episodio {num}"
            if date:
                text += f"   ·   {date[:4]}"
            item = QListWidgetItem(text)
            item.setData(Qt.ItemDataRole.UserRole, (num, name or None))
            self.episodes.addItem(item)
            if num == current:
                self.episodes.setCurrentItem(item)
        if self.episodes.currentItem() is None and self.episodes.count():
            self.episodes.setCurrentRow(0)

    def _choose_episode(self) -> None:
        item = self.episodes.currentItem()
        if item is None or self._show is None:
            return
        self.episode_num, self.episode_name = item.data(Qt.ItemDataRole.UserRole)
        self.season = self.season_combo.currentData()
        self.chosen = self._show
        self.accept()

    def _clear(self) -> None:
        self.cleared = True
        self.accept()

    def done(self, result: int) -> None:  # noqa: D401
        try:
            self.loader.loaded.disconnect(self._poster_loaded)
        except (RuntimeError, TypeError):
            pass
        super().done(result)


# Generi di TMDb in italiano: usati se la lista non è ancora stata scaricata.
DEFAULT_GENRES = [
    "Azione", "Avventura", "Animazione", "Commedia", "Crime", "Documentario", "Dramma",
    "Famiglia", "Fantasy", "Fantascienza", "Guerra", "Horror", "Musica", "Mistero",
    "Romance", "Sportivo", "Storia", "Televisione film", "Thriller", "Western",
]


class GenreDialog(QDialog):
    """Scelta manuale del genere (e, per i film non riconosciuti, di titolo e anno)."""

    COLUMNS = 4

    def __init__(self, movies: list[MovieFile], genres: list[str], parent: QWidget | None = None):
        super().__init__(parent)
        self.movies = movies
        self.single = movies[0] if len(movies) == 1 else None
        self.editable_identity = self.single is not None and self.single.match is None
        self.reset_genre = False
        self.result_genre: str | None = None
        self.result_title: str | None = None
        self.result_year: int | None = None

        self.setWindowTitle("Scegli il genere")
        self.setMinimumWidth(620)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(26, 22, 26, 22)
        lay.setSpacing(12)

        title = QLabel("Scegli il genere" if not self.editable_identity else "Sistema il film a mano")
        title.setFont(theme.display_font(24))
        lay.addWidget(title)
        if self.single:
            sub = QLabel(f"File: {self.single.path.name}")
        else:
            sub = QLabel(f"{len(movies)} film selezionati: riceveranno tutti lo stesso genere.")
        sub.setObjectName("muted")
        sub.setWordWrap(True)
        lay.addWidget(sub)

        # --- titolo e anno (solo per un film non riconosciuto)
        if self.editable_identity:
            m = self.single
            row = QHBoxLayout()
            col1, col2 = QVBoxLayout(), QVBoxLayout()
            col1.addWidget(QLabel("TITOLO", objectName="sectionTitle"))
            self.title_edit = QLineEdit(m.manual_title or m.parsed.title)
            self.title_edit.setPlaceholderText("Titolo del film")
            col1.addWidget(self.title_edit)
            col2.addWidget(QLabel("ANNO", objectName="sectionTitle"))
            self.year_spin = QSpinBox()
            self.year_spin.setRange(0, 2100)
            self.year_spin.setSpecialValueText("—")
            self.year_spin.setValue(m.manual_year or m.parsed.year or 0)
            self.year_spin.setFixedWidth(110)
            col2.addWidget(self.year_spin)
            row.addLayout(col1, 1)
            row.addLayout(col2)
            lay.addLayout(row)
            self.title_edit.textChanged.connect(self._update_preview)
            self.year_spin.valueChanged.connect(self._update_preview)
        elif self.single and self.single.match:
            m = self.single.match
            info = QLabel(f"Film riconosciuto da TMDb: <b>{m.title}</b>{f' ({m.year})' if m.year else ''}"
                          f"<br><span style='color:{theme.MUTED}'>Genere TMDb: {m.genre or 'nessuno'}</span>")
            info.setTextFormat(Qt.TextFormat.RichText)
            lay.addWidget(info)

        # --- generi a pillola
        lay.addSpacing(4)
        lay.addWidget(QLabel("GENERE", objectName="sectionTitle"))
        current = self._current_genre()
        names = list(dict.fromkeys([*genres, *( [current] if current else [] )]))
        names.sort(key=str.lower)
        grid = QGridLayout()
        grid.setSpacing(8)
        self.group = QButtonGroup(self)
        self.group.setExclusive(True)
        for i, name in enumerate(names):
            btn = QPushButton(name, objectName="genreChip", checkable=True)
            btn.setCursor(Qt.CursorShape.PointingHandCursor)
            btn.setChecked(name == current)
            self.group.addButton(btn)
            grid.addWidget(btn, i // self.COLUMNS, i % self.COLUMNS)
        self.group.buttonClicked.connect(self._chip_clicked)
        lay.addLayout(grid)

        custom_row = QHBoxLayout()
        self.custom = QLineEdit()
        self.custom.setPlaceholderText("…oppure scrivi un genere tuo (es. Saghe, Cinepanettoni)")
        self.custom.textEdited.connect(self._custom_edited)
        custom_row.addWidget(self.custom, 1)
        lay.addLayout(custom_row)

        self.preview = QLabel("")
        self.preview.setWordWrap(True)
        self.preview.setStyleSheet(f"color: {theme.GOLD};")
        lay.addWidget(self.preview)

        # --- pulsanti
        buttons = QHBoxLayout()
        if any(m.manual_genre for m in movies) and any(m.match for m in movies):
            reset = QPushButton("Usa il genere di TMDb", objectName="ghostButton")
            set_icon(reset, "undo", theme.TEXT)
            reset.clicked.connect(self._reset)
            buttons.addWidget(reset)
        buttons.addStretch(1)
        cancel = QPushButton("Annulla", objectName="ghostButton")
        cancel.clicked.connect(self.reject)
        self.ok = QPushButton("Salva", objectName="goldButton")
        self.ok.setDefault(True)
        self.ok.clicked.connect(self._accept)
        buttons.addWidget(cancel)
        buttons.addWidget(self.ok)
        lay.addLayout(buttons)
        self._update_preview()

    def _current_genre(self) -> str | None:
        found = {m.genre() for m in self.movies}
        return found.pop() if len(found) == 1 else None

    def _chosen_genre(self) -> str | None:
        text = self.custom.text().strip()
        if text:
            return safe_filename(text[:1].upper() + text[1:])
        btn = self.group.checkedButton()
        return btn.text() if btn else None

    def _chip_clicked(self, _btn) -> None:
        self.custom.clear()
        self._update_preview()

    def _custom_edited(self, text: str) -> None:
        if text.strip():
            # deseleziona le pillole: vale il testo scritto
            self.group.setExclusive(False)
            for b in self.group.buttons():
                b.setChecked(False)
            self.group.setExclusive(True)
        self._update_preview()

    def _update_preview(self) -> None:
        genre = self._chosen_genre()
        if self.single:
            m = self.single
            if self.editable_identity:
                t = self.title_edit.text().strip()
                y = self.year_spin.value() or None
                name = safe_filename(f"{t} ({y})" if y else t) if t else m.path.stem
                if t and m.parsed.part:
                    name += f" - CD{m.parsed.part}"
                ext = m.path.suffix.lower() if t else m.path.suffix
            else:
                name, ext = new_base_name(m), m.path.suffix.lower()
            folder = genre or "?"
            self.preview.setText(f"Diventerà:  {folder}\{name}{ext}")
        else:
            self.preview.setText(f"Cartella:  {genre}\\" if genre else "Scegli un genere.")
        self.ok.setEnabled(bool(genre) or (self.editable_identity and bool(self.title_edit.text().strip())))

    def _reset(self) -> None:
        self.reset_genre = True
        self.accept()

    def _accept(self) -> None:
        self.result_genre = self._chosen_genre()
        if self.editable_identity:
            self.result_title = self.title_edit.text().strip() or None
            self.result_year = self.year_spin.value() or None
        self.accept()
