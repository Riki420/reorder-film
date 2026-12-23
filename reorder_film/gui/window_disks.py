"""Più dischi insieme: l'elenco in Riorganizza, «Analizza tutti» e i dischi ritrovati da soli."""

from __future__ import annotations

import time
from pathlib import Path

from PySide6.QtCore import Qt, QTimer
from PySide6.QtWidgets import QHBoxLayout, QPushButton, QWidget

from .. import disks
from ..catalog import DB_NAME as CATALOG_DB
from . import theme
from .detail_widgets import FlowBox
from .helpers import big_size
from .icons import set_icon
from .workers import CallWorker, start_thread


class DisksMixin:
    def _init_disks(self) -> None:
        self.disk_infos: list[disks.DiskInfo] = []
        self._disks_known = False            # il primo giro non annuncia i dischi già collegati
        self._disk_search = False            # una ricerca alla volta
        self._disk_search_again = False
        self._disk_then: list = []
        self._catalog_thread = None          # l'ultimo aggiornamento del catalogo
        self._disk_queue: list[disks.DiskInfo] = []
        self._queue_running = False
        self._queue_total = 0
        self._queue_done: list[str] = []
        self._queue_problems: list[str] = []
        self._drive_mask = disks.drive_mask()
        self._drive_timer = QTimer(self, interval=2000, timeout=self._check_drives)
        self._drive_timer.start()

    def _build_disks_bar(self) -> QWidget:
        self.disks_box = QWidget()
        row = QHBoxLayout(self.disks_box)
        row.setContentsMargins(0, 0, 0, 0)
        row.setSpacing(10)
        self.disks_flow = FlowBox(spacing=8)
        row.addWidget(self.disks_flow, 1)
        self.analyze_all_btn = QPushButton("Analizza tutti", objectName="ghostButton")
        set_icon(self.analyze_all_btn, "search", theme.TEXT)
        self.analyze_all_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.analyze_all_btn.setToolTip("Aggiorna uno dopo l'altro tutti i dischi collegati, poi torna a quello aperto.\n"
                                        "Nessun file viene spostato.")
        self.analyze_all_btn.clicked.connect(self.analyze_all)
        row.addWidget(self.analyze_all_btn, 0, Qt.AlignmentFlag.AlignTop)
        self.disks_box.setVisible(False)
        return self.disks_box

    # ------------------------------------------------------- dove sono i dischi
    def _check_drives(self) -> None:
        mask = disks.drive_mask()
        if mask != self._drive_mask:
            self._drive_mask = mask
            self._refresh_disks()
            QTimer.singleShot(4000, self._refresh_disks)   # un disco lento può non essere ancora pronto

    def _refresh_disks(self, then=None) -> None:
        """Cerca in sottofondo dove sono i dischi del catalogo; poi chiama `then`."""
        if then is not None:
            self._disk_then.append(then)
        if self._disk_search:
            self._disk_search_again = True
            return
        writing = self._catalog_thread
        if writing is None and not (self.catalog.folder / CATALOG_DB).exists():
            self._on_disks([])
            return
        catalog = self.catalog

        def search():
            if writing is not None:
                writing.join()        # il disco appena analizzato deve già esserci
            return disks.locate(catalog.disks())
        self._disk_search = True
        worker = CallWorker(search)
        worker.result.connect(self._on_disks)
        worker.error.connect(self._on_disks_error)
        start_thread(worker)

    def _on_disks_error(self, _message: str) -> None:
        self._on_disks(self.disk_infos)

    def _on_disks(self, infos: list) -> None:
        self._disk_search = False
        was_online = {d.cid for d in self.disk_infos if d.online}
        self.disk_infos = infos
        for d in infos:
            if d.where is not None and d.where != d.root:
                self.catalog.set_root(d.cid, d.where)
        self._move_other_movies(infos)
        self._fill_disks_bar()
        arrived = [d for d in infos if d.online and d.cid not in was_online] if self._disks_known else []
        self._disks_known = True
        then, self._disk_then = self._disk_then, []
        for fn in then:
            fn()
        current = self._current_disk()
        for d in arrived:
            if d.cid != current:
                self.toast.show_message(f"«{d.label}» è collegato: i suoi film si possono guardare.")
            elif d.where != self.root and not self.busy and self._player is None:
                # il disco aperto è tornato con un'altra lettera: lo si riapre lì
                self.open_disk(d)
        if self._disk_search_again:
            self._disk_search_again = False
            self._refresh_disks()

    def _move_other_movies(self, infos: list) -> None:
        """I film degli altri dischi già in vista: collegati o no, e con la lettera giusta."""
        by_cid = {d.cid: d for d in infos}
        changed = False
        for m in self.model.movies:
            d = by_cid.get(m.disk_cid) if m.elsewhere else None
            if d is None:
                continue
            if m.disk_online != d.online:
                m.disk_online = d.online
                changed = True
            if d.where is not None and d.where != d.root:
                try:
                    m.path = d.where / m.path.relative_to(d.root)
                    changed = True
                except ValueError:
                    pass                    # già al posto nuovo
        if changed:
            self.model.refresh_all()

    def _disk_places(self) -> dict[str, Path | None]:
        return {d.cid: d.where for d in self.disk_infos}

    def _current_disk(self) -> str | None:
        return self.library.collection_id if self.library is not None and self.library.available else None

    # --------------------------------------------------------------- l'elenco
    def _fill_disks_bar(self) -> None:
        current = self._current_disk()
        self.disks_flow.clear()
        for d in self.disk_infos:
            name = d.label if len(d.label) <= 24 else d.label[:23] + "…"
            state = f"{big_size(d.free)} liberi" if d.online and d.total else "collegato" if d.online else "non collegato"
            chip = QPushButton(f"{name}\n{state}  ·  {d.films} file", objectName="diskChip", checkable=True)
            chip.setChecked(d.cid == current)
            chip.setProperty("offline", not d.online)
            set_icon(chip, "disk", theme.GOLD if d.cid == current else theme.TEXT if d.online else theme.MUTED)
            chip.setCursor(Qt.CursorShape.PointingHandCursor)
            when = time.strftime("%d/%m/%Y alle %H:%M", time.localtime(d.updated))
            place = f"{d.where}" if d.online else f"Non collegato (l'ultima volta era in {d.root})"
            action = "È il disco aperto" if d.cid == current else "Un clic lo apre" if d.online else "Collegalo per aprirlo"
            chip.setToolTip(f"{d.label}\n{place}\nUltima analisi: {when}\n{action}")
            chip.clicked.connect(lambda _c=False, d=d: self._disk_clicked(d))
            self.disks_flow.add(chip)
        self._sync_disks_bar()

    def _sync_disks_bar(self) -> None:
        self.disks_box.setVisible(self.organize_btn.isChecked() and len(self.disk_infos) > 1)
        self.disks_flow.setEnabled(not self.busy and not self._queue_running)
        self.analyze_all_btn.setEnabled(not self.busy and not self._queue_running
                                        and any(d.online for d in self.disk_infos))

    def _disk_clicked(self, disk) -> None:
        if disk.cid != self._current_disk():
            self.open_disk(disk)
        self._fill_disks_bar()        # il clic non deve cambiare quale disco risulta aperto

    def open_disk(self, disk) -> None:
        if self.busy:
            return
        if disk.where is None or not disk.where.is_dir():
            self.toast.show_message(f"«{disk.label}» non è collegato: collegalo al PC e riprova.")
            self._refresh_disks()
            return
        self.path_edit.setText(str(disk.where))
        self.analyze()

    # --------------------------------------------------------- «Analizza tutti»
    def analyze_all(self) -> None:
        if self.busy or self._queue_running:
            return
        if not self.client and not self.open_settings(first_run=True):
            return
        current = self._current_disk()
        # il disco aperto per ultimo: alla fine si resta dove si era
        self._disk_queue = sorted((d for d in self.disk_infos if d.online), key=lambda d: d.cid == current)
        if not self._disk_queue:
            return
        self._queue_done, self._queue_problems = [], []
        self._queue_total = len(self._disk_queue)
        self._queue_running = True
        self._next_disk()

    def _next_disk(self) -> None:
        if not self._queue_running or self.busy:
            return
        if self._catalog_thread is not None and self._catalog_thread.is_alive():
            QTimer.singleShot(100, self._next_disk)   # prima si finisce di scrivere il disco di prima
            return
        while self._disk_queue:
            disk = self._disk_queue.pop(0)
            if disk.where.is_dir():
                self._queue_done.append(disk.label)
                self.path_edit.setText(str(disk.where))
                self.analyze()
                return
            self._queue_problems.append(f"«{disk.label}» non è più collegato")
        self._queue_running = False
        n = len(self._queue_done)
        text = f"{n} {'disco aggiornato' if n == 1 else 'dischi aggiornati'}: {', '.join(self._queue_done)}."
        if self._queue_problems:
            text += " Attenzione: " + "; ".join(self._queue_problems) + "."
        self.progress_label.setText(text)
        self._sync_disks_bar()

    def _stop_queue(self) -> None:
        self._disk_queue = []
        self._queue_running = False

    # ------------------------------------------------------------- all'avvio
    def _open_last_disk(self) -> None:
        """L'ultimo disco aperto non è più alla sua lettera: lo si riapre dove è adesso,
        altrimenti si mostra il catalogo."""
        cid = self.settings.extra.get("ultimo_disco")
        disk = next((d for d in self.disk_infos if d.cid == cid), None)
        if self.busy or self.model.movies:
            return
        if disk is not None and disk.online:
            self.open_disk(disk)
        else:
            self.show_catalog_only()
