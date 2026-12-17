"""Finestra principale di Reorder Film."""

from __future__ import annotations

import os
import subprocess
import urllib.parse
import sys
import time
from collections import Counter
from pathlib import Path

from PySide6.QtCore import QItemSelectionModel, QModelIndex, QSize, Qt, QTimer, QUrl
from PySide6.QtGui import QAction, QDesktopServices, QFont, QIcon, QKeySequence, QPixmap, QShortcut
from PySide6.QtWidgets import (
    QAbstractItemView, QButtonGroup, QCheckBox, QComboBox, QCompleter, QFileDialog, QFrame, QGridLayout, QHBoxLayout, QInputDialog,
    QHeaderView, QLabel, QLineEdit, QListView, QMainWindow, QMenu, QMessageBox, QProgressBar,
    QPushButton, QScrollArea, QSizePolicy, QSplitter, QStackedWidget, QTableView, QVBoxLayout, QWidget,
)

from .. import APP_NAME, organizer, trash
from ..config import Settings
from ..library import DB_NAME, LIBRARY_DIR, Library
from ..videoinfo import QUALITIES
from ..organizer import MovieFile, split_part
from ..parser import parse_filename
from ..tmdb import TMDbClient
from . import theme
from .attribution import AboutDialog, TmdbBadge
from .dialogs import DEFAULT_GENRES, GenreDialog, ManualSearchDialog, SettingsDialog
from .model import MovieFilter, MovieModel
from .home import HomeView, build_sections
from .series_dialog import SeriesDialog
from .home import saga_ids as home_saga_ids
from .widgets import MOVIE_ROLE, EmptyState, FilmStripHeader, PosterDelegate, StatCard, app_icon
from .workers import AnalyzeWorker, ApplyWorker, PosterLoader, UndoWorker, start_thread, wait_all_threads


class MainWindow(QMainWindow):
    def __init__(self):
        super().__init__()
        self.settings = Settings.load()
        self.client: TMDbClient | None = TMDbClient(self.settings.api_key) if self.settings.api_key else None
        self.loader = PosterLoader(self)
        self.loader.client = self.client
        self.model = MovieModel(self.loader, self)
        self.proxy = MovieFilter(self)
        self.proxy.setSourceModel(self.model)
        self.worker = None
        self.root: Path | None = None
        self.library: Library | None = None
        self.busy = False

        self._plan_timer = QTimer(self, singleShot=True, interval=120, timeout=self._replan)
        self._stats_timer = QTimer(self, interval=400, timeout=self._update_stats)
        # la ricerca parte quando si smette di scrivere (con 10.000 film ogni filtro costa)
        self._last_play: tuple = ()
        self._last_play_at = 0.0
        self._search_timer = QTimer(self, singleShot=True, interval=220, timeout=self._apply_search)

        self.setWindowTitle(APP_NAME)
        self.setWindowIcon(app_icon())
        self.resize(1440, 920)
        self.setMinimumSize(1100, 700)
        self._build_ui()
        self.model.dataChanged.connect(self._on_model_changed)
        self._update_undo_button()

        self._warned_blocked: set[str] = set()
        if self.settings.last_folder:
            self.path_edit.setText(self.settings.last_folder)
        if not self.settings.api_key:
            QTimer.singleShot(300, lambda: self.open_settings(first_run=True))
        elif self.settings.last_folder:
            # Apertura istantanea: se l'ultima collezione ha l'archivio (e il disco è
            # collegato) la si riapre subito, senza premere Analizza
            last = Path(self.settings.last_folder)
            try:
                has_library = (last / LIBRARY_DIR / DB_NAME).is_file()
            except OSError:
                has_library = False
            if has_library:
                QTimer.singleShot(250, self.analyze)

    # ================================================================== UI
    def _build_ui(self) -> None:
        central = QWidget(objectName="central")
        self.setCentralWidget(central)
        outer = QVBoxLayout(central)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.setSpacing(0)

        # --- intestazione
        header = FilmStripHeader()
        hl = QHBoxLayout(header)
        hl.setContentsMargins(0, 22, 24, 22)
        hl.addStretch(1)
        about_btn = QPushButton("ⓘ  Informazioni")
        about_btn.setObjectName("ghostButton")
        about_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        about_btn.clicked.connect(self.open_about)
        hl.addWidget(about_btn)
        settings_btn = QPushButton("⚙  Impostazioni")
        settings_btn.setObjectName("ghostButton")
        settings_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        settings_btn.clicked.connect(lambda: self.open_settings())
        hl.addWidget(settings_btn)
        outer.addWidget(header)

        body = QWidget()
        bl = QVBoxLayout(body)
        bl.setContentsMargins(24, 18, 24, 12)
        bl.setSpacing(14)
        outer.addWidget(body, 1)

        # --- cartella, con l'interruttore Cineportale / Riorganizza
        row = QHBoxLayout()
        row.setSpacing(10)
        mode_box = QFrame(objectName="segmentBox")
        ml = QHBoxLayout(mode_box)
        ml.setContentsMargins(3, 3, 3, 3)
        ml.setSpacing(2)
        mode_group = QButtonGroup(self)
        mode_group.setExclusive(True)
        self.cinema_btn = QPushButton("🎬  Cineportale", objectName="segment", checkable=True)
        self.cinema_btn.setToolTip("Sfoglia e guarda la collezione")
        self.organize_btn = QPushButton("🛠  Riorganizza", objectName="segment", checkable=True)
        self.organize_btn.setToolTip("Numeri, opzioni e «Ciak, si gira!» per sistemare i file sul disco")
        for b, mode in ((self.cinema_btn, "cinema"), (self.organize_btn, "organize")):
            b.setCursor(Qt.CursorShape.PointingHandCursor)
            b.setMinimumHeight(38)
            b.clicked.connect(lambda _c=False, m=mode: self._set_mode(m))
            mode_group.addButton(b)
            ml.addWidget(b)
        row.addWidget(mode_box)
        self.path_edit = QLineEdit(objectName="pathEdit")
        self.path_edit.setPlaceholderText("Percorso della cartella con i tuoi film, es.  D:\\Film")
        self.path_edit.returnPressed.connect(self.analyze)
        browse = QPushButton("📂  Sfoglia…")
        browse.setCursor(Qt.CursorShape.PointingHandCursor)
        browse.clicked.connect(self.browse)
        self.analyze_btn = QPushButton("ANALIZZA", objectName="goldButton")
        self.analyze_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.analyze_btn.setMinimumWidth(150)
        self.analyze_btn.setMinimumHeight(44)
        self.analyze_btn.clicked.connect(self.analyze)
        browse.setMinimumHeight(44)
        row.addWidget(self.path_edit, 1)
        row.addWidget(browse)
        row.addWidget(self.analyze_btn)
        bl.addLayout(row)

        # --- avanzamento
        prog_row = QHBoxLayout()
        self.progress = QProgressBar()
        self.progress.setTextVisible(False)
        self.progress.setVisible(False)
        self.progress_label = QLabel("", objectName="muted")
        prog_row.addWidget(self.progress, 1)
        prog_row.addWidget(self.progress_label)
        bl.addLayout(prog_row)

        # --- statistiche
        stats = QHBoxLayout()
        stats.setSpacing(12)
        self.stat_total = StatCard("Film e serie", theme.TEXT)
        self.stat_matched = StatCard("Riconosciuti", theme.GREEN)
        self.stat_unmatched = StatCard("Da verificare", theme.ORANGE)
        self.stat_genres = StatCard("Generi", theme.GOLD)
        for card in (self.stat_total, self.stat_matched, self.stat_unmatched, self.stat_genres):
            stats.addWidget(card)
        self.stats_box = QWidget()
        self.stats_box.setLayout(stats)
        stats.setContentsMargins(0, 0, 0, 0)
        bl.addWidget(self.stats_box)

        # --- barra strumenti della collezione
        tools = QHBoxLayout()
        tools.setSpacing(10)
        seg = QFrame(objectName="segmentBox")
        sl = QHBoxLayout(seg)
        sl.setContentsMargins(3, 3, 3, 3)
        sl.setSpacing(2)
        self.home_btn = QPushButton("⌂  Home", objectName="segment", checkable=True)
        self.grid_btn = QPushButton("▦  Locandine", objectName="segment", checkable=True)
        self.list_btn = QPushButton("☰  Elenco", objectName="segment", checkable=True)
        group = QButtonGroup(self)
        group.setExclusive(True)
        self.home_btn.clicked.connect(lambda: self._set_view("home"))
        for b in (self.home_btn, self.grid_btn, self.list_btn):
            b.setCursor(Qt.CursorShape.PointingHandCursor)
            group.addButton(b)
            sl.addWidget(b)
        self.grid_btn.clicked.connect(lambda: self._set_view("grid"))
        self.list_btn.clicked.connect(lambda: self._set_view("list"))
        tools.addWidget(seg)

        self.search_edit = QLineEdit()
        self.search_edit.setPlaceholderText("🔍  Cerca nella collezione…")
        self.search_edit.setClearButtonEnabled(True)
        self.search_edit.textChanged.connect(lambda _t: self._search_timer.start())
        tools.addWidget(self.search_edit, 1)

        # seconda riga: i filtri
        filters = QHBoxLayout()
        filters.setSpacing(10)
        kind_box = QFrame(objectName="segmentBox")
        kl = QHBoxLayout(kind_box)
        kl.setContentsMargins(3, 3, 3, 3)
        kl.setSpacing(2)
        kind_group = QButtonGroup(self)
        kind_group.setExclusive(True)
        self.content_btns = {}
        for key, label in (("", "Tutti"), ("film", "🎬  Film"), ("tv", "📺  Serie TV")):
            b = QPushButton(label, objectName="segment", checkable=True)
            b.setCursor(Qt.CursorShape.PointingHandCursor)
            b.clicked.connect(lambda _c=False, k=key: self._set_content(k))
            kind_group.addButton(b)
            kl.addWidget(b)
            self.content_btns[key] = b
        self.content_btns[""].setChecked(True)
        filters.addWidget(kind_box)
        self.genre_combo = QComboBox()
        self.genre_combo.setMinimumWidth(190)
        self.genre_combo.addItem("Tutti i generi", "")
        self.genre_combo.currentIndexChanged.connect(
            lambda _i: self.proxy.set_filters(genre=self.genre_combo.currentData() or "")
        )
        filters.addWidget(self.genre_combo)

        # Registi: i più presenti in alto; si può anche scrivere per cercarne uno
        self.director_combo = QComboBox()
        self.director_combo.setMinimumWidth(210)
        self.director_combo.setEditable(True)
        self.director_combo.setInsertPolicy(QComboBox.InsertPolicy.NoInsert)
        self.director_combo.completer().setFilterMode(Qt.MatchFlag.MatchContains)
        self.director_combo.completer().setCompletionMode(QCompleter.CompletionMode.PopupCompletion)
        self.director_combo.lineEdit().setPlaceholderText("Tutti i registi")
        self.director_combo.addItem("Tutti i registi", "")
        self.director_combo.currentIndexChanged.connect(
            lambda _i: self.proxy.set_filters(director=self.director_combo.currentData() or "")
        )
        filters.addWidget(self.director_combo)

        # Anno: i decenni, ognuno con i suoi anni subito sotto
        self.period_combo = QComboBox()
        self.period_combo.setMinimumWidth(160)
        self.period_combo.setMaxVisibleItems(20)
        self.period_combo.addItem("Tutti gli anni", "")
        self.period_combo.currentIndexChanged.connect(
            lambda _i: self.proxy.set_filters(period=self.period_combo.currentData() or "")
        )
        filters.addWidget(self.period_combo)

        # Qualità letta dal file, più l'avviso sull'audio italiano
        self.quality_combo = QComboBox()
        self.quality_combo.setMinimumWidth(190)
        self.quality_combo.addItem("Tutte le qualità", "")
        self.quality_combo.currentIndexChanged.connect(
            lambda _i: self.proxy.set_filters(quality=self.quality_combo.currentData() or "")
        )
        filters.addWidget(self.quality_combo)

        self.status_combo = QComboBox()
        self.status_combo.setMinimumWidth(170)
        self.status_combo.addItem("Tutti i film", "all")
        self.status_combo.addItem("Riconosciuti", "matched")
        self.status_combo.addItem("Da verificare", "unmatched")
        self.status_combo.addItem("Scelti a mano", "manual")
        self.status_combo.addItem("Doppioni", "dup")
        self.status_combo.addItem("Saghe", "saga")
        self.status_combo.currentIndexChanged.connect(
            lambda _i: self.proxy.set_filters(status=self.status_combo.currentData())
        )
        filters.addWidget(self.status_combo)
        self.reset_filters_btn = QPushButton("✕  Azzera filtri", objectName="ghostButton")
        self.reset_filters_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.reset_filters_btn.clicked.connect(self.reset_filters)
        filters.addWidget(self.reset_filters_btn)
        filters.addStretch(1)

        self.sort_combo = QComboBox()
        self.sort_combo.setMinimumWidth(210)
        for label, mode in (("Ordina: titolo", "title"), ("Ordina: aggiunti di recente", "added"),
                            ("Ordina: anno, dal più recente", "year_desc"), ("Ordina: anno, dal più vecchio", "year_asc"),
                            ("Ordina: voto TMDb", "vote"), ("Ordina: durata", "duration"), ("Ordina: qualità", "quality")):
            self.sort_combo.addItem(label, mode)
        self.sort_combo.currentIndexChanged.connect(lambda _i: self.proxy.set_sort(self.sort_combo.currentData()))
        # scegliere un filtro dalla Home porta alle locandine filtrate
        for combo in (self.genre_combo, self.director_combo, self.period_combo, self.quality_combo,
                      self.status_combo, self.sort_combo):
            combo.currentIndexChanged.connect(lambda i: i > 0 and self._leave_home_for_results())
        tools.addWidget(self.sort_combo)

        self.select_all = QCheckBox("Seleziona tutti")
        self.select_all.setChecked(True)
        self.select_all.clicked.connect(self._toggle_all)
        tools.addWidget(self.select_all)
        bl.addLayout(tools)
        bl.addLayout(filters)

        # --- area centrale: viste + dettaglio
        splitter = QSplitter(Qt.Orientation.Horizontal)
        splitter.setHandleWidth(1)
        splitter.setStyleSheet(f"QSplitter::handle {{ background: {theme.BORDER}; }}")
        self.stack = QStackedWidget()
        self.empty = EmptyState()
        self.stack.addWidget(self.empty)

        self.grid = QListView()
        self.grid.setViewMode(QListView.ViewMode.IconMode)
        self.grid.setResizeMode(QListView.ResizeMode.Adjust)
        self.grid.setMovement(QListView.Movement.Static)
        self.grid.setUniformItemSizes(True)
        self.grid.setLayoutMode(QListView.LayoutMode.Batched)
        self.grid.setBatchSize(200)
        self.grid.setMouseTracking(True)
        delegate = PosterDelegate(self.grid)
        delegate.play_requested.connect(self._activate)
        self.grid.setItemDelegate(delegate)
        self.grid.setModel(self.proxy)
        self.grid.setSelectionMode(QAbstractItemView.SelectionMode.ExtendedSelection)
        self.grid.setVerticalScrollMode(QAbstractItemView.ScrollMode.ScrollPerPixel)
        self.grid.verticalScrollBar().setSingleStep(30)
        self.stack.addWidget(self.grid)

        self.table = QTableView()
        self.table.setModel(self.proxy)
        self.table.setSortingEnabled(True)
        self.table.sortByColumn(-1, Qt.SortOrder.AscendingOrder)
        self.table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.table.setSelectionMode(QAbstractItemView.SelectionMode.ExtendedSelection)
        self.table.setAlternatingRowColors(True)
        self.table.verticalHeader().setVisible(False)
        self.table.verticalHeader().setDefaultSectionSize(54)
        self.table.setIconSize(QSize(30, 45))
        self.table.setShowGrid(False)
        self.table.setWordWrap(False)
        self.table.setVerticalScrollMode(QAbstractItemView.ScrollMode.ScrollPerPixel)
        hh = self.table.horizontalHeader()
        hh.setHighlightSections(False)
        hh.setSectionResizeMode(0, QHeaderView.ResizeMode.Interactive)
        hh.setSectionResizeMode(2, QHeaderView.ResizeMode.Interactive)
        hh.setSectionResizeMode(3, QHeaderView.ResizeMode.Stretch)
        # un clic sull'intestazione dell'elenco ordina per quella colonna
        hh.sortIndicatorChanged.connect(self._on_header_sort)
        hh.resizeSection(0, 320)
        hh.resizeSection(1, 130)
        hh.resizeSection(2, 300)
        hh.resizeSection(4, 120)
        self.stack.addWidget(self.table)
        splitter.addWidget(self.stack)

        for view in (self.grid, self.table):
            view.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
            view.customContextMenuRequested.connect(lambda pos, v=view: self._context_menu(v, pos))
            # "activated" = doppio clic oppure Invio sul film
            view.activated.connect(lambda idx: self._activate(self._movie_at(idx)))
            view.selectionModel().currentChanged.connect(lambda cur, _prev: self._show_detail(self._movie_at(cur)))

        # Home: una riga di locandine per categoria
        self.home = HomeView()
        self.home.current_changed.connect(self._show_detail)
        self.home.activated.connect(self._activate)
        self.home.play_requested.connect(self._activate)
        self.home.see_all.connect(self._see_all)
        self.home.context_menu.connect(self._context_menu)
        self.stack.addWidget(self.home)
        self._home_dirty = True

        self.detail = self._build_detail()
        splitter.addWidget(self.detail)
        splitter.setStretchFactor(0, 1)
        splitter.setStretchFactor(1, 0)
        splitter.setSizes([1000, 340])
        bl.addWidget(splitter, 1)

        # --- barra azioni
        bar = self.action_bar = QFrame(objectName="actionBar")
        al = QHBoxLayout(bar)
        al.setContentsMargins(24, 14, 24, 14)
        al.setSpacing(22)
        opts = QGridLayout()
        opts.setHorizontalSpacing(28)
        opts.setVerticalSpacing(6)
        self.opt_rename = QCheckBox("Rinomina i file con il titolo italiano  —  Titolo (Anno)")
        self.opt_organize = QCheckBox("Organizza in «Film» e «Serie TV», per genere")
        self.opt_unmatched = QCheckBox("Metti i film non riconosciuti in «Da verificare»")
        self.opt_sagas = QCheckBox("Raggruppa le saghe in una cartella")
        self.opt_sagas.setToolTip("Es. Fantasy\\Il Signore degli Anelli\\… — tutta la saga nello stesso genere")
        self.opt_rename.setChecked(self.settings.rename)
        self.opt_organize.setChecked(self.settings.organize)
        self.opt_unmatched.setChecked(self.settings.unmatched_folder)
        self.opt_sagas.setChecked(self.settings.group_sagas)
        for i, cb in enumerate((self.opt_rename, self.opt_organize, self.opt_sagas, self.opt_unmatched)):
            cb.toggled.connect(self._options_changed)
            opts.addWidget(cb, i % 2, i // 2)
        al.addLayout(opts)
        al.addStretch(1)
        badge = TmdbBadge()
        badge.clicked.connect(self.open_about)
        al.addWidget(badge, 0, Qt.AlignmentFlag.AlignBottom)
        self.summary = QLabel("", objectName="muted")
        self.summary.setAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
        al.addWidget(self.summary)
        self.undo_btn = QPushButton("↶  Annulla ultima operazione", objectName="ghostButton")
        self.undo_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.undo_btn.clicked.connect(self.undo)
        al.addWidget(self.undo_btn)
        self.action_btn = QPushButton("🎬  CIAK, SI GIRA!", objectName="actionButton")
        self.action_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.action_btn.setToolTip("Rinomina e organizza tutti i film selezionati")
        self.action_btn.clicked.connect(self.apply)
        al.addWidget(self.action_btn)
        outer.addWidget(bar)

        self.opt_unmatched.setEnabled(self.opt_organize.isChecked())
        self.opt_sagas.setEnabled(self.opt_organize.isChecked())
        # la Home è la nuova vista iniziale: la si mostra una volta anche a chi usava le locandine
        if not self.settings.extra.get("home_presentata"):
            self.settings.view_mode = "home"
            self.settings.extra["home_presentata"] = True
            self.settings.save()
        self._set_view(self.settings.view_mode, save=False)
        self._set_mode(self.settings.extra.get("modalita", "cinema"), save=False)
        self._set_collection_enabled(False)
        QShortcut(QKeySequence("Ctrl+F"), self, activated=self.search_edit.setFocus)
        QShortcut(QKeySequence(Qt.Key.Key_Space), self.grid, activated=self._toggle_current,
                  context=Qt.ShortcutContext.WidgetWithChildrenShortcut)
        QShortcut(QKeySequence(Qt.Key.Key_Space), self.table, activated=self._toggle_current,
                  context=Qt.ShortcutContext.WidgetWithChildrenShortcut)

    def _build_detail(self) -> QWidget:
        panel = QFrame(objectName="detailPanel")
        panel.setMinimumWidth(300)
        panel.setMaximumWidth(420)
        outer = QVBoxLayout(panel)
        outer.setContentsMargins(0, 0, 0, 0)
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        outer.addWidget(scroll)
        inner = QWidget()
        scroll.setWidget(inner)
        lay = QVBoxLayout(inner)
        lay.setContentsMargins(22, 20, 22, 20)
        lay.setSpacing(10)

        self.d_poster = QLabel()
        self.d_poster.setFixedSize(220, 330)
        self.d_poster.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.d_poster.setStyleSheet(f"background: {theme.SURFACE_2}; border-radius: 12px; color: {theme.MUTED};")
        lay.addWidget(self.d_poster, 0, Qt.AlignmentFlag.AlignHCenter)

        self.d_title = QLabel("Nessun film selezionato")
        self.d_title.setFont(theme.display_font(22))
        self.d_title.setWordWrap(True)
        lay.addWidget(self.d_title)
        self.d_meta = QLabel("", objectName="muted")
        self.d_meta.setWordWrap(True)
        lay.addWidget(self.d_meta)
        self.d_genres = QLabel("")
        self.d_genres.setWordWrap(True)
        self.d_genres.setTextFormat(Qt.TextFormat.RichText)
        lay.addWidget(self.d_genres)
        self.d_video = QLabel("")
        self.d_video.setWordWrap(True)
        self.d_video.setTextFormat(Qt.TextFormat.RichText)
        lay.addWidget(self.d_video)
        self.d_series = QLabel("")
        self.d_series.setWordWrap(True)
        self.d_series.setTextFormat(Qt.TextFormat.RichText)
        lay.addWidget(self.d_series)
        self.d_overview = QLabel("")
        self.d_overview.setWordWrap(True)
        self.d_overview.setStyleSheet(f"color: #cfcbd8; line-height: 140%;")
        lay.addWidget(self.d_overview)

        # Film simili (consigliati da TMDb): prima quelli che hai, poi gli altri
        self.d_similar_title = QLabel("FILM SIMILI", objectName="sectionTitle")
        lay.addWidget(self.d_similar_title)
        self.d_similar_box = QWidget()
        self.d_similar_lay = QVBoxLayout(self.d_similar_box)
        self.d_similar_lay.setContentsMargins(0, 0, 0, 0)
        self.d_similar_lay.setSpacing(4)
        lay.addWidget(self.d_similar_box)

        lay.addSpacing(6)
        lay.addWidget(QLabel("FILE ATTUALE", objectName="sectionTitle"))
        self.d_file = QLabel("", objectName="muted")
        self.d_file.setWordWrap(True)
        self.d_file.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        lay.addWidget(self.d_file)
        lay.addWidget(QLabel("DIVENTERÀ", objectName="sectionTitle"))
        self.d_target = QLabel("")
        self.d_target.setWordWrap(True)
        self.d_target.setStyleSheet(f"color: {theme.GOLD};")
        self.d_target.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        lay.addWidget(self.d_target)

        lay.addSpacing(6)
        self.d_play = QPushButton("▶   GUARDA IL FILM", objectName="playButton")
        self.d_play.setCursor(Qt.CursorShape.PointingHandCursor)
        self.d_play.setToolTip("Apre il film con il tuo lettore video predefinito (doppio clic o Invio)")
        self.d_play.clicked.connect(lambda: self._activate(self._current_movie()))
        lay.addWidget(self.d_play)
        self.d_trailer = QPushButton("🎬  Trailer")
        self.d_trailer.setObjectName("goldButton")
        self.d_trailer.setCursor(Qt.CursorShape.PointingHandCursor)
        self.d_trailer.clicked.connect(lambda: self.open_trailer(self._current_movie()))
        lay.addWidget(self.d_trailer)
        self.d_genre = QPushButton("🏷  Cambia genere…")
        self.d_genre.clicked.connect(lambda: self.edit_genre(self._selected_movies()))
        self.d_search = QPushButton("🔎  Non è questo film? Cerca…")
        self.d_search.clicked.connect(lambda: self.manual_search(self._current_movie()))
        self.d_open = QPushButton("📂  Mostra nella cartella", objectName="ghostButton")
        self.d_open.clicked.connect(lambda: self._reveal(self._current_movie()))
        lay.addWidget(self.d_genre)
        lay.addWidget(self.d_search)
        lay.addWidget(self.d_open)

        # Doppioni: le altre copie dello stesso film e il tasto per eliminarne una
        self.d_dup_title = QLabel("", objectName="sectionTitle")
        self.d_dup_title.setStyleSheet(f"color: {theme.RED};")
        lay.addWidget(self.d_dup_title)
        self.d_dup = QLabel("")
        self.d_dup.setWordWrap(True)
        self.d_dup.setTextFormat(Qt.TextFormat.RichText)
        lay.addWidget(self.d_dup)
        self.d_delete = QPushButton("🗑  Elimina questo file…")
        self.d_delete.setStyleSheet(
            f"QPushButton {{ color: {theme.RED}; border: 1px solid {theme.RED}; border-radius: 8px; padding: 9px; }}"
            f"QPushButton:hover {{ background: {theme.RED}; color: white; }}")
        self.d_delete.setCursor(Qt.CursorShape.PointingHandCursor)
        self.d_delete.clicked.connect(lambda: self.delete_movie(self._current_movie()))
        lay.addWidget(self.d_delete)
        lay.addStretch(1)
        self._show_detail(None)
        return panel

    # ============================================================ helpers UI
    def _set_view(self, mode: str, save: bool = True) -> None:
        mode = mode if mode in ("home", "grid", "list") else "home"
        {"home": self.home_btn, "grid": self.grid_btn, "list": self.list_btn}[mode].setChecked(True)
        cards = mode != "list"  # nell'Elenco ogni episodio ha la sua riga
        if self.proxy.cards != cards:
            self.proxy.cards = cards
            self.proxy.invalidateFilter()
        if self.model.movies:
            if mode == "home" and self._home_dirty:
                self._refresh_home()
            self.stack.setCurrentWidget({"home": self.home, "grid": self.grid, "list": self.table}[mode])
            self._show_detail(self._current_movie())
        if save:
            self.settings.view_mode = mode
            self.settings.save()

    def _current_view(self) -> QAbstractItemView:
        return self.table if self.list_btn.isChecked() else self.grid

    def _view_mode(self) -> str:
        return "home" if self.home_btn.isChecked() else "list" if self.list_btn.isChecked() else "grid"

    def _in_home(self) -> bool:
        return self.home_btn.isChecked()

    def _refresh_home(self) -> None:
        self.proxy.saga_ids = home_saga_ids(self.model.movies)
        if self._in_home() or self.stack.currentWidget() is self.home:
            self.home.rebuild(self.model, build_sections(self.model.movies, self.proxy.content))
            self._home_dirty = False
        else:
            self._home_dirty = True

    def _see_all(self, spec: dict) -> None:
        """«Vedi tutti» di una riga della Home: le locandine con quel filtro/ordinamento."""
        self.reset_filters()
        for key, combo in (("genre", self.genre_combo), ("director", self.director_combo),
                           ("period", self.period_combo), ("quality", self.quality_combo),
                           ("status", self.status_combo), ("sort", self.sort_combo)):
            if key in spec:
                i = combo.findData(spec[key])
                if i >= 0:
                    combo.setCurrentIndex(i)
        self._set_view("grid")

    def _leave_home_for_results(self) -> None:
        """Cercando o filtrando dalla Home si passa alle locandine filtrate."""
        if self._in_home() and self.model.movies:
            self._set_view("grid")

    def _movie_at(self, proxy_index: QModelIndex) -> MovieFile | None:
        if not proxy_index.isValid():
            return None
        return proxy_index.data(MOVIE_ROLE)

    def _current_movie(self) -> MovieFile | None:
        if self._in_home():
            return self.home.current_movie
        return self._movie_at(self._current_view().currentIndex())

    def _set_collection_enabled(self, enabled: bool) -> None:
        for w in (self.search_edit, self.genre_combo, self.director_combo, self.period_combo, self.quality_combo,
                  self.status_combo, self.sort_combo, self.reset_filters_btn, self.select_all):
            w.setEnabled(enabled)
        self.action_btn.setEnabled(enabled and not self.busy and bool(self._changes()))

    def _set_busy(self, busy: bool, text: str = "") -> None:
        self.busy = busy
        self.analyze_btn.setEnabled(not busy or isinstance(self.worker, AnalyzeWorker))
        self.analyze_btn.setText("STOP" if busy and isinstance(self.worker, AnalyzeWorker) else "ANALIZZA")
        self.path_edit.setEnabled(not busy)
        for cb in (self.opt_rename, self.opt_organize):
            cb.setEnabled(not busy)
        self.opt_unmatched.setEnabled(not busy and self.opt_organize.isChecked())
        self.opt_sagas.setEnabled(not busy and self.opt_organize.isChecked())
        self.progress.setVisible(busy)
        self.progress_label.setText(text)
        if busy:
            self.progress.setRange(0, 0)
            self.action_btn.setEnabled(False)
            self.undo_btn.setEnabled(False)
        else:
            self._update_undo_button()
            self._set_collection_enabled(bool(self.model.movies))

    def _on_progress(self, done: int, total: int, text: str) -> None:
        if total:
            self.progress.setRange(0, total)
            self.progress.setValue(done)
        self.progress_label.setText(text)

    def _changes(self) -> list[MovieFile]:
        return organizer.pending_changes(self.model.movies) if self.model.movies else []

    def _update_undo_button(self) -> None:
        last = organizer.latest_undo()
        self.undo_btn.setEnabled(last is not None and not self.busy)
        self.undo_btn.setToolTip(f"Ripristina i nomi e le posizioni precedenti ({last.stem[5:]})" if last else "Niente da annullare")

    # ============================================================== azioni
    def browse(self) -> None:
        start = self.path_edit.text() or self.settings.last_folder or str(Path.home())
        folder = QFileDialog.getExistingDirectory(self, "Scegli la cartella dei film", start)
        if folder:
            self.path_edit.setText(str(Path(folder)))
            self.analyze()

    def open_settings(self, first_run: bool = False) -> bool:
        dlg = SettingsDialog(self.settings, self, first_run=first_run,
                             on_backups=None if first_run else self.manage_backups)
        if dlg.exec():
            self.client = TMDbClient(self.settings.api_key)
            self.loader.client = self.client
            return True
        return False

    def open_about(self) -> None:
        AboutDialog(self).exec()

    def analyze(self) -> None:
        if isinstance(self.worker, AnalyzeWorker) and self.worker.isRunning():
            self.worker.stop()
            self.progress_label.setText("Interruzione…")
            return
        if self.busy:
            return
        folder = Path(self.path_edit.text().strip().strip('"'))
        if not self.path_edit.text().strip() or not folder.is_dir():
            QMessageBox.warning(self, APP_NAME, "La cartella indicata non esiste. Controlla il percorso.")
            return
        if not self.client and not self.open_settings(first_run=True):
            return
        folder = self._collection_root(folder)
        if folder is None:
            return
        self.root = folder
        self._episodes = 0
        self.settings.last_folder = str(folder)
        self.settings.save()
        self.model.set_movies([], folder)
        self.empty.set_text("Si va in scena…", "Sto cercando i film nella cartella")
        self.stack.setCurrentWidget(self.empty)
        self._show_detail(None)
        if self.library is None or self.library.root != folder:
            if self.library is not None:
                self.library.close()
            self.library = Library(folder)
        self._start_analysis(AnalyzeWorker(self.client, folder, self.settings.include_subfolders,
                                           library=self.library))

    def _start_analysis(self, worker: AnalyzeWorker) -> None:
        self.worker = worker
        worker.scanned.connect(self._on_scanned)
        worker.movie_updated.connect(self.model.movie_changed)
        worker.progress.connect(self._on_progress)
        worker.failed.connect(self._on_analysis_failed)
        worker.offline.connect(self._on_offline)
        worker.write_blocked.connect(self._on_write_blocked)
        worker.backup_available.connect(self._on_backup_available)
        worker.episodes_found.connect(self._on_episodes_found)
        worker.done.connect(self._on_analysis_done)
        self._set_busy(True, "Scansione della cartella…")
        self._stats_timer.start()
        start_thread(worker)

    def _on_scanned(self, movies: list[MovieFile]) -> None:
        self.model.set_movies(movies, self.root)
        if movies:
            self._set_view(self._view_mode(), save=False)
        else:
            if getattr(self, "_episodes", 0):
                self.empty.set_text("Solo serie TV", f"Ho trovato {self._episodes} episodi di serie TV e nessun film: "
                                    "per ora le serie vengono lasciate intatte")
            else:
                self.empty.set_text("Sala vuota", "Non ho trovato file video in questa cartella")
        self._update_stats()

    def _on_analysis_failed(self, message: str) -> None:
        QMessageBox.critical(self, APP_NAME, f"Problema con TMDb:\n\n{message}")
        if "chiave" in message.lower():
            self.open_settings()

    def _on_episodes_found(self, count: int) -> None:
        self._episodes = count

    def _on_backup_available(self, info) -> None:
        self._pending_backup = info  # si chiede alla fine dell'analisi

    def _offer_backup(self) -> None:
        info = getattr(self, "_pending_backup", None)
        self._pending_backup = None
        if info is None or self.library is None:
            return
        when = time.strftime("%d/%m/%Y alle %H:%M", time.localtime(info.created))
        answer = QMessageBox.question(
            self, "Copia di sicurezza trovata",
            f"L'archivio di questa collezione mancava o era rovinato, ma sul PC c'è una copia di sicurezza "
            f"del {when} con {info.films} film (comprese le scelte fatte a mano).\n\n"
            "Vuoi ripristinarla? Trame e locandine verranno riscaricate da TMDb.",
        )
        if answer == QMessageBox.StandardButton.Yes:
            self._restore_backup(info)

    def _restore_backup(self, info) -> None:
        n = self.library.restore(info)
        self.progress_label.setText(f"Copia di sicurezza ripristinata: {n} film.")
        QTimer.singleShot(0, self.analyze)

    def manage_backups(self) -> None:
        """Elenco delle copie di sicurezza della collezione aperta, per ripristinarne una."""
        if self.busy:
            return
        if self.library is None or not self.library.available:
            QMessageBox.information(self, APP_NAME, "Apri prima una collezione con «Analizza».")
            return
        backups = self.library.backups()
        if not backups:
            QMessageBox.information(self, APP_NAME, "Per questa collezione non ci sono ancora copie di sicurezza.\n"
                                    "Ne viene salvata una a ogni analisi.")
            return
        labels = [f"{time.strftime('%d/%m/%Y  %H:%M', time.localtime(b.created))}   ·   {b.films} film" for b in backups]
        choice, ok = QInputDialog.getItem(
            self, "Copie di sicurezza",
            "Scegli la copia da ripristinare (le scelte attuali vengono salvate prima, quindi si può tornare indietro):",
            labels, 0, False)
        if ok and choice:
            self._restore_backup(backups[labels.index(choice)])

    def _on_write_blocked(self, reason: str) -> None:
        """La cartella dei film non è modificabile: lo si dice subito, non dopo gli errori."""
        key = str(self.root).lower()
        if key in self._warned_blocked:
            return
        self._warned_blocked.add(key)
        if reason == "readonly":
            QMessageBox.warning(
                self, APP_NAME,
                "Questo disco è in sola lettura: potrai sfogliare la collezione, ma i film non si potranno "
                "rinominare né spostare.\n\nSe è una scheda SD o una chiavetta, controlla l'interruttore di "
                "protezione; se è un disco formattato per Mac (HFS+/APFS), Windows può solo leggerlo.",
            )
            return
        exe_dir = Path(sys.executable).parent if getattr(sys, "frozen", False) else Path(sys.argv[0]).resolve().parent
        av = _antivirus_name()
        if av:
            how = (f"Sembra che sia {av} a bloccarla. In {av}: Menu → Impostazioni → Generali → Eccezioni → "
                   f"Aggiungi eccezione, e aggiungi la cartella:\n\n{exe_dir}\n\n"
                   f"Se è attiva la «Protezione ransomware», consenti anche ReorderFilm.exe fra le app consentite.")
        else:
            how = ("Di solito è la protezione anti-ransomware dell'antivirus o l'«Accesso alle cartelle controllato» "
                   "di Windows (Sicurezza di Windows → Protezione da virus e minacce → Gestisci protezione "
                   f"ransomware), che protegge Desktop, Documenti, Video…\n\nConsenti ReorderFilm.exe "
                   f"(cartella: {exe_dir}) oppure tieni i film su un disco esterno.")
        QMessageBox.warning(
            self, "L'app non può modificare questa cartella",
            f"Windows o l'antivirus impediscono a Reorder Film di modificare i file in:\n{self.root}\n\n"
            f"Puoi sfogliare la collezione, ma «Ciak, si gira!» non riuscirà a spostare i film.\n\n{how}",
        )

    def _on_offline(self, missing: int) -> None:
        self._offline_missing = missing

    def _on_analysis_done(self) -> None:
        self._stats_timer.stop()
        for m in self.model.movies:
            if m.status == "Ricerca…":
                m.status = "In attesa"
        self.worker = None
        self._set_busy(False)
        self._apply_series_prefs()
        self._update_stats()
        self._refresh_genres()
        self._replan()
        films = [m for m in self.model.movies if m.kind == "film"]
        n = len(films)
        ok = sum(1 for m in films if m.match)
        missing = getattr(self, "_offline_missing", None)
        self._offline_missing = None
        if missing is not None:
            self.progress_label.setText(
                f"Offline: {ok} film dai dati salvati"
                + (f", {missing} da riconoscere quando torni online (non verranno spostati)." if missing else ".")
            )
        else:
            self.progress_label.setText(f"Analisi completata: {ok} film riconosciuti su {n}." if n
                                        else "Analisi completata.")
        episodes = getattr(self, "_episodes", 0)
        if episodes:
            eps = [m for m in self.model.movies if m.kind == "episode"]
            series = len({organizer.series_key(m) for m in eps if m.match})
            unknown = len({organizer.series_key(m) for m in eps if not m.match})
            text = f" · {series} serie TV riconosciute ({episodes} episodi)"
            if unknown:
                text += f", {unknown} da verificare"
            self.progress_label.setText(self.progress_label.text().rstrip(".") + text + ".")
        self._show_detail(self._current_movie())
        QTimer.singleShot(0, self._offer_backup)

    def apply(self) -> None:
        self._replan()
        changes = self._changes()
        if not changes:
            QMessageBox.information(self, APP_NAME, "Niente da fare: i film selezionati sono già in ordine.")
            return
        renames = sum(1 for m in changes if m.target.name != m.path.name)
        moves = sum(1 for m in changes if m.target.parent != m.path.parent)
        folders = len({m.target.parent for m in changes if m.target.parent != m.path.parent})
        text = (
            f"Stai per sistemare <b>{len(changes)}</b> film:<br><br>"
            f"• {renames} file verranno rinominati<br>"
            f"• {moves} file verranno spostati in {folders} cartelle<br><br>"
            "I sottotitoli con lo stesso nome seguiranno il loro film.<br>"
            "Potrai sempre annullare con <i>Annulla ultima operazione</i>."
        )
        box = QMessageBox(self)
        box.setWindowTitle("Ciak, si gira!")
        box.setTextFormat(Qt.TextFormat.RichText)
        box.setText(text)
        go = box.addButton("Procedi", QMessageBox.ButtonRole.AcceptRole)
        box.addButton("Annulla", QMessageBox.ButtonRole.RejectRole)
        box.exec()
        if box.clickedButton() is not go:
            return
        self.worker = ApplyWorker(self.model.movies, self.root)
        self.worker.progress.connect(self._on_progress)
        self.worker.finished_with.connect(self._on_applied)
        self._set_busy(True, "Si gira…")
        start_thread(self.worker)

    def _on_applied(self, log_path, errors: int) -> None:
        self.worker = None
        self._set_busy(False)
        done = sum(1 for m in self.model.movies if m.status == "Fatto")
        if self.client:
            for m in self.model.movies:
                if m.status == "Fatto" and m.match and m.kind == "film":
                    new = parse_filename(m.path.stem)
                    for old in (m.parsed.title_with_part, m.parsed.title):
                        if old:
                            self.client.remember_alias((old, m.parsed.year), (new.title, new.year))
                            if new.title_with_part:
                                self.client.remember_alias((old, m.parsed.year), (new.title_with_part, new.year))
            self.client.save_cache()
        if self.library is not None:
            self.library.save(self.model.movies)
            self.library.backup()
        self._replan()
        self._refresh_genres()
        if errors:
            failed = [m.error or "" for m in self.model.movies if m.status == "Errore"]
            denied = sum(1 for e in failed if organizer.DENIED_TEXT in e)
            busy = sum(1 for e in failed if organizer.IN_USE_TEXT in e)
            hint = ""
            if denied:
                hint += (
                    f"\n\n{denied} file sono rimasti intatti perché Windows o l'antivirus hanno negato la modifica.\n"
                    "Di solito è la protezione anti-ransomware (Avast: «Protezione ransomware»; Windows: "
                    "«Accesso alle cartelle controllato»), che protegge Desktop, Documenti, Video… "
                    "Aggiungi ReorderFilm.exe alle app consentite, oppure tieni i film in una cartella "
                    "non protetta (per esempio sull'hard disk esterno), poi premi di nuovo «Ciak, si gira!»."
                )
            if busy:
                hint += (
                    f"\n\n{busy} file erano aperti da un altro programma e sono rimasti intatti al loro posto.\n"
                    "Chiudi le finestre di Esplora file aperte sulla cartella dei film (e l'eventuale lettore video), "
                    "poi premi di nuovo «Ciak, si gira!»: verranno sistemati solo quelli rimasti."
                )
            if not hint:
                hint = "\n\nNella vista Elenco la colonna Stato mostra il motivo di ogni errore."
            QMessageBox.warning(
                self, APP_NAME, f"{done} film sistemati, {errors} non spostati.{hint}",
            )
        else:
            QMessageBox.information(self, "Che finale!", f"Fatto! {done} film rinominati e organizzati.")
        self.progress_label.setText(f"{done} film sistemati.")

    def undo(self) -> None:
        last = organizer.latest_undo()
        if not last:
            return
        if QMessageBox.question(
            self, "Riavvolgi il nastro",
            "Vuoi riportare tutti i file ai nomi e alle cartelle precedenti l'ultima operazione?",
        ) != QMessageBox.StandardButton.Yes:
            return
        self.worker = UndoWorker(last)
        self.worker.progress.connect(self._on_progress)
        self.worker.finished_with.connect(self._on_undone)
        self._set_busy(True, "Riavvolgo il nastro…")
        start_thread(self.worker)

    def _on_undone(self, restored: int, errors: list) -> None:
        self.worker = None
        self._set_busy(False)
        msg = f"Ripristinati {restored} file."
        if errors:
            msg += f"\n\n{len(errors)} problemi:\n" + "\n".join(errors[:8])
        QMessageBox.information(self, APP_NAME, msg)
        if self.root and self.client:
            self.path_edit.setText(str(self.root))
            self.analyze()

    def manual_search(self, movie: MovieFile | None) -> None:
        if movie is None or self.busy or not self.client:
            return
        group = movie.series_group if movie.kind == "episode" and movie.series_group else [movie]
        dlg = ManualSearchDialog(movie, self.client, self.loader, self,
                                 media="tv" if movie.kind == "episode" else "movie")
        if dlg.exec():
            for m in group:  # una serie si corregge tutta insieme
                if dlg.cleared:
                    m.match = None
                    m.status = "Non trovato"
                    m.episode_title = None
                elif dlg.chosen:
                    m.match = dlg.chosen
                    m.status = "Riconosciuto"
                    # TMDb ora sa cos'è: titolo e anno manuali non servono più
                    m.manual_title = m.manual_year = None
            if dlg.chosen and not dlg.cleared:
                organizer.remember_manual(group)
                if movie.kind == "episode":
                    self._load_episode_titles(group)
            self._after_movie_edit(group)

    def _load_episode_titles(self, group: list[MovieFile]) -> None:
        """Dopo aver scelto la serie a mano: saga/ideatori e titoli degli episodi."""
        show = group[0].match
        try:
            self.client.fill_collection(show)
            for season in {m.episode.season for m in group if m.episode and m.episode.season is not None}:
                listing = self.client.season_episodes(show, season) or []
                titles = {num: name for num, name, _ in listing}
                for m in group:
                    if m.episode and m.episode.season == season and m.episode.episodes:
                        m.episode_title = titles.get(m.episode.episodes[0])
        except Exception:  # noqa: BLE001 - offline o TMDb non risponde: restano senza titoli
            pass

    def edit_genre(self, movies: list[MovieFile]) -> None:
        movies = _expand_series([m for m in movies if m is not None])
        if not movies or self.busy:
            return
        dlg = GenreDialog(movies, self._genre_choices(), self)
        if not dlg.exec():
            return
        for m in movies:
            if dlg.reset_genre:
                m.manual_genre = None
                continue
            if dlg.result_genre:
                # se coincide con quello di TMDb non serve ricordarlo come scelta manuale
                m.manual_genre = None if (m.match and m.match.genre == dlg.result_genre) else dlg.result_genre
            if dlg.editable_identity:
                m.manual_title = dlg.result_title
                m.manual_year = dlg.result_year if dlg.result_title else None
        organizer.remember_manual(movies)
        self._after_movie_edit(movies)

    def _after_movie_edit(self, movies: list[MovieFile]) -> None:
        if self.library is not None and self.library.available:
            self.library.save(movies)
            self.library.forget(movies)
        ids = {id(m) for m in movies}
        for row, m in enumerate(self.model.movies):
            if id(m) in ids:
                self.model.movie_changed(row)
        self._refresh_genres()
        self._update_stats()
        self._replan()
        self._show_detail(self._current_movie())

    def _genre_choices(self) -> list[str]:
        names = set(DEFAULT_GENRES)
        if self.client and self.client._genres:
            names |= set(self.client._genres.values())
        names |= {m.genre() for m in self.model.movies if m.genre()}
        return sorted(names, key=str.lower)

    def _selected_movies(self) -> list[MovieFile]:
        if self._in_home():
            return [self.home.current_movie] if self.home.current_movie else []
        view = self._current_view()
        rows = sorted({i.row() for i in view.selectionModel().selectedIndexes()})
        movies = [self._movie_at(self.proxy.index(r, 0)) for r in rows]
        movies = [m for m in movies if m is not None]
        if not movies and self._current_movie():
            movies = [self._current_movie()]
        return movies

    def _toggle_all(self, checked: bool) -> None:
        for r in range(self.proxy.rowCount()):
            src = self.proxy.mapToSource(self.proxy.index(r, 0))
            self.model.movies[src.row()].selected = checked
        self.model.refresh_all([Qt.ItemDataRole.CheckStateRole])

    def _toggle_current(self) -> None:
        view = self._current_view()
        rows = {i.row() for i in view.selectionModel().selectedIndexes()} or {view.currentIndex().row()}
        for r in rows:
            if r < 0:
                continue
            idx = self.proxy.index(r, 0)
            movie = self._movie_at(idx)
            if movie:
                self.proxy.setData(idx, Qt.CheckState.Unchecked if movie.selected else Qt.CheckState.Checked,
                                   Qt.ItemDataRole.CheckStateRole)

    def _apply_search(self) -> None:
        if self.search_edit.text().strip():
            self._leave_home_for_results()
        self.proxy.set_filters(text=self.search_edit.text())

    def _activate(self, movie: MovieFile | None) -> None:
        """Doppio clic, Invio o ▶ su una locandina: un film parte, una serie apre la sua
        scheda con stagioni ed episodi."""
        if movie is not None and movie.series_rep and self.proxy.cards:
            self.open_series(movie)
        else:
            self.play(movie)

    def open_series(self, movie: MovieFile | None) -> None:
        if movie is None:
            return
        rep = next((m for m in movie.series_group if m.series_rep), movie) if movie.series_group else movie
        dialog = SeriesDialog(rep, self.model.poster_pixmap(rep), self.play, self.open_trailer, self,
                              on_order=lambda order: self.set_episode_order(rep, order))

        def poster_arrived(*_args) -> None:
            pm = self.model.poster_pixmap(rep)
            if pm is not None:
                dialog.set_poster(pm)

        self.loader.loaded.connect(poster_arrived)
        try:
            dialog.exec()
        finally:
            self.loader.loaded.disconnect(poster_arrived)

    def _series_prefs(self) -> dict[int, str]:
        prefs = {int(k): v for k, v in self.settings.extra.get("ordine_episodi", {}).items()}
        if self.library is not None and self.library.available:
            prefs.update(self.library.series_prefs())
        return prefs

    def _apply_series_prefs(self) -> None:
        """Numerazione scelta per ogni serie (TMDb o italiana) e titoli degli episodi."""
        prefs = self._series_prefs()
        for group in organizer.mark_series(self.model.movies).values():
            show = group[0].match
            if show is None:
                continue
            show.episode_order = prefs.get(show.tmdb_id, "tmdb")
            if show.episode_order != "tmdb":
                organizer.assign_episode_titles(group)

    def set_episode_order(self, rep: MovieFile, order: str) -> None:
        """Dalla scheda della serie: numerazione TMDb o italiana. Ricorda la scelta (anche
        nell'archivio sull'hard disk) e ricalcola titoli e nomi dei file."""
        show = rep.match
        if show is None:
            return
        show.episode_order = order
        self.settings.extra.setdefault("ordine_episodi", {})[str(show.tmdb_id)] = order
        self.settings.save()
        if self.library is not None and self.library.available:
            self.library.set_series_pref(show.tmdb_id, order)
        organizer.assign_episode_titles(rep.series_group or [rep])
        self._after_movie_edit(rep.series_group or [rep])

    def play(self, movie: MovieFile | None) -> None:
        """Apre il film con il lettore video predefinito di Windows."""
        if movie is None:
            return
        if self.busy and not isinstance(self.worker, AnalyzeWorker):
            # mentre si spostano i file, un film aperto resterebbe bloccato
            QMessageBox.information(self, APP_NAME, "Attendi la fine dell'operazione, poi potrai guardare il film.")
            return
        if not movie.path.exists():
            QMessageBox.warning(
                self, APP_NAME,
                f"Non trovo più il file:\n{movie.path}\n\nForse è stato spostato o rinominato da fuori. "
                "Premi ANALIZZA per aggiornare l'elenco.",
            )
            return
        # doppio clic sul ▶ = due richieste ravvicinate: il film si apre una volta sola
        now = time.monotonic()
        if self._last_play == (str(movie.path), ) and now - self._last_play_at < 1.5:
            return
        self._last_play, self._last_play_at = (str(movie.path), ), now
        try:
            os.startfile(str(movie.path))  # noqa: S606 - lettore predefinito dell'utente
        except OSError as exc:
            QMessageBox.warning(
                self, APP_NAME,
                "Windows non sa con quale programma aprire questo file "
                f"({movie.path.suffix}).\n\nInstalla un lettore come VLC (gratuito) e riprova.\n\n"
                f"Dettagli: {exc}",
            )
            return
        self.progress_label.setText(f"▶  In proiezione: {movie.display_title()}")

    def _reveal(self, movie: MovieFile | None) -> None:
        if movie and movie.path.exists():
            subprocess.Popen(["explorer", "/select,", str(movie.path)])  # noqa: S603,S607

    def _context_menu(self, view: QAbstractItemView, pos) -> None:
        idx = view.indexAt(pos)
        movie = self._movie_at(idx)
        if not movie:
            return
        menu = QMenu(self)
        menu.setStyleSheet(
            f"QMenu {{ background: {theme.SURFACE_2}; border: 1px solid {theme.BORDER}; border-radius: 8px; padding: 6px; }}"
            f"QMenu::item {{ padding: 7px 18px; border-radius: 6px; }}"
            f"QMenu::item:selected {{ background: {theme.SURFACE_3}; color: {theme.GOLD}; }}"
        )
        chosen = self._selected_movies()
        if movie not in chosen:
            chosen = [movie]
        label = "🏷  Cambia genere…" if len(chosen) == 1 else f"🏷  Cambia genere a {len(chosen)} film…"
        if len(chosen) == 1 and not movie.match:
            label = "✍  Lo conosco: titolo e genere a mano…"
        if movie.series_rep and self.proxy.cards:
            menu.addAction("📺  Stagioni ed episodi…", lambda: self.open_series(movie))
        else:
            menu.addAction("▶  Guarda il film" if movie.kind == "film" else "▶  Guarda l'episodio",
                           lambda: self.play(movie))
        if movie.match or movie.manual_title:
            menu.addAction("🎬  Trailer", lambda: self.open_trailer(movie))
        menu.addSeparator()
        menu.addAction(label, lambda: self.edit_genre(chosen))
        menu.addAction("🔎  Cerca la serie giusta…" if movie.kind == "episode" else "🔎  Cerca il film giusto…",
                       lambda: self.manual_search(movie))
        menu.addAction("Escludi dall'operazione" if movie.selected else "Includi nell'operazione",
                       lambda: self.proxy.setData(self.proxy.index(idx.row(), 0),
                                                  Qt.CheckState.Unchecked if movie.selected else Qt.CheckState.Checked,
                                                  Qt.ItemDataRole.CheckStateRole))
        menu.addSeparator()
        menu.addAction("📂  Mostra nella cartella", lambda: self._reveal(movie))
        menu.addAction("🗑  Elimina file…", lambda: self.delete_movie(movie))
        menu.exec(view.viewport().mapToGlobal(pos))

    def open_trailer(self, movie: MovieFile | None) -> None:
        """Apre il trailer su YouTube (quello trovato da TMDb, o una ricerca)."""
        if movie is None:
            return
        url = _trailer_url(movie)
        if url:
            QDesktopServices.openUrl(QUrl(url))

    def delete_movie(self, movie: MovieFile | None) -> None:
        """Sposta nel Cestino il file del film (e i suoi sottotitoli), dopo conferma."""
        if movie is None or self.busy:
            return
        files = [movie.path] + [s for s in movie.sidecars if s.exists()]
        if not movie.path.exists():
            QMessageBox.warning(self, APP_NAME, "Il file non esiste più.")
            return
        size = _human_size(movie.size)
        extra = f"\n…e {len(files) - 1} file collegati (sottotitoli)." if len(files) > 1 else ""
        others = organizer.duplicates_of(movie, self.model.movies)
        keep = ""
        if others:
            keep = "\n\nResteranno:\n" + "\n".join(f"• {o.path.name}  ({_human_size(o.size)})" for o in others[:4])
        recyclable = trash.has_recycle_bin(movie.path)
        where = ("Verrà spostato nel Cestino di Windows: potrai recuperarlo da lì."
                 if recyclable else
                 "⚠ Su questo disco (chiavetta USB o disco di rete) Windows non ha il Cestino:\n"
                 "l'eliminazione sarà DEFINITIVA e non si potrà annullare.")
        box = QMessageBox(QMessageBox.Icon.Warning, "Elimina file",
                          f"Eliminare questo file?\n\n{movie.path.name}  ({size})\n{movie.path.parent}{extra}{keep}\n\n{where}",
                          parent=self)
        go = box.addButton("Sposta nel Cestino" if recyclable else "Elimina definitivamente",
                           QMessageBox.ButtonRole.DestructiveRole)
        box.addButton("Annulla", QMessageBox.ButtonRole.RejectRole)
        box.setDefaultButton(QMessageBox.StandardButton.NoButton)
        box.exec()
        if box.clickedButton() is not go:
            return
        try:
            trash.send_to_trash(files)
        except OSError as exc:
            QMessageBox.critical(self, APP_NAME, f"Non sono riuscito a eliminare il file:\n\n{exc}")
            return
        self.model.remove_movie(movie)
        if self.library is not None:
            self.library.remove([movie.path])
        self._refresh_genres()
        self._update_stats()
        self._replan()
        self._show_detail(self._current_movie())
        self.progress_label.setText(f"Eliminato: {movie.path.name}" + (" (nel Cestino)" if recyclable else ""))

    # ============================================================ aggiornamenti
    def _options_changed(self) -> None:
        self.opt_unmatched.setEnabled(self.opt_organize.isChecked() and not self.busy)
        self.opt_sagas.setEnabled(self.opt_organize.isChecked() and not self.busy)
        self.settings.group_sagas = self.opt_sagas.isChecked()
        self.settings.rename = self.opt_rename.isChecked()
        self.settings.organize = self.opt_organize.isChecked()
        self.settings.unmatched_folder = self.opt_unmatched.isChecked()
        self.settings.save()
        self._plan_timer.start()

    def _on_model_changed(self, top_left: QModelIndex, _br, roles=()) -> None:
        if not self.busy and Qt.ItemDataRole.CheckStateRole in (roles or []):
            self._plan_timer.start()
        cur = self._current_movie()
        if cur is not None and top_left.isValid() and self.model.movies[top_left.row()] is cur:
            self._show_detail(cur)

    def _replan(self) -> None:
        if self.busy or not self.model.movies or not self.root:
            self.summary.setText("")
            return
        organizer.plan(
            self.model.movies, self.root,
            rename=self.opt_rename.isChecked(),
            organize=self.opt_organize.isChecked(),
            unmatched_folder=self.opt_unmatched.isChecked(),
            known_genres=set(self._genre_choices()),
            group_sagas=self.opt_sagas.isChecked(),
        )
        self.model.refresh_all([Qt.ItemDataRole.DisplayRole])
        changes = self._changes()
        renames = sum(1 for m in changes if m.target.name != m.path.name)
        moves = sum(1 for m in changes if m.target.parent != m.path.parent)
        self.summary.setText(
            f"<span style='color:{theme.TEXT}; font-size:15px'><b>{len(changes)}</b></span> film da sistemare<br>"
            f"{renames} rinomine · {moves} spostamenti"
        )
        self.action_btn.setEnabled(bool(changes) and not self.busy)
        self.organize_btn.setText(f"🛠  Riorganizza  ·  {len(changes)}" if changes else "🛠  Riorganizza")
        self._show_detail(self._current_movie())

    def _set_mode(self, mode: str, save: bool = True) -> None:
        """Cineportale: solo la collezione, a tutto schermo. Riorganizza: numeri, opzioni,
        riepilogo e «Ciak, si gira!», con l'Elenco che mostra dove finirà ogni file."""
        organize = mode == "organize"
        (self.organize_btn if organize else self.cinema_btn).setChecked(True)
        self.stats_box.setVisible(organize)
        self.action_bar.setVisible(organize)
        if organize and not self.list_btn.isChecked():
            self._view_before_organize = self._view_mode()
            self._set_view("list", save=False)
        elif not organize and getattr(self, "_view_before_organize", None):
            self._set_view(self._view_before_organize, save=False)
            self._view_before_organize = None
        if save:
            self.settings.extra["modalita"] = mode
            self.settings.save()

    def _update_stats(self) -> None:
        # una scheda per film e una per serie (non per episodio)
        organizer.mark_series(self.model.movies)
        movies = [m for m in self.model.movies if m.kind == "film" or m.series_rep]
        if self.proxy.content == "film":
            movies = [m for m in movies if m.kind == "film"]
        elif self.proxy.content == "tv":
            movies = [m for m in movies if m.kind == "episode"]
        self.stat_total.set_value(len(movies))
        if not movies:
            for card in (self.stat_matched, self.stat_unmatched, self.stat_genres):
                card.set_value("—")
            return
        self.stat_matched.set_value(sum(1 for m in movies if m.identified or m.manual_genre))
        self.stat_unmatched.set_value(sum(1 for m in movies if m.needs_review))
        self.stat_genres.set_value(len({m.genre() for m in movies if m.genre()}))

    def _rel_folder(self, movie: MovieFile) -> str:
        try:
            rel = movie.path.parent.relative_to(self.root) if self.root else movie.path.parent
            return f"📁 {rel}" if str(rel) != "." else "📁 (cartella principale)"
        except ValueError:
            return f"📁 {movie.path.parent}"

    def _show_similar(self, movie: MovieFile | None) -> None:
        while self.d_similar_lay.count():
            item = self.d_similar_lay.takeAt(0)
            if item.widget():
                item.widget().deleteLater()
        similar = movie.match.similar if movie is not None and movie.match and movie.match.similar else []
        owned_by_id: dict[int, MovieFile] = {}
        tv = movie is not None and movie.kind == "episode"
        for m in self.model.movies:
            # i consigliati di un film sono film, quelli di una serie sono serie
            if (m.kind == "episode") != tv or (tv and not m.series_rep):
                continue
            if m.match and m.match.tmdb_id not in owned_by_id and not (split_part(m) or 0) > 1:
                owned_by_id[m.match.tmdb_id] = m
        owned = [owned_by_id[s["id"]] for s in similar if s.get("id") in owned_by_id][:8]
        others = [s for s in similar if s.get("id") not in owned_by_id][:6]
        self.d_similar_title.setVisible(bool(owned or others))
        self.d_similar_box.setVisible(bool(owned or others))
        if owned:
            head = QLabel("Nella tua collezione", objectName="muted")
            self.d_similar_lay.addWidget(head)
            for m in owned:
                year = m.display_year()
                btn = QPushButton(f"▸  {m.display_title()}" + (f"  ({year})" if year else ""))
                btn.setObjectName("ghostButton")
                btn.setStyleSheet("text-align: left; padding: 6px 10px;")
                btn.setCursor(Qt.CursorShape.PointingHandCursor)
                pm = self.model.poster_pixmap(m)
                if pm is not None and not pm.isNull():
                    btn.setIcon(QIcon(pm.scaled(28, 42, Qt.AspectRatioMode.KeepAspectRatio,
                                                Qt.TransformationMode.SmoothTransformation)))
                    btn.setIconSize(QSize(28, 42))
                btn.clicked.connect(lambda _c=False, target=m: self._go_to_movie(target))
                self.d_similar_lay.addWidget(btn)
        if others:
            links = "<br>".join(_similar_link(s, "tv" if tv else "movie") for s in others)
            label = QLabel(f"<span style='color:{theme.MUTED}'>Da scoprire (su TMDb)</span><br>{links}")
            label.setTextFormat(Qt.TextFormat.RichText)
            label.setOpenExternalLinks(True)
            label.setWordWrap(True)
            self.d_similar_lay.addWidget(label)

    def _go_to_movie(self, movie: MovieFile) -> None:
        """Porta un film in primo piano (dalla sezione «Film simili»)."""
        if self._in_home():
            self.home.current_movie = movie
            self._show_detail(movie)
            return
        row = next((i for i, m in enumerate(self.model.movies) if m is movie), None)
        if row is None:
            return
        index = self.proxy.mapFromSource(self.model.index(row, 0))
        if not index.isValid():  # nascosto dai filtri: li si azzera
            self.reset_filters()
            index = self.proxy.mapFromSource(self.model.index(row, 0))
        view = self._current_view()
        view.setCurrentIndex(index)
        view.scrollTo(index)

    def _collection_root(self, folder: Path) -> Path | None:
        """La collezione è la cartella che contiene «Film» e «Serie TV». Se si sceglie
        proprio «Film» (per esempio E:\\Film) si propone il disco (E:\\), altrimenti si
        creerebbe E:\\Film\\Film."""
        name = folder.name.strip().lower()
        parent = folder.parent
        if name not in (organizer.FILM_DIR.lower(), organizer.SERIES_DIR.lower()) or parent == folder:
            return folder
        answer = QMessageBox.question(
            self, "Cartella della collezione",
            f"Reorder Film ora organizza film e serie TV insieme, in due cartelle:\n\n"
            f"   {parent / organizer.FILM_DIR}\n   {parent / organizer.SERIES_DIR}\n\n"
            f"La collezione quindi è «{parent}». Lì l'app guarda solo le cartelle «Film» e «Serie TV» "
            "e i file video sciolti: le altre cartelle non vengono toccate.\n\nUsare «"
            f"{parent}» come collezione?",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.Cancel,
        )
        if answer != QMessageBox.StandardButton.Yes:
            return None
        self.path_edit.setText(str(parent))
        return parent

    def _set_content(self, content: str) -> None:
        """Tutti / solo Film / solo Serie TV: vale per Home, Locandine ed Elenco."""
        self.content_btns[content].setChecked(True)
        self.proxy.set_filters(content=content)
        self._home_dirty = True
        self._refresh_home()
        self._update_stats()

    def _refresh_genres(self) -> None:
        organizer.mark_series(self.model.movies)
        organizer.mark_duplicates(self.model.movies)
        self.model.refresh_all()
        current = self.genre_combo.currentData()
        # si contano i film, non i file: "Avatar - CD1" e "- CD2" valgono uno
        # e ogni film conta in entrambi i suoi generi (principale e secondario)
        counts = Counter(g for g, _ in {(g, _film_key(m)) for m in self.model.movies for g in m.genres()})
        self.genre_combo.blockSignals(True)
        self.genre_combo.clear()
        self.genre_combo.addItem("Tutti i generi", "")
        for genre, n in sorted(counts.items()):
            self.genre_combo.addItem(f"{genre}  ({n})", genre)
        i = self.genre_combo.findData(current)
        self.genre_combo.setCurrentIndex(max(i, 0))
        self.genre_combo.blockSignals(False)
        self.proxy.set_filters(genre=self.genre_combo.currentData() or "")
        self._refresh_directors()
        self._refresh_periods()
        self._refresh_qualities()
        self._refresh_home()

    def _refresh_qualities(self) -> None:
        current = self.quality_combo.currentData()
        films = {(m.video.quality if m.video else None, _film_key(m)) for m in self.model.movies}
        counts = Counter(q for q, _ in films)
        no_ita = len({_film_key(m) for m in self.model.movies if m.video and m.video.italian_audio is False})
        self.quality_combo.blockSignals(True)
        self.quality_combo.clear()
        self.quality_combo.addItem("Tutte le qualità", "")
        for q in QUALITIES:
            if counts.get(q):
                self.quality_combo.addItem(f"{q}  ({counts[q]})", q)
        if no_ita:
            self.quality_combo.addItem(f"⚠ Senza audio italiano  ({no_ita})", "noita")
        if counts.get(None):
            self.quality_combo.addItem(f"Qualità non letta  ({counts[None]})", "unknown")
        i = self.quality_combo.findData(current)
        self.quality_combo.setCurrentIndex(max(i, 0))
        self.quality_combo.blockSignals(False)
        self.proxy.set_filters(quality=self.quality_combo.currentData() or "")

    def _on_header_sort(self, column: int, order) -> None:
        self.proxy.sort_mode = "column"
        self.proxy.sort(column, order)

    def reset_filters(self) -> None:
        self.search_edit.clear()
        for combo in (self.genre_combo, self.director_combo, self.period_combo, self.quality_combo, self.status_combo):
            combo.setCurrentIndex(0)

    def _refresh_periods(self) -> None:
        current = self.period_combo.currentData()
        films = {(m.display_year(), _film_key(m)) for m in self.model.movies}
        years = Counter(y for y, _ in films if y)
        unknown = sum(1 for y, _ in films if not y)
        decades = Counter()
        for y, n in years.items():
            decades[y // 10 * 10] += n
        self.period_combo.blockSignals(True)
        self.period_combo.clear()
        self.period_combo.addItem("Tutti gli anni", "")
        bold = QFont(self.period_combo.font())
        bold.setBold(True)
        for decade in sorted(decades, reverse=True):
            self.period_combo.addItem(f"Anni {decade}  ({decades[decade]})", f"d{decade}")
            self.period_combo.setItemData(self.period_combo.count() - 1, bold, Qt.ItemDataRole.FontRole)
            for y in sorted((y for y in years if y // 10 * 10 == decade), reverse=True):
                self.period_combo.addItem(f"      {y}  ({years[y]})", f"y{y}")
        if unknown:
            self.period_combo.addItem(f"Anno sconosciuto  ({unknown})", "none")
        i = self.period_combo.findData(current)
        self.period_combo.setCurrentIndex(max(i, 0))
        self.period_combo.blockSignals(False)
        self.proxy.set_filters(period=self.period_combo.currentData() or "")

    def _refresh_directors(self) -> None:
        current = self.director_combo.currentData()
        counts = Counter(d for d, _ in {(d, m.match.tmdb_id) for m in self.model.movies if m.match
                                        for d in (m.match.directors or [])})
        self.director_combo.blockSignals(True)
        self.director_combo.clear()
        self.director_combo.addItem("Tutti i registi", "")
        for name, n in sorted(counts.items(), key=lambda kv: (-kv[1], kv[0].lower())):
            self.director_combo.addItem(f"{name}  ({n})", name)
        i = self.director_combo.findData(current)
        self.director_combo.setCurrentIndex(max(i, 0))
        self.director_combo.blockSignals(False)
        self.proxy.set_filters(director=self.director_combo.currentData() or "")

    def _show_detail(self, movie: MovieFile | None) -> None:
        has = movie is not None
        self.d_play.setVisible(has)
        self.d_trailer.setVisible(has and bool(movie.match or movie.manual_title))
        if has:
            self.d_trailer.setText(_trailer_label(movie))
        self.d_search.setVisible(has)
        if has:
            self.d_search.setText("🔎  Non è questa serie? Cerca…" if movie.kind == "episode"
                                  else "🔎  Non è questo film? Cerca…")
        self.d_open.setVisible(has)
        self.d_genre.setVisible(has)
        others = organizer.duplicates_of(movie, self.model.movies) if has else []
        self.d_dup_title.setVisible(bool(others))
        self.d_dup.setVisible(bool(others))
        self.d_delete.setVisible(bool(others))
        if others:
            self.d_dup_title.setText(f"DOPPIONE: PRESENTE {movie.copies} VOLTE")
            rows = [f"<b>Questo:</b> {movie.path.name} · {_human_size(movie.size)}<br>"
                    f"<span style='color:{theme.MUTED}'>{self._rel_folder(movie)}</span>"]
            for o in others[:6]:
                rows.append(f"{o.path.name} · {_human_size(o.size)}<br>"
                            f"<span style='color:{theme.MUTED}'>{self._rel_folder(o)}</span>")
            self.d_dup.setText("<br><br>".join(rows))
        if has:
            n = len(self._selected_movies())
            if n > 1:
                self.d_genre.setText(f"🏷  Cambia genere a {n} film…")
            elif movie.match:
                self.d_genre.setText("🏷  Cambia genere…")
            else:
                self.d_genre.setText("✍  Lo conosco: titolo e genere a mano…")
            self.d_genre.setObjectName("goldButton" if movie.needs_review else "")
            self.d_genre.style().unpolish(self.d_genre)
            self.d_genre.style().polish(self.d_genre)
        if not has:
            self.d_poster.setPixmap(QPixmap())
            self.d_poster.setText("🎞")
            self.d_poster.setStyleSheet(
                f"background: {theme.SURFACE_2}; border-radius: 12px; color: {theme.BORDER}; font-size: 64px;")
            self.d_title.setText("Nessun film selezionato")
            self.d_meta.setText("Seleziona una locandina per vedere i dettagli.")
            for w in (self.d_genres, self.d_video, self.d_series, self.d_overview, self.d_file, self.d_target):
                w.setText("")
            return

        pm = self.model.poster_pixmap(movie)
        if pm is not None and not pm.isNull():
            scaled = pm.scaled(self.d_poster.size(), Qt.AspectRatioMode.KeepAspectRatioByExpanding,
                               Qt.TransformationMode.SmoothTransformation)
            self.d_poster.setPixmap(_rounded(scaled, self.d_poster.width(), self.d_poster.height(), 12))
        else:
            self.d_poster.setPixmap(QPixmap())
            self.d_poster.setText("🎬" if movie.match else "❔")
            self.d_poster.setStyleSheet(
                f"background: {theme.SURFACE_2}; border-radius: 12px; color: {theme.MUTED}; font-size: 64px;")

        self.d_title.setText(movie.display_title())
        meta = []
        if movie.display_year():
            meta.append(str(movie.display_year()))
        if movie.match:
            if movie.match.original_title and movie.match.original_title != movie.match.title:
                meta.append(movie.match.original_title)
            if movie.match.vote:
                meta.append(f"★ {movie.match.vote:.1f}")
            if movie.match.directors:
                who = "Ideata da" if movie.kind == "episode" else "Regia"
                meta.append(f"{who}: " + ", ".join(movie.match.directors))
        elif movie.manual_title:
            meta.append("Inserito a mano")
        else:
            meta.append("Non riconosciuto: cercalo su TMDb o inseriscilo a mano")
        self.d_meta.setText("   ·   ".join(meta))
        if movie.manual_genre:
            tmdb = (f"<br><span style='color:{theme.MUTED}; font-size:11px'>TMDb diceva: {movie.match.genre}</span>"
                    if movie.match and movie.match.genre else "")
            second = movie.genres()[1:]
            second_txt = f"  ·  <span style='color:{theme.TEXT}; font-weight:600'>{second[0]}</span>" if second else ""
            self.d_genres.setText(f"<span style='color:{theme.GOLD}; font-weight:600'>✎ {movie.manual_genre}</span>"
                                  f"<span style='color:{theme.MUTED}'>  ·  scelto a mano</span>{second_txt}{tmdb}")
        elif movie.match and movie.match.genres:
            chips = []
            for i, g in enumerate(movie.genres()):
                color = theme.GOLD if i == 0 else theme.TEXT
                chips.append(f"<span style='color:{color}; font-weight:600'>{g}</span>")
            self.d_genres.setText("  ·  ".join(chips) + f"<br><span style='color:{theme.MUTED}; font-size:11px'>"
                                  "Cartella: il primo genere · filtri: entrambi</span>")
        if movie.match and movie.match.collection:
            self.d_genres.setText(
                self.d_genres.text() + f"<br><span style='color:{theme.TEXT}'>🎞 Saga: "
                f"<b>{organizer.saga_folder_name(movie.match.collection)}</b></span>"
            )
        else:
            self.d_genres.setText("")
        self.d_video.setText(_video_html(movie))
        self.d_series.setText(_series_html(movie, cards=self.proxy.cards))
        self.d_play.setText("▶   GUARDA IL FILM" if movie.kind == "film" else
                            "📺   STAGIONI ED EPISODI" if movie.series_rep and self.proxy.cards else
                            f"▶   GUARDA {movie.episode.code}" if movie.episode and movie.episode.code
                            else "▶   GUARDA L'EPISODIO")
        self._show_similar(movie)
        overview = movie.match.overview if movie.match else ""
        self.d_overview.setText(overview[:600] + ("…" if len(overview) > 600 else ""))
        if movie.series_rep and self.proxy.cards and len(movie.series_group) > 1:
            group = movie.series_group
            todo = sum(1 for m in group if m.selected and m.target and str(m.target) != str(m.path))
            self.d_file.setText(f"{len(group)} episodi · primo: {_breakable(movie.path.name)}")
            target = self.model.target_text(movie) or "—"
            self.d_target.setText(_breakable(target) + (f"<br>{todo} episodi da sistemare" if todo else ""))
        else:
            self.d_file.setText(_breakable(movie.path.name))
            self.d_target.setText(_breakable(self.model.target_text(movie) or "—"))

    def closeEvent(self, event) -> None:  # noqa: N802
        if isinstance(self.worker, (ApplyWorker, UndoWorker)) and self.worker.isRunning():
            QMessageBox.warning(self, APP_NAME, "Attendi la fine dell'operazione in corso prima di chiudere.")
            event.ignore()
            return
        self.hide()
        self.loader.pool.clear()
        wait_all_threads()
        self.loader.pool.waitForDone(20000)
        if self.client:
            self.client.save_cache()
        if self.library is not None:
            self.library.backup()
            self.library.close()
        super().closeEvent(event)


def _trailer_url(movie: MovieFile) -> str | None:
    if movie.match and movie.match.trailer:
        return f"https://www.youtube.com/watch?v={movie.match.trailer}"
    title = movie.display_title()
    if not title:
        return None
    year = movie.display_year()
    query = f"{title} {year} trailer ita" if year else f"{title} trailer ita"
    return "https://www.youtube.com/results?search_query=" + urllib.parse.quote_plus(query)


def _trailer_label(movie: MovieFile) -> str:
    if movie.match and movie.match.trailer:
        lang = {"it": "ITA", "en": "ENG"}.get(movie.match.trailer_lang or "", "")
        return f"🎬  Guarda il trailer{f'  ({lang})' if lang else ''}"
    return "🔎  Cerca il trailer su YouTube"


def _similar_link(item: dict, media: str = "movie") -> str:
    year = f" ({item['year']})" if item.get("year") else ""
    return (f"<a style='color:{theme.TEXT}; text-decoration:none' "
            f"href='https://www.themoviedb.org/{media}/{item['id']}'>{item['title']}{year}</a>")


def _series_html(movie: MovieFile, cards: bool) -> str:
    """Serie: episodio scelto, stagioni presenti ed episodi mancanti (secondo TMDb)."""
    if movie.kind != "episode":
        return ""
    lines = []
    ep = movie.episode
    if not cards or not movie.series_rep:
        title = f" · {movie.episode_title}" if movie.episode_title else ""
        lines.append(f"<b>Episodio {ep.code if ep and ep.code else '?'}</b>{title}")
    group = movie.series_group or [movie]
    summary = organizer.season_summary(group)
    if summary:
        lines.append(f"<span style='color:{theme.MUTED}'>📺 SERIE TV · {len(group)} episodi sul disco</span>")
    for row in summary:
        name = "Speciali" if row["season"] == 0 else f"Stagione {row['season']}"
        have, total, missing = len(row["present"]), row["total"], row["missing"]
        if not have:
            lines.append(f"<span style='color:{theme.MUTED}'>{name}: nessun episodio (ne esistono {total})</span>")
        elif not missing:
            lines.append(f"{name}: {have}/{total} <span style='color:{theme.GREEN}'>✓ completa</span>")
        else:
            shown = ", ".join(str(n) for n in missing[:12]) + ("…" if len(missing) > 12 else "")
            lines.append(f"{name}: {have}/{total} <span style='color:{theme.ORANGE}'>· mancano {shown}</span>")
    return "<br>".join(lines)


def _video_html(movie: MovieFile) -> str:
    v = movie.video
    if v is None:
        return ""
    parts = []
    if v.quality:
        parts.append(f"<b style='color:{theme.GOLD}'>{v.quality}{' HDR' if v.hdr else ''}</b>")
    if v.duration_text:
        parts.append(f"⏱ {v.duration_text}")
    if v.audio:
        parts.append(f"🔊 {v.audio_text()}")
    subs = [s for s in dict.fromkeys(v.subs) if s]
    if subs:
        parts.append(f"💬 {', '.join(subs)}")
    html = "   ·   ".join(parts)
    if v.italian_audio is False:
        html += f"<br><span style='color:{theme.RED}; font-weight:600'>⚠ Nessuna traccia audio in italiano</span>"
    return html


def _antivirus_name() -> str | None:
    """Antivirus noti per bloccare gli exe non firmati (per istruzioni su misura)."""
    roots = [Path(os.environ.get(v, "")) for v in ("ProgramFiles", "ProgramFiles(x86)") if os.environ.get(v)]
    for folder, name in (("Avast Software", "Avast"), ("AVG", "AVG"), ("Avira", "Avira"),
                         ("Bitdefender", "Bitdefender"), ("Norton", "Norton"), ("McAfee", "McAfee"),
                         ("Kaspersky Lab", "Kaspersky"), ("ESET", "ESET")):
        if any((r / folder).exists() for r in roots):
            return name
    return None


def _human_size(size: int) -> str:
    for unit in ("B", "KB", "MB", "GB"):
        if size < 1024 or unit == "GB":
            return f"{size:.1f} {unit}" if unit in ("GB", "MB") else f"{size} {unit}"
        size /= 1024
    return f"{size:.1f} GB"


def _expand_series(movies: list[MovieFile]) -> list[MovieFile]:
    """La scheda di una serie vale per tutti i suoi episodi."""
    result, seen = [], set()
    for m in movies:
        for x in (m.series_group if m.series_rep and m.series_group else [m]):
            if id(x) not in seen:
                seen.add(id(x))
                result.append(x)
    return result


def _film_key(movie: MovieFile):
    if movie.kind == "episode":  # una serie conta una volta sola
        return ("serie", movie.match.tmdb_id) if movie.match else ("serie", movie.display_title().lower())
    return ("tmdb", movie.match.tmdb_id) if movie.match else ("file", str(movie.path).lower())


def _breakable(text: str) -> str:
    """Permette di andare a capo nei nomi di file lunghi senza spazi."""
    for ch in (".", "_", "\\", "-", "]", ")"):
        text = text.replace(ch, ch + "​")
    return text


def _rounded(pm: QPixmap, w: int, h: int, radius: int) -> QPixmap:
    from PySide6.QtGui import QPainter, QPainterPath

    out = QPixmap(w, h)
    out.fill(Qt.GlobalColor.transparent)
    p = QPainter(out)
    p.setRenderHint(QPainter.RenderHint.Antialiasing)
    path = QPainterPath()
    path.addRoundedRect(0, 0, w, h, radius, radius)
    p.setClipPath(path)
    p.drawPixmap((w - pm.width()) // 2, (h - pm.height()) // 2, pm)
    p.end()
    return out
