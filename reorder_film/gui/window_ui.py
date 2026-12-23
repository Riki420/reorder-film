"""Costruzione dell'interfaccia della finestra principale (barre, viste, scheda laterale)."""

from __future__ import annotations

from collections import OrderedDict

from PySide6.QtCore import QSize, Qt
from PySide6.QtGui import QColor, QKeySequence, QPixmap, QShortcut
from PySide6.QtWidgets import (
    QAbstractItemView,
    QApplication,
    QButtonGroup,
    QCheckBox,
    QComboBox,
    QCompleter,
    QFrame,
    QGraphicsDropShadowEffect,
    QGridLayout,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QLineEdit,
    QListView,
    QProgressBar,
    QPushButton,
    QScrollArea,
    QStackedWidget,
    QTableView,
    QVBoxLayout,
    QWidget,
)

from . import theme
from .ambient import Ambient, AmbientBackground
from .attribution import TmdbBadge
from .home import HomeView
from .detail_popup import DetailPopup
from .frost import FrostedFrame
from .icons import icon, set_icon
from .toast import StatusLabel, Toast
from .detail_widgets import PosterStrip
from .episodes import EpisodesPanel
from .widgets import BackdropHeader, EmptyState, FilmStripHeader, PosterDelegate, StatCard

DARK = "#17120a"  # colore delle icone sui pulsanti oro


class UiMixin:
    # ================================================================== UI
    def _build_ui(self) -> None:
        # i colori dal film: fondo e barra in alto si tingono piano dell'immagine in vetrina
        self.ambient = Ambient(self)
        self.ambient.set_enabled(self.settings.extra.get("colori_dal_film", True))
        central = AmbientBackground(self.ambient)
        self.setCentralWidget(central)
        outer = QVBoxLayout(central)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.setSpacing(0)

        # --- intestazione: logo a sinistra, Cineportale / Riorganizza al centro, il resto a destra
        header = FilmStripHeader()
        header.set_ambient(self.ambient)
        hl = QGridLayout(header)
        hl.setContentsMargins(24, 12, 24, 12)
        hl.setHorizontalSpacing(12)
        hl.setColumnStretch(0, 1)
        hl.setColumnStretch(2, 1)
        hl.setColumnMinimumWidth(0, 280)  # lo spazio del logo, disegnato dall'intestazione

        mode_box = QFrame(objectName="segmentBox")
        ml = QHBoxLayout(mode_box)
        ml.setContentsMargins(3, 3, 3, 3)
        ml.setSpacing(2)
        mode_group = QButtonGroup(self)
        mode_group.setExclusive(True)
        self.cinema_btn = QPushButton("Cineportale", objectName="segment", checkable=True)
        set_icon(self.cinema_btn, "film", theme.MUTED, theme.GOLD)
        self.cinema_btn.setToolTip("Sfoglia e guarda la collezione")
        self.organize_btn = QPushButton("Riorganizza", objectName="segment", checkable=True)
        set_icon(self.organize_btn, "sliders", theme.MUTED, theme.GOLD)
        self.organize_btn.setToolTip("Numeri, opzioni e «Ciak, si gira!» per sistemare i file sul disco")
        for b, mode in ((self.cinema_btn, "cinema"), (self.organize_btn, "organize")):
            b.setCursor(Qt.CursorShape.PointingHandCursor)
            b.setMinimumWidth(150)
            b.clicked.connect(lambda _c=False, m=mode: self._set_mode(m))
            mode_group.addButton(b)
            ml.addWidget(b)
        hl.addWidget(mode_box, 0, 1, Qt.AlignmentFlag.AlignCenter)

        right = QHBoxLayout()
        right.setSpacing(8)
        right.addStretch(1)
        self.tv_btn = QPushButton("Modalità TV")
        self.tv_btn.setObjectName("goldButton")
        set_icon(self.tv_btn, "tv", DARK)
        self.tv_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.tv_btn.setToolTip("La collezione a schermo intero, da usare con le frecce e Invio (F11; Esc per uscire)")
        self.tv_btn.clicked.connect(self.enter_tv)
        right.addWidget(self.tv_btn)
        remote_btn = QPushButton("", objectName="headerIcon")
        set_icon(remote_btn, "phone", theme.TEXT, size=18)
        remote_btn.setToolTip("Il telefono come telecomando (codice QR)")
        remote_btn.clicked.connect(self.open_remote)
        remote_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        remote_btn.setFixedSize(38, 38)
        copy_btn = QPushButton("", objectName="headerIcon")
        set_icon(copy_btn, "usb", theme.TEXT, size=18)
        copy_btn.setToolTip("Copia film e serie su una chiavetta, un altro disco o una cartella")
        copy_btn.clicked.connect(lambda: self.copy_to(self._selected_movies() if not self._in_home() else []))
        copy_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        copy_btn.setFixedSize(38, 38)
        right.addWidget(copy_btn)
        right.addWidget(remote_btn)
        settings_btn = QPushButton("", objectName="headerIcon")
        set_icon(settings_btn, "gear", theme.TEXT, size=18)
        settings_btn.setToolTip("Impostazioni e informazioni")
        settings_btn.clicked.connect(lambda: self.open_settings())
        settings_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        settings_btn.setFixedSize(38, 38)
        right.addWidget(settings_btn)
        hl.addLayout(right, 0, 2)
        outer.addWidget(header)

        body = QWidget()
        bl = QVBoxLayout(body)
        bl.setContentsMargins(24, 16, 24, 12)
        bl.setSpacing(12)
        outer.addWidget(body, 1)

        # --- una riga sola: stato a sinistra; spazio sul disco, cartella e Analizza a destra
        # (nel Cineportale la riga si vede solo durante l'analisi: i messaggi arrivano a comparsa)
        self.status_row = QWidget()
        prog_row = QHBoxLayout(self.status_row)
        prog_row.setContentsMargins(0, 0, 0, 0)
        prog_row.setSpacing(10)
        self.progress = QProgressBar()
        self.progress.setTextVisible(False)
        self.progress.setVisible(False)
        self.progress_label = StatusLabel("", objectName="muted")
        prog_row.addWidget(self.progress, 1)
        prog_row.addWidget(self.progress_label, 1)
        # spazio sul disco, cartella e Analizza: in Riorganizza (o finché non c'è una collezione)
        self.source_box = QWidget()
        src = QHBoxLayout(self.source_box)
        src.setContentsMargins(0, 0, 0, 0)
        src.setSpacing(10)
        self.disk_icon = QLabel()
        self.disk_icon.setVisible(False)
        src.addWidget(self.disk_icon)
        self.disk_label = QLabel("", objectName="muted")
        self.disk_label.setVisible(False)
        src.addWidget(self.disk_label)
        # salute del disco (come la vede Windows): un pallino colorato, un clic per i dettagli
        self.health_btn = QPushButton("", objectName="healthButton")
        self.health_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.health_btn.setVisible(False)
        self.health_btn.clicked.connect(self.show_disk_health)
        src.addWidget(self.health_btn)
        src.addSpacing(8)
        self.path_edit = QLineEdit(objectName="pathEdit")
        self.path_edit.setPlaceholderText("Cartella dei film, es. E:\\")
        self.path_edit.setToolTip("La cartella con i tuoi film: scrivila o clicca la cartella per sceglierla")
        self.path_edit.setFixedWidth(300)
        self.path_edit.returnPressed.connect(self.analyze)
        folder = self.path_edit.addAction(icon("folder", theme.TEXT), QLineEdit.ActionPosition.LeadingPosition)
        folder.setToolTip("Scegli la cartella…")
        folder.triggered.connect(self.browse)
        self.analyze_btn = QPushButton("Analizza", objectName="goldButton")
        set_icon(self.analyze_btn, "search", DARK)
        self.analyze_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.analyze_btn.setMinimumWidth(120)
        src.addWidget(self.path_edit)
        src.addWidget(self.analyze_btn)
        prog_row.addWidget(self.source_box)
        bl.addWidget(self.status_row)
        bl.addWidget(self._build_disks_bar())   # i dischi conosciuti, se sono più di uno
        self.toast = Toast(central)
        self.progress_label.changed.connect(self._status_changed)

        # --- statistiche
        # Riorganizza: i gruppi da guardare, con quanti titoli ha ognuno (un clic li filtra)
        stats = QHBoxLayout()
        stats.setSpacing(8)
        self.stats_box = QWidget()
        self.stats_box.setLayout(stats)
        stats.setContentsMargins(0, 0, 0, 0)
        # i numeri di prima restano (servono ai conteggi), ma non si vedono più come riquadri
        self.stat_total = StatCard("Film e serie", theme.TEXT, self.stats_box)
        self.stat_matched = StatCard("Riconosciuti", theme.GREEN, self.stats_box)
        self.stat_unmatched = StatCard("Da verificare", theme.ORANGE, self.stats_box)
        self.stat_genres = StatCard("Generi", theme.GOLD, self.stats_box)
        for card in (self.stat_total, self.stat_matched, self.stat_unmatched, self.stat_genres):
            card.hide()
        self.org_chips: dict[str, QPushButton] = {}
        for key, label in (("all", "Tutti"), ("pending", "Da sistemare"), ("unmatched", "Da verificare"),
                           ("inorder", "Già in ordine"), ("dup", "Doppioni")):
            chip = QPushButton(label, objectName="orgChip", checkable=True)
            chip.setCursor(Qt.CursorShape.PointingHandCursor)
            chip.clicked.connect(lambda _c=False, k=key: self._org_filter(k))
            self.org_chips[key] = chip
            stats.addWidget(chip)
        stats.addStretch(1)
        self.select_all = QCheckBox("Seleziona tutti")
        self.select_all.setChecked(True)
        self.select_all.setToolTip("Includi o escludi dall'operazione tutti i titoli che vedi")
        self.select_all.clicked.connect(self._toggle_all)
        stats.addWidget(self.select_all)
        bl.addWidget(self.stats_box)

        # --- barra strumenti: le schede Home · Film · Serie TV, la ricerca e i comandi
        tools = QHBoxLayout()
        tools.setSpacing(10)
        # vista e contenuto si scelgono dalle schede; questi pulsanti tengono solo lo stato
        self.home_btn = QPushButton("Home", checkable=True)
        self.grid_btn = QPushButton("Locandine", checkable=True)
        self.list_btn = QPushButton("Elenco", checkable=True)
        group = QButtonGroup(self)
        group.setExclusive(True)
        for b in (self.home_btn, self.grid_btn, self.list_btn):
            group.addButton(b)
        seg = QFrame(objectName="segmentBox")
        sl = QHBoxLayout(seg)
        sl.setContentsMargins(3, 3, 3, 3)
        sl.setSpacing(2)
        self.nav_group = QButtonGroup(self)
        self.nav_btns: dict[str, QPushButton] = {}
        for key, label, ic in (("home", "Home", "home"), ("film", "Film", "film"),
                               ("short", "Corti", "clapper"), ("tv", "Serie TV", "tv")):
            b = QPushButton(label, objectName="segment", checkable=True)
            set_icon(b, ic, theme.MUTED, theme.GOLD)
            b.setCursor(Qt.CursorShape.PointingHandCursor)
            b.setMinimumWidth(104)
            b.clicked.connect(lambda _c=False, k=key: self._nav(k))
            self.nav_group.addButton(b)
            sl.addWidget(b)
            self.nav_btns[key] = b
        self.nav_btns["short"].hide()  # compare quando nella collezione c'è almeno un corto
        tools.addWidget(seg)

        self.search_edit = QLineEdit()
        self.search_edit.setPlaceholderText("Cerca nella collezione…")
        self.search_edit.addAction(icon("search", theme.MUTED), QLineEdit.ActionPosition.LeadingPosition)
        self.search_edit.setClearButtonEnabled(True)
        self.search_edit.textChanged.connect(lambda _t: self._search_timer.start())
        tools.addWidget(self.search_edit, 1)
        # i filtri attivi, come etichette con la ✕, e il pulsante che apre il pannello dei filtri
        self.filter_chips = QWidget()
        self.filter_chips_lay = QHBoxLayout(self.filter_chips)
        self.filter_chips_lay.setContentsMargins(0, 0, 0, 0)
        self.filter_chips_lay.setSpacing(6)
        tools.addWidget(self.filter_chips)
        self.filters_btn = QPushButton("Filtri", objectName="ghostButton", checkable=True)
        set_icon(self.filters_btn, "sliders", theme.TEXT)
        self.filters_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.filters_btn.setToolTip("Genere, regista, anni, qualità e stato")
        self.filters_btn.clicked.connect(self._toggle_filters_panel)
        tools.addWidget(self.filters_btn)
        self.tonight_btn = QPushButton("Cosa guardo stasera?", objectName="ghostButton")
        set_icon(self.tonight_btn, "dice", theme.TEXT)
        self.tonight_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.tonight_btn.setToolTip("Tre proposte a caso tra i titoli che vedi (rispetta i filtri scelti)")
        self.tonight_btn.clicked.connect(self.tonight)
        tools.addWidget(self.tonight_btn)
        self.my_lists_btn = QPushButton("Le mie liste", objectName="ghostButton")
        set_icon(self.my_lists_btn, "list", theme.TEXT)
        self.my_lists_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.my_lists_btn.setToolTip("Preferiti e liste personali: apri quella che ti interessa")
        self.my_lists_btn.clicked.connect(self.show_my_lists)
        tools.addWidget(self.my_lists_btn)

        # i filtri: in un pannello che si apre dal pulsante «Filtri» (vedi _build_filters_panel)
        # Film / Serie TV si scelgono dalle schede: questi pulsanti tengono solo lo stato
        kind_group = QButtonGroup(self)
        kind_group.setExclusive(True)
        self.content_btns = {}
        for key, label in (("", "Tutti"), ("film", "Film"), ("short", "Corti"), ("tv", "Serie TV")):
            b = QPushButton(label, checkable=True)
            b.clicked.connect(lambda _c=False, k=key: self._set_content(k))
            kind_group.addButton(b)
            self.content_btns[key] = b
        self.content_btns[""].setChecked(True)
        self.genre_combo = QComboBox()
        self.genre_combo.setMinimumWidth(190)
        self.genre_combo.addItem("Tutti i generi", "")
        self.genre_combo.currentIndexChanged.connect(
            lambda _i: self.proxy.set_filters(genre=self.genre_combo.currentData() or "")
        )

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

        # Anno: i decenni, ognuno con i suoi anni subito sotto
        self.period_combo = QComboBox()
        self.period_combo.setMinimumWidth(160)
        self.period_combo.setMaxVisibleItems(20)
        self.period_combo.addItem("Tutti gli anni", "")
        self.period_combo.currentIndexChanged.connect(
            lambda _i: self.proxy.set_filters(period=self.period_combo.currentData() or "")
        )

        # Qualità letta dal file, più l'avviso sull'audio italiano
        self.quality_combo = QComboBox()
        self.quality_combo.setMinimumWidth(190)
        self.quality_combo.addItem("Tutte le qualità", "")
        self.quality_combo.currentIndexChanged.connect(
            lambda _i: self.proxy.set_filters(quality=self.quality_combo.currentData() or "")
        )

        self.status_combo = QComboBox()
        self.status_combo.setMinimumWidth(170)
        self.status_combo.addItem("Tutti i film", "all")
        self.status_combo.addItem("Riconosciuti", "matched")
        self.status_combo.addItem("Da verificare", "unmatched")
        self.status_combo.addItem("Da sistemare", "pending")
        self.status_combo.addItem("Già in ordine", "inorder")
        self.status_combo.addItem("Scelti a mano", "manual")
        self.status_combo.addItem("Doppioni", "dup")
        self.status_combo.addItem("Saghe", "saga")
        self.status_combo.addItem("Già visti", "watched")
        self.status_combo.addItem("Da vedere", "unwatched")
        self.status_combo.currentIndexChanged.connect(
            lambda _i: (self.proxy.set_filters(status=self.status_combo.currentData()), self._sync_org_chips())
        )
        self.reset_filters_btn = QPushButton("Azzera filtri", objectName="ghostButton")
        set_icon(self.reset_filters_btn, "x", theme.TEXT)
        self.reset_filters_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.reset_filters_btn.clicked.connect(self.reset_filters)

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
        # niente menu «Ordina»: Film e Serie TV in ordine alfabetico, «Vedi tutti» sceglie da sé

        bl.addLayout(tools)
        self._build_filters_panel(central)

        # --- area centrale: le viste (la scheda si apre a pop-up sopra)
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
        delegate.open_requested.connect(self.open_detail)
        delegate.favorite_requested.connect(self.toggle_favorite_from_poster)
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
        # come il testo delle colonne (prima erano centrate e l'occhio saltava)
        hh.setDefaultAlignment(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter)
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

        for view in (self.grid, self.table):
            view.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
            view.customContextMenuRequested.connect(lambda pos, v=view: self._context_menu(v, pos))
            # "activated" = doppio clic oppure Invio: apre la scheda
            view.activated.connect(lambda idx: self.open_detail(self._movie_at(idx)))
            view.selectionModel().currentChanged.connect(lambda cur, _prev: self._show_detail(self._movie_at(cur)))

        # Home: una riga di locandine per categoria
        self.home = HomeView()
        self.home.current_changed.connect(self._show_detail)
        self.home.activated.connect(self.open_detail)
        self.home.open_requested.connect(self.open_detail)
        self.home.favorite_requested.connect(self.toggle_favorite_from_poster)
        self.home.hero.set_source(self._backdrop_pixmap, self._logo_pixmap)
        hero = self.home.hero
        hero.progress = lambda m: self.progress_fraction(m)
        hero.resume = lambda m: self._resume_for(m)
        hero.watched = lambda m: self.is_watched(m)
        hero.tint_changed.connect(self.ambient.set_target)
        hero.play_requested.connect(lambda m: self.open_detail(m) if m.series_rep else self.play(m))
        self.home.see_all.connect(self._see_all)
        self.home.context_menu.connect(self._context_menu)
        self.stack.addWidget(self.home)
        self._home_dirty = True

        bl.addWidget(self.stack, 1)
        self.detail = self._build_detail()

        # --- barra azioni
        bar = self.action_bar = QFrame(objectName="actionBar")
        al = QHBoxLayout(bar)
        al.setContentsMargins(24, 14, 24, 14)
        al.setSpacing(22)
        opts = QHBoxLayout()
        opts.setSpacing(8)
        self.opt_rename = QCheckBox("Rinomina i file con il titolo italiano  —  Titolo (Anno)")
        self.opt_organize = QCheckBox("Organizza in «Film» e «Serie TV», per genere")
        self.opt_unmatched = QCheckBox("Metti i film non riconosciuti in «Da verificare»")
        self.opt_sagas = QCheckBox("Raggruppa le saghe in una cartella")
        self.opt_sagas.setToolTip("Es. Fantasy\\Il Signore degli Anelli\\… — tutta la saga nello stesso genere")
        self.opt_rename.setChecked(self.settings.rename)
        self.opt_organize.setChecked(self.settings.organize)
        self.opt_unmatched.setChecked(self.settings.unmatched_folder)
        self.opt_sagas.setChecked(self.settings.group_sagas)
        # le opzioni come interruttori compatti (la spiegazione intera nel suggerimento)
        self.opt_chips: dict[str, QPushButton] = {}
        opt_label = QLabel("OPZIONI", objectName="sectionTitle")
        opts.addWidget(opt_label)
        for cb, short, tip in (
                (self.opt_rename, "Rinomina", "Rinomina i file con il titolo italiano: «Titolo (Anno)»"),
                (self.opt_organize, "Per genere", "Organizza in «Film» e «Serie TV», una cartella per genere"),
                (self.opt_sagas, "Saghe", "Raggruppa le saghe in una cartella (es. Fantasy\\Il Signore degli Anelli\\…)"),
                (self.opt_unmatched, "«Da verificare»", "Metti i film non riconosciuti nella cartella «Da verificare»")):
            cb.toggled.connect(self._options_changed)
            cb.setParent(bar)
            cb.hide()
            chip = QPushButton(short, objectName="optChip", checkable=True)
            chip.setChecked(cb.isChecked())
            chip.setToolTip(tip)
            chip.setCursor(Qt.CursorShape.PointingHandCursor)
            chip.toggled.connect(cb.setChecked)
            cb.toggled.connect(chip.setChecked)
            self.opt_chips[short] = chip
            opts.addWidget(chip)
        al.addLayout(opts)
        al.addStretch(1)
        badge = TmdbBadge()
        badge.clicked.connect(self.open_about)
        al.addWidget(badge, 0, Qt.AlignmentFlag.AlignBottom)
        self.summary = QLabel("", objectName="muted")
        self.summary.setAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
        al.addWidget(self.summary)
        self.undo_btn = QPushButton("Annulla ultima operazione", objectName="ghostButton")
        set_icon(self.undo_btn, "undo", theme.TEXT)
        self.undo_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.undo_btn.clicked.connect(self.undo)
        self.cleanup_btn = QPushButton("Pulizia…", objectName="ghostButton")
        set_icon(self.cleanup_btn, "trash", theme.TEXT)
        self.cleanup_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.cleanup_btn.setToolTip("Cartelle vuote e file inutili dei download (.txt, .url, sample…), nel Cestino")
        self.cleanup_btn.clicked.connect(self.cleanup)
        al.addWidget(self.cleanup_btn)
        al.addWidget(self.undo_btn)
        self.action_btn = QPushButton("Ciak, si gira!", objectName="actionButton")
        set_icon(self.action_btn, "clapper", "#ffffff", size=18)
        self.action_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.action_btn.setToolTip("Rinomina e organizza tutti i film selezionati")
        self.action_btn.clicked.connect(self.apply)
        al.addWidget(self.action_btn)
        outer.addWidget(bar)

        self.opt_unmatched.setEnabled(self.opt_organize.isChecked())
        self.opt_sagas.setEnabled(self.opt_organize.isChecked())
        self._sync_opt_chips()
        # la Home è la nuova vista iniziale: la si mostra una volta anche a chi usava le locandine
        if not self.settings.extra.get("home_presentata"):
            self.settings.view_mode = "home"
            self.settings.extra["home_presentata"] = True
            self.settings.save()
        self._set_view(self.settings.view_mode, save=False)
        self._set_mode(self.settings.extra.get("modalita", "cinema"), save=False)
        self._set_collection_enabled(False)
        QShortcut(QKeySequence("Ctrl+F"), self, activated=self.search_edit.setFocus)
        QShortcut(QKeySequence(Qt.Key.Key_F11), self,
                  activated=lambda: self.exit_tv() if self.tv_view is not None else self.enter_tv())
        QShortcut(QKeySequence(Qt.Key.Key_Space), self.grid, activated=self._toggle_current,
                  context=Qt.ShortcutContext.WidgetWithChildrenShortcut)
        QShortcut(QKeySequence(Qt.Key.Key_Space), self.table, activated=self._toggle_current,
                  context=Qt.ShortcutContext.WidgetWithChildrenShortcut)

    def _build_filters_panel(self, parent: QWidget) -> None:
        """Il pannello dei filtri, sopra la collezione, sotto il pulsante «Filtri»."""
        panel = self.filters_panel = FrostedFrame(parent, objectName="filtersPanel")
        shadow = QGraphicsDropShadowEffect(panel)
        shadow.setBlurRadius(40)
        shadow.setOffset(0, 10)
        shadow.setColor(QColor(0, 0, 0, 180))
        panel.setGraphicsEffect(shadow)
        grid = QGridLayout(panel)
        grid.setContentsMargins(20, 18, 20, 18)
        grid.setHorizontalSpacing(14)
        grid.setVerticalSpacing(10)
        title = QLabel("FILTRI", objectName="sectionTitle")
        grid.addWidget(title, 0, 0, 1, 2)
        for row, (label, combo) in enumerate((("Genere", self.genre_combo), ("Regista", self.director_combo),
                                              ("Anni", self.period_combo), ("Qualità", self.quality_combo),
                                              ("Stato", self.status_combo)), start=1):
            key = QLabel(label, objectName="factKey")
            grid.addWidget(key, row, 0)
            combo.setMinimumWidth(260)
            grid.addWidget(combo, row, 1)
            combo.currentIndexChanged.connect(lambda _i: self._update_filter_chips())
        buttons = QHBoxLayout()
        buttons.addWidget(self.reset_filters_btn)
        buttons.addStretch(1)
        done = QPushButton("Fatto", objectName="goldButton")
        done.setCursor(Qt.CursorShape.PointingHandCursor)
        done.clicked.connect(self._close_filters_panel)
        buttons.addWidget(done)
        grid.addLayout(buttons, 6, 0, 1, 2)
        panel.adjustSize()
        panel.hide()
        QApplication.instance().installEventFilter(self)

    def _build_detail(self) -> QWidget:
        panel = QFrame(objectName="detailPanelPopup")
        outer = QVBoxLayout(panel)
        outer.setContentsMargins(0, 0, 0, 0)
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        outer.addWidget(scroll)
        self.d_scroll = scroll
        inner = QWidget()
        scroll.setWidget(inner)
        top = QVBoxLayout(inner)
        top.setContentsMargins(0, 0, 0, 0)
        top.setSpacing(0)
        # in alto l'immagine di scena (da TMDb) sfumata; sopra, locandina, titolo, dati e pulsanti
        self.d_header = BackdropHeader(QSize(170, 255), 420)
        top.addWidget(self.d_header)
        self.d_poster = self.d_header.poster
        self.d_poster.setStyleSheet(f"background: {theme.SURFACE_2}; border-radius: 10px; color: {theme.MUTED};")
        self.d_title = self.d_header.title
        self.d_meta = self.d_header.meta
        self.d_kicker = self.d_header.kicker
        self.d_vote = self.d_header.vote
        self._backdrops: OrderedDict[str, QPixmap] = OrderedDict()
        self._backdrop_wanted: str | None = None
        self._backdrops_asked: set[str] = set()
        self._logos: dict[str, QPixmap] = {}
        self._logos_asked: set[str] = set()
        self._thumbs_wanted: set[str] = set()
        self.loader.loaded.connect(self._on_image_loaded)

        # pulsanti principali, nell'intestazione
        self.d_play = QPushButton("Guarda il film", objectName="playButton")
        set_icon(self.d_play, "play", "#ffffff", size=16)
        self.d_play.setToolTip("Apre il film con il tuo lettore video predefinito (Invio)")
        self.d_play.clicked.connect(self._detail_play)
        self.d_trailer = QPushButton("Trailer")
        set_icon(self.d_trailer, "play-circle", theme.TEXT)
        self.d_trailer.clicked.connect(lambda: self.open_trailer(self._detail_movie))
        self.d_fav = QPushButton("", objectName="squareButton")
        self.d_fav.clicked.connect(self._detail_toggle_favorite)
        self.d_seen = QPushButton("", objectName="squareButton")
        self.d_seen.clicked.connect(self._detail_toggle_seen)
        self.d_lists = QPushButton("", objectName="squareButton")
        set_icon(self.d_lists, "list", theme.TEXT)
        self.d_lists.clicked.connect(lambda: self._lists_menu_at(self.d_lists, [self._detail_movie]))
        acts = self.d_header.actions
        for b in (self.d_play, self.d_trailer, self.d_fav, self.d_seen, self.d_lists):
            b.setCursor(Qt.CursorShape.PointingHandCursor)
            b.setMinimumHeight(42)
            acts.addWidget(b)
        acts.addStretch(1)

        body = QWidget()
        top.addWidget(body, 1)
        columns = QHBoxLayout(body)
        columns.setContentsMargins(32, 18, 32, 30)
        columns.setSpacing(32)
        left_box = QWidget()
        lay = QVBoxLayout(left_box)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(10)
        right_box = QFrame(objectName="factsBox")
        right = QVBoxLayout(right_box)
        right.setContentsMargins(18, 16, 18, 16)
        right.setSpacing(8)
        columns.addWidget(left_box, 3)
        columns.addWidget(right_box, 2, Qt.AlignmentFlag.AlignTop)

        def section(text: str, target=None) -> QLabel:
            target = target if target is not None else lay
            label = QLabel(text, objectName="sectionTitle")
            target.addSpacing(6)
            target.addWidget(label)
            return label

        # --- colonna sinistra: trama, stagioni, saga, simili
        self.d_warning = QLabel("")
        self.d_warning.setWordWrap(True)
        self.d_warning.setStyleSheet("color: #ff7586; font-weight: 600;")
        lay.addWidget(self.d_warning)
        self.d_overview_title = section("TRAMA")
        self.d_overview = QLabel("")
        self.d_overview.setWordWrap(True)
        self.d_overview.setStyleSheet("color: #d6d2de; font-size: 14px; line-height: 150%;")
        lay.addWidget(self.d_overview)

        self.d_series_title = section("STAGIONI")
        self.d_series = QLabel("")
        self.d_series.setWordWrap(True)
        self.d_series.setTextFormat(Qt.TextFormat.RichText)
        lay.addWidget(self.d_series)

        # serie: stagioni ed episodi qui dentro (← → stagione, ↑ ↓ episodio, Invio guarda)
        self.d_episodes_title = section("EPISODI")
        self.d_episodes = EpisodesPanel()
        self.d_episodes.play.connect(lambda m: self.play(m))
        self.d_episodes.selection_changed.connect(self._episode_selected)
        self.d_episodes.order_changed.connect(
            lambda order: self._detail_movie is not None and self.set_episode_order(self._detail_movie, order))
        lay.addWidget(self.d_episodes)

        # i film della stessa saga che hai, in ordine di uscita
        self.d_saga_title = section("LA SAGA")
        self.d_saga = PosterStrip()
        lay.addWidget(self.d_saga)
        self.d_saga_open = QPushButton("Tutta la saga  ›", objectName="ghostButton")
        self.d_saga_open.setToolTip("Tutti i film della saga in ordine di uscita: quelli che hai, quelli visti e quelli che mancano")
        self.d_saga_open.setCursor(Qt.CursorShape.PointingHandCursor)
        self.d_saga_open.clicked.connect(lambda: self.open_saga(self._detail_movie))
        saga_row = QHBoxLayout()
        saga_row.addWidget(self.d_saga_open)
        saga_row.addStretch(1)
        lay.addLayout(saga_row)

        # Film simili (consigliati da TMDb): prima quelli che hai, poi gli altri
        self.d_similar_title = section("FILM SIMILI")
        self.d_similar = PosterStrip()
        lay.addWidget(self.d_similar)
        self.d_similar_more = QLabel("")
        self.d_similar_more.setTextFormat(Qt.TextFormat.RichText)
        self.d_similar_more.setOpenExternalLinks(True)
        self.d_similar_more.setWordWrap(True)
        lay.addWidget(self.d_similar_more)
        lay.addStretch(1)

        # --- colonna destra: dettagli, file e strumenti
        right.addWidget(QLabel("DETTAGLI", objectName="sectionTitle"))
        self.d_facts = QWidget()
        self.d_facts_grid = QGridLayout(self.d_facts)
        self.d_facts_grid.setContentsMargins(0, 4, 0, 0)
        self.d_facts_grid.setHorizontalSpacing(14)
        self.d_facts_grid.setVerticalSpacing(9)
        self.d_facts_grid.setColumnStretch(1, 1)
        right.addWidget(self.d_facts)
        self.d_genre_note = QLabel("", objectName="muted")
        self.d_genre_note.setWordWrap(True)
        self.d_genre_note.setStyleSheet("font-size: 11px;")
        right.addWidget(self.d_genre_note)

        self.d_file_title = section("FILE", right)
        self.d_file = QLabel("")
        self.d_file.setWordWrap(True)
        self.d_file.setTextFormat(Qt.TextFormat.RichText)
        self.d_file.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        right.addWidget(self.d_file)
        self.d_target = QLabel("")
        self.d_target.setWordWrap(True)
        self.d_target.setTextFormat(Qt.TextFormat.RichText)
        self.d_target.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        right.addWidget(self.d_target)

        # strumenti per correggere, come voci di menu
        self.d_tools_title = section("SISTEMA", right)
        self.d_genre = QPushButton("Cambia genere…", objectName="toolButton")
        set_icon(self.d_genre, "tag", theme.MUTED)
        self.d_genre.clicked.connect(lambda: self.edit_genre([self._detail_movie]))
        self.d_search = QPushButton("Non è questo film? Cerca…", objectName="toolButton")
        set_icon(self.d_search, "search", theme.MUTED)
        self.d_search.clicked.connect(lambda: self.manual_search(self._detail_movie))
        self.d_external = QPushButton("Apri con il lettore esterno", objectName="toolButton")
        set_icon(self.d_external, "external", theme.MUTED)
        self.d_external.setToolTip("Il lettore di Windows (per esempio VLC), se un file non si vede bene")
        self.d_external.clicked.connect(lambda: self._play_external(self._detail_movie))
        self.d_open = QPushButton("Mostra nella cartella", objectName="toolButton")
        set_icon(self.d_open, "folder", theme.MUTED)
        self.d_open.clicked.connect(lambda: self._reveal(self._detail_movie))
        self.d_copy = QPushButton("Copia su…", objectName="toolButton")
        set_icon(self.d_copy, "external", theme.MUTED)
        self.d_copy.setToolTip("Una copia su una chiavetta, un altro disco o una cartella (l'originale resta qui)")
        self.d_copy.clicked.connect(lambda: self.copy_to([self._detail_movie] if self._detail_movie else []))
        for b in (self.d_genre, self.d_search, self.d_external, self.d_open, self.d_copy):
            b.setCursor(Qt.CursorShape.PointingHandCursor)
            right.addWidget(b)
        # Doppioni: le altre copie dello stesso film e il tasto per eliminarne una
        self.d_dup_title = QLabel("", objectName="sectionTitle")
        self.d_dup_title.setStyleSheet(f"color: {theme.RED};")
        right.addWidget(self.d_dup_title)
        self.d_dup = QLabel("")
        self.d_dup.setWordWrap(True)
        self.d_dup.setTextFormat(Qt.TextFormat.RichText)
        right.addWidget(self.d_dup)
        self.d_delete = QPushButton("Elimina questo file…", objectName="dangerButton")
        set_icon(self.d_delete, "trash", "#e05a6b")
        self.d_delete.setCursor(Qt.CursorShape.PointingHandCursor)
        self.d_delete.clicked.connect(lambda: self.delete_movie(self._detail_movie))
        right.addWidget(self.d_delete)
        self._detail_movie = None
        self._show_detail(None)
        self.detail_popup = DetailPopup(panel, self.centralWidget())
        self.detail_popup.closed.connect(self.close_detail)
        self.detail_popup.step.connect(self._detail_step)
        self.detail_popup.play.connect(self._detail_play)
        self.detail_popup.key_hook = self._detail_key
        return panel
