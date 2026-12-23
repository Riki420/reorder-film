"""Finestra principale di Reorder Film."""

from __future__ import annotations

from pathlib import Path

from PySide6.QtCore import QTimer
from PySide6.QtWidgets import QMainWindow, QMessageBox

from .. import APP_NAME, disks, updater
from ..catalog import Catalog
from ..config import Settings
from ..library import DB_NAME, Library, LIBRARY_DIR
from ..tmdb import TMDbClient
from .model import MovieFilter, MovieModel
from .widgets import PosterDelegate, app_icon
from .window_actions import ActionsMixin
from .window_analysis import AnalysisMixin
from .window_detail import DetailMixin
from .window_disks import DisksMixin
from .window_lists import ListsMixin
from .window_player import PlayerMixin
from .window_remote import RemoteMixin
from .window_tv import TvMixin
from .window_ui import UiMixin
from .window_views import ViewsMixin
from .workers import ApplyWorker, PosterLoader, UndoWorker, wait_all_threads


class MainWindow(UiMixin, ViewsMixin, AnalysisMixin, ActionsMixin, ListsMixin, TvMixin, PlayerMixin,
                 RemoteMixin, DetailMixin, DisksMixin, QMainWindow):
    """La finestra è divisa in parti (mixin), ognuna nel suo file:
    window_ui (costruzione), window_views (viste e filtri), window_analysis
    (analisi e riorganizzazione), window_actions (azioni sui titoli),
    window_disks (più dischi insieme), window_lists (preferiti e liste), window_tv (modalità TV), window_detail
    (scheda laterale).
    Qui restano lo stato e la chiusura."""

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
        self.catalog = Catalog(Path(self.settings.extra["catalogo_dir"]) if self.settings.extra.get("catalogo_dir")
                               else None)
        if self.client is not None:
            self.client.catalog_posters = self.catalog.posters
        self.busy = False
        self._init_disks()
        self.lists: dict[str, list[str]] = {}  # liste personali (♥ Preferiti, …)
        self.watch_progress: dict[str, tuple] = {}  # lettore integrato: dove sei arrivato
        PosterDelegate.progress_of = self.progress_fraction  # barretta «visto» sulle locandine
        PosterDelegate.favorite_of = lambda m: self.in_list("Preferiti", m)  # cuore sulla locandina
        self.proxy.watched_of = self.is_watched             # filtro «Già visti» / «Da vedere»

        self._plan_timer = QTimer(self, singleShot=True, interval=120, timeout=self._replan)
        self._stats_timer = QTimer(self, interval=400, timeout=self._update_stats)
        # la ricerca parte quando si smette di scrivere (con 10.000 film ogni filtro costa)
        self._last_play: tuple = ()
        self._last_play_at = 0.0
        self._search_timer = QTimer(self, singleShot=True, interval=220, timeout=self._apply_search)

        # luccichio delle locandine in arrivo: si ridisegna solo finché ce n'è qualcuna
        PosterDelegate.pending = self.loader._pending
        self._shimmer_timer = QTimer(self, interval=60, timeout=self._shimmer_tick)
        self._shimmer_timer.start()

        self.setWindowTitle(APP_NAME)
        self.setWindowIcon(app_icon())
        self.resize(1440, 920)
        self.setMinimumSize(1100, 700)
        self._build_ui()
        self.model.dataChanged.connect(self._on_model_changed)
        self._update_undo_button()

        self._warned_blocked: set[str] = set()
        self.update_available = None
        updater.cleanup_old()  # dopo un aggiornamento: via l'exe vecchio
        QTimer.singleShot(8000, self._auto_check_updates)
        if self.settings.last_folder:
            self.path_edit.setText(self.settings.last_folder)
        self.opening_collection = False  # all'avvio si riapre l'ultima collezione (lo splash la aspetta)
        if not self.settings.api_key:
            QTimer.singleShot(300, self.open_welcome)  # prima volta: la configurazione guidata
        elif self.settings.last_folder:
            # Apertura istantanea: se l'ultima collezione ha l'archivio (e il disco è
            # collegato) la si riapre subito, senza premere Analizza
            last = Path(self.settings.last_folder)
            try:
                has_library = (last / LIBRARY_DIR / DB_NAME).is_file()
            except OSError:
                has_library = False
            # un altro disco può aver preso la lettera dell'ultimo aperto
            wanted = self.settings.extra.get("ultimo_disco")
            if has_library and wanted and disks.read_cid(last) not in (wanted, disks.UNREADABLE):
                has_library = False
            if has_library:
                self.opening_collection = True
                QTimer.singleShot(250, self.analyze)
        if not self.opening_collection and self.settings.api_key:
            # nessun disco da aprire: si mostra il catalogo di tutti i dischi (anche senza internet)
            # (o l'ultimo disco, se è solo cambiata la lettera)
            QTimer.singleShot(400, lambda: self._refresh_disks(then=self._open_last_disk))


    def closeEvent(self, event) -> None:  # noqa: N802
        if isinstance(self.worker, (ApplyWorker, UndoWorker)) and self.worker.isRunning():
            QMessageBox.warning(self, APP_NAME, "Attendi la fine dell'operazione in corso prima di chiudere.")
            event.ignore()
            return
        self._stop_queue()
        self._drive_timer.stop()
        if self._player is not None:
            self._player.close()  # salva il punto raggiunto
        self.stop_remote()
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
        pending = getattr(self, "_pending_update", None)
        if pending is not None:
            # «Riavvia e aggiorna»: tutto è salvato, l'exe nuovo prende il posto del vecchio
            exe = updater.current_exe()
            try:
                if exe is not None:
                    updater.install(pending, exe)
            except OSError as exc:
                QMessageBox.warning(None, APP_NAME, "Non sono riuscito a sostituire l'app con la versione nuova "
                                    f"({exc}).\n\nLa trovi scaricata qui:\n{pending}")
