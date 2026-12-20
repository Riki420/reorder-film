"""La finestra «Copia su…»: dove copiare i titoli scelti, controlli e avanzamento."""

from __future__ import annotations

import copy
import shutil
import time
from pathlib import Path

from PySide6.QtCore import Qt, QThread, Signal
from PySide6.QtWidgets import (QDialog, QFileDialog, QHBoxLayout, QLabel, QListWidget, QListWidgetItem,
                               QProgressBar, QPushButton, QStackedWidget, QVBoxLayout, QWidget)

from .. import transfer
from ..library import Library
from ..organizer import MovieFile
from . import theme
from .helpers import human_size
from .icons import set_icon


def _eta(seconds: float) -> str:
    if seconds < 60:
        return "meno di un minuto"
    minutes = int(seconds // 60)
    return f"{minutes} min" if minutes < 60 else f"{minutes // 60} h {minutes % 60:02d} min"


class _CopyWorker(QThread):
    progress = Signal(object, object, str)   # fatti, totale (byte, possono superare 2 GB), file
    finished_with = Signal(object, int)      # CopyResult, film messi nell'archivio della destinazione

    def __init__(self, plan: transfer.CopyPlan, movies: list[MovieFile], dest: Path, poster_dirs: list[Path]):
        super().__init__()
        self.plan, self.movies, self.dest, self.poster_dirs = plan, movies, dest, poster_dirs
        self._stop = False
        self._last = 0.0

    def stop(self) -> None:
        self._stop = True

    def run(self) -> None:
        def cb(done: int, total: int, item: transfer.CopyItem) -> None:
            now = time.monotonic()
            if now - self._last > 0.15 or done >= total:
                self._last = now
                self.progress.emit(done, total, item.src.name)

        result = transfer.copy_files(self.plan, cb, lambda: self._stop)
        archived = 0 if result.stopped else self._archive(result)
        self.finished_with.emit(result, archived)

    def _archive(self, result: transfer.CopyResult) -> int:
        """Sulla destinazione un piccolo archivio (dati e locandine): collegata a un PC con
        Reorder Film, la collezione compare subito, anche senza internet."""
        placed = {str(i.src).lower(): i.dst for i in self.plan.items
                  if i.skip or i in result.copied}
        copies = []
        for m in self.movies:
            dst = placed.get(str(m.path).lower())
            if dst is None or not (m.match or m.is_manual):
                continue
            c = copy.copy(m)
            c.path = dst
            c.elsewhere = None
            copies.append(c)
        if not copies:
            return 0
        lib = Library(self.dest)
        try:
            lib.open()
            if not lib.available:
                return 0
            lib.save(copies)
            for m in copies:
                path = m.match.poster_path if m.match else None
                if not path:
                    continue
                name = f"w342_{path.strip('/')}"
                if (lib.posters / name).exists():
                    continue
                for folder in self.poster_dirs:
                    if (folder / name).exists():
                        try:
                            shutil.copy2(folder / name, lib.posters / name)
                        except OSError:
                            pass
                        break
            return len(copies)
        finally:
            lib.close()


class TransferDialog(QDialog):
    def __init__(self, movies: list[MovieFile], root: Path | None, poster_dirs: list[Path], parent: QWidget | None = None):
        super().__init__(parent)
        self.movies = movies
        self.root = root
        self.poster_dirs = poster_dirs
        self.dest: Path | None = None
        self.plan: transfer.CopyPlan | None = None
        self.worker: _CopyWorker | None = None
        self.setWindowTitle("Copia su…")
        self.setMinimumSize(620, 520)

        lay = QVBoxLayout(self)
        lay.setContentsMargins(26, 22, 26, 22)
        lay.setSpacing(12)
        title = QLabel("COPIA SU…")
        title.setFont(theme.display_font(28))
        lay.addWidget(title)
        titles = len({id(m.series_group[0]) if m.series_group else id(m) for m in movies})
        total = sum(sum(_size(p) for p in transfer.files_of(m)) for m in movies)
        self.summary = QLabel(f"{titles} titol{'o' if titles == 1 else 'i'} scelt{'o' if titles == 1 else 'i'}  ·  "
                              f"{len(movies)} video  ·  {human_size(total)}.  I tuoi file restano dove sono: "
                              "questa è una copia.", objectName="muted")
        self.summary.setWordWrap(True)
        lay.addWidget(self.summary)

        self.pages = QStackedWidget()
        lay.addWidget(self.pages, 1)
        self.pages.addWidget(self._page_choose())
        self.pages.addWidget(self._page_progress())

        buttons = QHBoxLayout()
        buttons.addStretch(1)
        self.close_btn = QPushButton("Chiudi", objectName="ghostButton")
        self.close_btn.clicked.connect(self.reject)
        self.go_btn = QPushButton("Copia", objectName="goldButton")
        self.go_btn.setEnabled(False)
        self.go_btn.clicked.connect(self._start)
        buttons.addWidget(self.close_btn)
        buttons.addWidget(self.go_btn)
        lay.addLayout(buttons)
        self._fill_drives()

    # ------------------------------------------------------------ scelta
    def _page_choose(self) -> QWidget:
        page = QWidget()
        v = QVBoxLayout(page)
        v.setContentsMargins(0, 0, 0, 0)
        v.setSpacing(8)
        v.addWidget(QLabel("Dove?"))
        self.list = QListWidget()
        self.list.itemSelectionChanged.connect(self._picked)
        v.addWidget(self.list, 1)
        row = QHBoxLayout()
        refresh = QPushButton("Aggiorna l'elenco", objectName="ghostButton")
        refresh.setToolTip("Hai appena collegato una chiavetta? Premi qui")
        refresh.clicked.connect(self._fill_drives)
        folder = QPushButton("Scegli una cartella…", objectName="ghostButton")
        set_icon(folder, "folder", theme.TEXT)
        folder.clicked.connect(self._choose_folder)
        row.addWidget(refresh)
        row.addWidget(folder)
        row.addStretch(1)
        v.addLayout(row)
        self.check = QLabel("")
        self.check.setWordWrap(True)
        self.check.setTextFormat(Qt.TextFormat.RichText)
        v.addWidget(self.check)
        return page

    def _fill_drives(self) -> None:
        sources = {Path(m.path.anchor) for m in self.movies if m.path.anchor}
        self.list.clear()
        for d in transfer.drives(exclude=sources):
            text = f"{d.title}\n      libero {human_size(d.free)} su {human_size(d.total)}  ·  {d.filesystem}"
            item = QListWidgetItem(text)
            item.setData(Qt.ItemDataRole.UserRole, str(d.root))
            self.list.addItem(item)
        if not self.list.count():
            empty = QListWidgetItem("Nessuna chiavetta o altro disco collegato: collegala e premi «Aggiorna "
                                    "l'elenco», oppure scegli una cartella.")
            empty.setFlags(Qt.ItemFlag.NoItemFlags)
            self.list.addItem(empty)

    def _choose_folder(self) -> None:
        folder = QFileDialog.getExistingDirectory(self, "Copia nella cartella…")
        if folder:
            self.list.clearSelection()
            self._set_dest(Path(folder))

    def _picked(self) -> None:
        items = self.list.selectedItems()
        if items and items[0].data(Qt.ItemDataRole.UserRole):
            self._set_dest(Path(items[0].data(Qt.ItemDataRole.UserRole)))

    def _set_dest(self, dest: Path) -> None:
        self.dest = dest
        self.plan = plan = transfer.plan_copy(self.movies, self.root, dest)
        lines = [f"Destinazione: <b>{dest}</b>"]
        need = plan.bytes_needed
        skipped = sum(1 for i in plan.items if i.skip)
        lines.append(f"Da copiare: {len(plan.to_copy)} file, {human_size(need)}"
                     + (f"  ·  già presenti: {skipped}" if skipped else ""))
        ok = bool(plan.to_copy)
        if plan.too_big:
            names = ", ".join(i.src.name for i in plan.too_big[:3]) + ("…" if len(plan.too_big) > 3 else "")
            lines.append(f"<span style='color:{theme.GOLD}'>⚠ Questa chiavetta è in FAT32, che non accetta file oltre "
                         f"4 GB: {len(plan.too_big)} file non ci stanno ({names}). Si copiano gli altri; per "
                         "metterli tutti, formatta la chiavetta in exFAT (cancella quello che c'è sopra).</span>")
        if not plan.fits:
            lines.append(f"<span style='color:{theme.RED}'>✖ Spazio insufficiente: servono {human_size(need)}, "
                         f"liberi {human_size(plan.free or 0)}.</span>")
            ok = False
        elif plan.free is not None:
            lines.append(f"Dopo la copia resteranno liberi {human_size(plan.free - need)}.")
        if not plan.to_copy and skipped:
            lines.append(f"<span style='color:{theme.GREEN}'>✓ È già tutto lì.</span>")
        self.check.setText("<br>".join(lines))
        self.go_btn.setEnabled(ok)

    # --------------------------------------------------------- avanzamento
    def _page_progress(self) -> QWidget:
        page = QWidget()
        v = QVBoxLayout(page)
        v.setContentsMargins(0, 20, 0, 0)
        v.setSpacing(10)
        self.now = QLabel("")
        self.now.setWordWrap(True)
        v.addWidget(self.now)
        self.bar = QProgressBar()
        self.bar.setRange(0, 1000)
        self.bar.setTextVisible(False)
        self.bar.setFixedHeight(10)
        v.addWidget(self.bar)
        self.speed = QLabel("", objectName="muted")
        v.addWidget(self.speed)
        self.done_label = QLabel("")
        self.done_label.setWordWrap(True)
        self.done_label.setTextFormat(Qt.TextFormat.RichText)
        v.addWidget(self.done_label)
        v.addStretch(1)
        return page

    def _start(self) -> None:
        if self.plan is None or self.dest is None:
            return
        self.pages.setCurrentIndex(1)
        self.go_btn.setEnabled(False)
        self.close_btn.setText("Annulla")
        self.close_btn.clicked.disconnect()
        self.close_btn.clicked.connect(self._cancel)
        self._started = time.monotonic()
        self.worker = _CopyWorker(self.plan, self.movies, self.dest, self.poster_dirs)
        self.worker.progress.connect(self._on_progress)
        self.worker.finished_with.connect(self._on_done)
        self.worker.start()

    def _on_progress(self, done, total, name: str) -> None:
        total = max(1, int(total))
        done = int(done)
        self.bar.setValue(int(done / total * 1000))
        self.now.setText(f"Copio  <b>{name}</b>")
        elapsed = max(0.001, time.monotonic() - self._started)
        rate = done / elapsed
        left = (total - done) / rate if rate > 0 else 0
        self.speed.setText(f"{human_size(done)} di {human_size(total)}  ·  {rate / 1024 ** 2:.0f} MB/s  ·  "
                           f"manca {_eta(left)}")

    def _cancel(self) -> None:
        if self.worker is not None and self.worker.isRunning():
            self.close_btn.setEnabled(False)
            self.now.setText("Mi fermo… (il file a metà viene tolto)")
            self.worker.stop()
        else:
            self.reject()

    def _on_done(self, result: transfer.CopyResult, archived: int) -> None:
        self.close_btn.setEnabled(True)
        self.close_btn.setText("Chiudi")
        self.close_btn.clicked.disconnect()
        self.close_btn.clicked.connect(self.accept)
        copied = sum(i.size for i in result.copied)
        if result.stopped:
            self.now.setText("Copia fermata.")
        else:
            self.bar.setValue(1000)
            self.now.setText("Fatto!")
        lines = [f"Copiati <b>{len(result.copied)}</b> file ({human_size(copied)}) in <b>{self.dest}</b>."]
        if archived:
            lines.append("Sulla destinazione c'è anche l'archivio con dati e locandine: collegata a un PC con "
                         "Reorder Film, la collezione compare subito.")
        if result.failed:
            lines.append(f"<span style='color:{theme.RED}'>Non copiati {len(result.failed)}: "
                         + "; ".join(f"{i.src.name} ({err})" for i, err in result.failed[:3]) + "</span>")
        self.done_label.setText("<br>".join(lines))
        self.worker = None

    def reject(self) -> None:  # noqa: D401
        if self.worker is not None and self.worker.isRunning():
            self._cancel()
            return
        super().reject()


def _size(path: Path) -> int:
    try:
        return path.stat().st_size
    except OSError:
        return 0
