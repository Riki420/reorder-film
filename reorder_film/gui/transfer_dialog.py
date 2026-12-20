"""La finestra «Copia su…»: a sinistra i titoli da spuntare (con ricerca), a destra dove
copiarli, con i controlli; poi l'avanzamento."""

from __future__ import annotations

import copy
import shutil
import time
from pathlib import Path
from typing import Callable

from PySide6.QtCore import QSize, Qt, QThread, Signal
from PySide6.QtGui import QIcon, QPixmap
from PySide6.QtWidgets import (QCheckBox, QDialog, QFileDialog, QFrame, QHBoxLayout, QLabel, QLineEdit, QListWidget,
                               QListWidgetItem, QProgressBar, QPushButton, QStackedWidget, QVBoxLayout, QWidget)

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


def _size(path: Path) -> int:
    try:
        return path.stat().st_size
    except OSError:
        return 0


class _CopyWorker(QThread):
    progress = Signal(object, object, str)   # fatti, totale (byte, possono superare 2 GB), file
    finished_with = Signal(object, int)      # CopyResult, film messi nell'archivio della destinazione

    def __init__(self, plan: transfer.CopyPlan, movies: list[MovieFile], dest: Path, poster_dirs: list[Path],
                 archive: bool = False):
        super().__init__()
        self.plan, self.movies, self.dest, self.poster_dirs = plan, movies, dest, poster_dirs
        self.archive = archive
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
        archived = self._archive(result) if self.archive and not result.stopped else 0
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
    """`titles`: i titoli fra cui scegliere (una voce per film o serie); `expand` dà i file
    di un titolo (tutti gli episodi, tutte le parti); `selected` arrivano già spuntati."""

    def __init__(self, titles: list[MovieFile], root: Path | None, poster_dirs: list[Path],
                 parent: QWidget | None = None, selected: list[MovieFile] | None = None,
                 expand: Callable[[MovieFile], list[MovieFile]] | None = None,
                 poster: Callable[[MovieFile], QPixmap | None] | None = None):
        super().__init__(parent)
        self.titles = titles
        self.root = root
        self.poster_dirs = poster_dirs
        self.expand = expand or (lambda m: [m])
        self.poster = poster or (lambda _m: None)
        chosen = {id(m) for m in (selected or [])}
        self.dest: Path | None = None
        self.plan: transfer.CopyPlan | None = None
        self.worker: _CopyWorker | None = None
        self._sizes: dict[int, int] = {}
        self._kind = ""
        self.setWindowTitle("Copia su…")
        self.resize(1060, 680)

        lay = QVBoxLayout(self)
        lay.setContentsMargins(26, 22, 26, 22)
        lay.setSpacing(12)
        head = QHBoxLayout()
        title = QLabel("COPIA SU…")
        title.setFont(theme.display_font(28))
        head.addWidget(title)
        head.addStretch(1)
        note = QLabel("I tuoi file restano dove sono: è una copia.", objectName="muted")
        head.addWidget(note)
        lay.addLayout(head)

        self.pages = QStackedWidget()
        lay.addWidget(self.pages, 1)
        body = QWidget()
        cols = QHBoxLayout(body)
        cols.setContentsMargins(0, 0, 0, 0)
        cols.setSpacing(18)
        cols.addWidget(self._left(chosen), 3)
        cols.addWidget(self._right(), 2)
        self.pages.addWidget(body)
        self.pages.addWidget(self._page_progress())

        buttons = QHBoxLayout()
        self.total = QLabel("")
        buttons.addWidget(self.total)
        buttons.addStretch(1)
        self.close_btn = QPushButton("Chiudi", objectName="ghostButton")
        self.close_btn.clicked.connect(self.reject)
        self.go_btn = QPushButton("Copia", objectName="goldButton")
        set_icon(self.go_btn, "usb", "#17120a")
        self.go_btn.setEnabled(False)
        self.go_btn.clicked.connect(self._start)
        buttons.addWidget(self.close_btn)
        buttons.addWidget(self.go_btn)
        lay.addLayout(buttons)
        self._fill_drives()
        self._refresh()

    # ------------------------------------------------------------ i titoli
    def _left(self, chosen: set[int]) -> QWidget:
        box = QFrame(objectName="copyPanel")
        v = QVBoxLayout(box)
        v.setContentsMargins(14, 14, 14, 14)
        v.setSpacing(8)
        v.addWidget(QLabel("<b>Cosa copiare</b>"))
        row = QHBoxLayout()
        self.search = QLineEdit()
        self.search.setPlaceholderText("Cerca un titolo…")
        self.search.setClearButtonEnabled(True)
        self.search.textChanged.connect(lambda _t: self._apply_filter())
        row.addWidget(self.search, 1)
        self.kind_chips: dict[str, QPushButton] = {}
        for key, label in (("", "Tutti"), ("film", "Film"), ("tv", "Serie TV")):
            chip = QPushButton(label, objectName="orgChip", checkable=True)
            chip.setCursor(Qt.CursorShape.PointingHandCursor)
            chip.clicked.connect(lambda _c=False, k=key: self._set_kind(k))
            self.kind_chips[key] = chip
            row.addWidget(chip)
        v.addLayout(row)
        self.list = QListWidget(objectName="copyList")
        self.list.setIconSize(QSize(30, 45))
        self.list.setUniformItemSizes(True)
        ordered = sorted(self.titles, key=lambda m: (id(m) not in chosen, m.display_title().lower()))
        self.items: list[tuple[QListWidgetItem, MovieFile]] = []
        for m in ordered:
            files = self.expand(m)
            reachable = all(f.path.exists() for f in files[:1])
            size = sum(_size(p) for f in files for p in transfer.files_of(f)) if reachable else 0
            self._sizes[id(m)] = size
            year = m.display_year()
            extra = f"{len(files)} episodi" if m.series_rep and len(files) > 1 else (
                f"{len(files)} parti" if len(files) > 1 else "")
            text = f"{m.display_title()}" + (f"  ({year})" if year else "")
            detail = "  ·  ".join(x for x in (human_size(size) if reachable else "disco non collegato", extra) if x)
            item = QListWidgetItem(f"{text}\n{detail}")
            pm = self.poster(m)
            if pm is not None and not pm.isNull():
                item.setIcon(QIcon(pm))
            # la casella si vede ma non reagisce da sola: un clic su tutta la riga la cambia (una volta)
            item.setFlags((item.flags() | Qt.ItemFlag.ItemIsEnabled) & ~Qt.ItemFlag.ItemIsUserCheckable)
            item.setData(Qt.ItemDataRole.UserRole, reachable)
            if reachable:
                item.setCheckState(Qt.CheckState.Checked if id(m) in chosen else Qt.CheckState.Unchecked)
            else:
                item.setFlags(Qt.ItemFlag.NoItemFlags)
            self.items.append((item, m))
            self.list.addItem(item)
        self.list.itemChanged.connect(lambda _i: self._refresh())
        self.list.itemClicked.connect(self._click_row)
        v.addWidget(self.list, 1)
        row2 = QHBoxLayout()
        every = QPushButton("Tutti i visibili", objectName="ghostButton")
        every.clicked.connect(lambda: self._check_visible(True))
        none = QPushButton("Nessuno", objectName="ghostButton")
        none.clicked.connect(lambda: self._check_visible(False))
        row2.addWidget(every)
        row2.addWidget(none)
        row2.addStretch(1)
        self.picked = QLabel("", objectName="muted")
        row2.addWidget(self.picked)
        v.addLayout(row2)
        self._set_kind("")
        return box

    def _click_row(self, item: QListWidgetItem) -> None:
        """Un clic su tutta la riga (non solo sulla casella) la spunta o la toglie."""
        if item.data(Qt.ItemDataRole.UserRole):
            on = item.checkState() == Qt.CheckState.Checked
            item.setCheckState(Qt.CheckState.Unchecked if on else Qt.CheckState.Checked)

    def _set_kind(self, key: str) -> None:
        self._kind = key
        for k, chip in self.kind_chips.items():
            chip.setChecked(k == key)
        self._apply_filter()

    def _apply_filter(self) -> None:
        text = self.search.text().strip().lower()
        for item, m in self.items:
            ok = (not self._kind or (self._kind == "film") == (m.kind == "film"))
            if ok and text:
                ok = text in m.display_title().lower() or text in m.path.name.lower()
            item.setHidden(not ok)

    def _check_visible(self, on: bool) -> None:
        self.list.blockSignals(True)
        for item, _m in self.items:
            if not item.isHidden() and item.data(Qt.ItemDataRole.UserRole):
                item.setCheckState(Qt.CheckState.Checked if on else Qt.CheckState.Unchecked)
        self.list.blockSignals(False)
        self._refresh()

    def chosen_titles(self) -> list[MovieFile]:
        return [m for item, m in self.items if item.checkState() == Qt.CheckState.Checked]

    def chosen_files(self) -> list[MovieFile]:
        out: list[MovieFile] = []
        for m in self.chosen_titles():
            out.extend(f for f in self.expand(m) if f not in out)
        return out

    # ------------------------------------------------------------- dove
    def _right(self) -> QWidget:
        box = QFrame(objectName="copyPanel")
        v = QVBoxLayout(box)
        v.setContentsMargins(14, 14, 14, 14)
        v.setSpacing(8)
        v.addWidget(QLabel("<b>Dove</b>"))
        self.drives = QListWidget(objectName="copyList")
        self.drives.itemSelectionChanged.connect(self._picked_drive)
        v.addWidget(self.drives, 1)
        row = QHBoxLayout()
        refresh = QPushButton("Aggiorna", objectName="ghostButton")
        refresh.setToolTip("Hai appena collegato una chiavetta? Premi qui")
        refresh.clicked.connect(self._fill_drives)
        folder = QPushButton("Scegli una cartella…", objectName="ghostButton")
        set_icon(folder, "folder", theme.TEXT)
        folder.clicked.connect(self._choose_folder)
        row.addWidget(refresh)
        row.addWidget(folder)
        row.addStretch(1)
        v.addLayout(row)
        self.keep_folders = QCheckBox("Mantieni le cartelle della collezione (Film\\Genere\\…)")
        self.keep_folders.setToolTip("Di solito i film vanno tutti nella cartella principale: chi usa la chiavetta "
                                     "li trova subito")
        self.keep_folders.toggled.connect(lambda _on: self._refresh())
        self.with_archive = QCheckBox("Aggiungi i dati per Reorder Film (locandine e schede)")
        self.with_archive.setToolTip("Crea la cartella .reorderfilm: collegata a un PC con Reorder Film, la "
                                     "collezione compare subito, anche senza internet")
        v.addWidget(self.keep_folders)
        v.addWidget(self.with_archive)
        self.check = QLabel("Scegli dove copiare.")
        self.check.setWordWrap(True)
        self.check.setTextFormat(Qt.TextFormat.RichText)
        v.addWidget(self.check)
        return box

    def _fill_drives(self) -> None:
        sources = {Path(f.path.anchor) for _i, m in self.items for f in [m] if f.path.anchor}
        self.drives.clear()
        for d in transfer.drives(exclude=sources):
            item = QListWidgetItem(f"{d.title}\nlibero {human_size(d.free)} su {human_size(d.total)}  ·  {d.filesystem}")
            item.setData(Qt.ItemDataRole.UserRole, str(d.root))
            self.drives.addItem(item)
        if not self.drives.count():
            empty = QListWidgetItem("Nessuna chiavetta collegata:\ncollegala e premi «Aggiorna»,\n"
                                    "oppure scegli una cartella.")
            empty.setFlags(Qt.ItemFlag.NoItemFlags)
            self.drives.addItem(empty)

    def _choose_folder(self) -> None:
        folder = QFileDialog.getExistingDirectory(self, "Copia nella cartella…")
        if folder:
            self.drives.clearSelection()
            self.dest = Path(folder)
            self._refresh()

    def _picked_drive(self) -> None:
        items = self.drives.selectedItems()
        if items and items[0].data(Qt.ItemDataRole.UserRole):
            self.dest = Path(items[0].data(Qt.ItemDataRole.UserRole))
            self._refresh()

    # --------------------------------------------------------- controlli
    def _refresh(self) -> None:
        titles = self.chosen_titles()
        size = sum(self._sizes.get(id(m), 0) for m in titles)
        self.picked.setText(f"{len(titles)} scelt{'o' if len(titles) == 1 else 'i'}")
        self.total.setText(f"<b>{len(titles)}</b> titol{'o' if len(titles) == 1 else 'i'}  ·  "
                           f"<b>{human_size(size)}</b>" if titles else "Spunta i titoli da copiare")
        if self.dest is None or not titles:
            self.plan = None
            self.check.setText("Scegli dove copiare." if self.dest is None else f"Destinazione: <b>{self.dest}</b>")
            self.go_btn.setEnabled(False)
            return
        self.plan = plan = transfer.plan_copy(self.chosen_files(), self.root, self.dest,
                                              keep_folders=self.keep_folders.isChecked())
        lines = [f"Destinazione: <b>{self.dest}</b>"]
        need = plan.bytes_needed
        skipped = sum(1 for i in plan.items if i.skip)
        lines.append(f"Da copiare: {len(plan.to_copy)} file, {human_size(need)}"
                     + (f"  ·  già presenti: {skipped}" if skipped else ""))
        ok = bool(plan.to_copy)
        if plan.too_big:
            names = ", ".join(i.src.name for i in plan.too_big[:3]) + ("…" if len(plan.too_big) > 3 else "")
            lines.append(f"<span style='color:{theme.GOLD}'>⚠ Chiavetta in FAT32: non accetta file oltre 4 GB, "
                         f"{len(plan.too_big)} non ci stanno ({names}). Si copiano gli altri; per metterli tutti "
                         "va formattata in exFAT (cancella quello che c'è sopra).</span>")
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
        self.worker = _CopyWorker(self.plan, self.chosen_files(), self.dest, self.poster_dirs,
                                  archive=self.with_archive.isChecked())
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
            lines.append("Ci sono anche i dati per Reorder Film: collegata a un PC con l'app, la collezione compare "
                         "subito.")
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
