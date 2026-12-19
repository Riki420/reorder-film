"""Impostazioni → Controlla aggiornamenti: c'è una versione nuova? Novità, download e riavvio."""

from __future__ import annotations

import tempfile
from pathlib import Path
from typing import Callable

from PySide6.QtCore import QThread, QUrl, Signal
from PySide6.QtGui import QDesktopServices
from PySide6.QtWidgets import (QDialog, QHBoxLayout, QLabel, QProgressBar, QPushButton, QTextBrowser, QVBoxLayout,
                               QWidget)

from .. import APP_VERSION, updater
from . import theme
from .icons import set_icon
from .workers import CallWorker, start_thread


class _DownloadWorker(QThread):
    progress = Signal(int, int)
    done = Signal(str)
    error = Signal(str)

    def __init__(self, release: updater.Release, dest: Path):
        super().__init__()
        self.release, self.dest = release, dest

    def run(self) -> None:
        try:
            path = updater.download(self.release, self.dest, lambda d, t: self.progress.emit(d, t))
            self.done.emit(str(path))
        except Exception as exc:  # noqa: BLE001 - lo si mostra all'utente
            self.error.emit(str(exc) or exc.__class__.__name__)


class UpdateDialog(QDialog):
    def __init__(self, repo: str | None, on_restart: Callable[[Path], None] | None = None,
                 parent: QWidget | None = None, check: bool = True):
        super().__init__(parent)
        self.setWindowTitle("Aggiornamenti")
        self.setMinimumWidth(560)
        self.repo = repo
        self.release: updater.Release | None = None
        self.downloaded: Path | None = None
        self._on_restart = on_restart
        self._worker = None
        lay = QVBoxLayout(self)
        lay.setContentsMargins(28, 24, 28, 22)
        lay.setSpacing(12)
        title = QLabel("Aggiornamenti")
        title.setFont(theme.display_font(24))
        lay.addWidget(title)
        self.status = QLabel("")
        self.status.setWordWrap(True)
        lay.addWidget(self.status)
        self.notes = QTextBrowser()
        self.notes.setOpenExternalLinks(True)
        self.notes.setMinimumHeight(220)
        self.notes.hide()
        lay.addWidget(self.notes)
        self.bar = QProgressBar()
        self.bar.setTextVisible(False)
        self.bar.hide()
        lay.addWidget(self.bar)
        buttons = QHBoxLayout()
        self.page_btn = QPushButton("Apri la pagina della versione", objectName="ghostButton")
        set_icon(self.page_btn, "external", theme.TEXT)
        self.page_btn.clicked.connect(lambda: self.release and QDesktopServices.openUrl(QUrl(self.release.page)))
        self.page_btn.hide()
        buttons.addWidget(self.page_btn)
        buttons.addStretch(1)
        self.close_btn = QPushButton("Chiudi", objectName="ghostButton")
        self.close_btn.clicked.connect(self.reject)
        self.action_btn = QPushButton("", objectName="goldButton")
        self.action_btn.clicked.connect(self._action)
        self.action_btn.hide()
        buttons.addWidget(self.close_btn)
        buttons.addWidget(self.action_btn)
        lay.addLayout(buttons)
        if repo is None:
            self._say("Il controllo degli aggiornamenti non è ancora attivo: serve un indirizzo pubblico da cui "
                      "scaricare le nuove versioni. Per ora gli aggiornamenti si passano a mano.", theme.MUTED)
        elif check:
            self.check()

    def _say(self, text: str, color: str = theme.TEXT) -> None:
        self.status.setText(text)
        self.status.setStyleSheet(f"color: {color};")

    # ------------------------------------------------------------- controllo
    def check(self) -> None:
        self._say(f"Hai la versione {APP_VERSION}. Controllo se ce n'è una più nuova…", theme.MUTED)
        self._worker = CallWorker(lambda: updater.fetch_latest(self.repo))
        self._worker.result.connect(self.show_release)
        self._worker.error.connect(lambda msg: self._say(msg, theme.RED))
        start_thread(self._worker)

    def show_release(self, release: updater.Release) -> None:
        self.release = release
        self.page_btn.setVisible(bool(release.page))
        if not updater.is_newer(release.version):
            self._say(f"✓ Hai già la versione più recente ({APP_VERSION}).", theme.GREEN)
            return
        size = f" · {release.size / 1024 / 1024:.0f} MB" if release.size else ""
        self._say(f"È disponibile la versione {release.version} (hai la {APP_VERSION}){size}.", theme.GOLD)
        self.notes.setMarkdown(release.notes or "Nessuna nota per questa versione.")
        self.notes.show()
        self.action_btn.setText("Scarica e installa")
        set_icon(self.action_btn, "down", "#17120a")
        self.action_btn.show()

    # ------------------------------------------------------------- download
    def _action(self) -> None:
        if self.downloaded is not None:
            self._restart()
        elif self.release is not None:
            self._download()

    def _download(self) -> None:
        exe = updater.current_exe()
        folder = exe.parent if exe is not None else Path(tempfile.gettempdir())
        dest = folder / (updater.ASSET_NAME.replace(".exe", ".new.exe"))
        self.action_btn.setEnabled(False)
        self.bar.setRange(0, 0)
        self.bar.show()
        self._say("Download in corso…", theme.MUTED)
        self._worker = _DownloadWorker(self.release, dest)
        self._worker.progress.connect(self._on_progress)
        self._worker.done.connect(self._on_downloaded)
        self._worker.error.connect(self._on_error)
        self._worker.start()

    def _on_progress(self, done: int, total: int) -> None:
        if total:
            self.bar.setRange(0, total)
            self.bar.setValue(done)

    def _on_error(self, message: str) -> None:
        self.bar.hide()
        self.action_btn.setEnabled(True)
        self._say(message, theme.RED)

    def _on_downloaded(self, path: str) -> None:
        self.downloaded = Path(path)
        self.bar.hide()
        self.action_btn.setEnabled(True)
        if updater.current_exe() is None:
            self._say(f"Scaricato in {path}. L'app è avviata dal codice sorgente: sostituisci l'exe a mano.",
                      theme.GOLD)
            self.action_btn.hide()
            return
        self._say(f"✓ Versione {self.release.version} scaricata. Riavvia l'app per usarla: le tue scelte e "
                  "l'archivio restano come sono.", theme.GREEN)
        self.action_btn.setText("Riavvia e aggiorna")
        set_icon(self.action_btn, "undo", "#17120a")

    def _restart(self) -> None:
        self.accept()
        if self._on_restart is not None and self.downloaded is not None:
            self._on_restart(self.downloaded)
