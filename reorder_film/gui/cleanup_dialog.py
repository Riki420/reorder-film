"""La finestra «Pulizia»: file inutili dei download e cartelle vuote, con le caselle per
scegliere; tutto nel Cestino (le cartelle vuote si tolgono e basta: non contengono niente)."""

from __future__ import annotations

from pathlib import Path

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (QDialog, QHBoxLayout, QHeaderView, QLabel, QMessageBox, QPushButton, QTreeWidget,
                               QTreeWidgetItem, QVBoxLayout, QWidget)

from .. import cleanup, trash
from . import theme
from .helpers import human_size
from .icons import set_icon


class CleanupDialog(QDialog):
    def __init__(self, root: Path, parent: QWidget | None = None, plan: cleanup.CleanupPlan | None = None):
        super().__init__(parent)
        self.root = Path(root)
        self.plan = plan if plan is not None else cleanup.find_junk(self.root)
        self.recyclable = trash.has_recycle_bin(self.root)
        self.result_text = ""
        self.setWindowTitle("Pulizia della collezione")
        self.resize(900, 620)

        lay = QVBoxLayout(self)
        lay.setContentsMargins(26, 22, 26, 22)
        lay.setSpacing(10)
        title = QLabel("PULIZIA")
        title.setFont(theme.display_font(30))
        lay.addWidget(title)
        where = ("Tutto va nel <b>Cestino di Windows</b>: se ti serve, lo recuperi da lì."
                 if self.recyclable else
                 f"<span style='color:{theme.RED}'>⚠ Su questo disco Windows non ha il Cestino: i file scelti "
                 "verrebbero eliminati <b>per sempre</b>. Le cartelle vuote invece si possono togliere senza rischi.</span>")
        note = QLabel("File lasciati dai download e cartelle rimaste vuote, solo dentro «Film», «Serie TV» e nella "
                      f"radice della collezione. I video e i sottotitoli non si toccano mai. {where}")
        note.setWordWrap(True)
        note.setTextFormat(Qt.TextFormat.RichText)
        lay.addWidget(note)

        self.tree = QTreeWidget(objectName="previewTree")
        self.tree.setHeaderLabels(["Cosa", "Quanti", "Spazio"])
        header = self.tree.header()
        header.setSectionResizeMode(0, QHeaderView.ResizeMode.Stretch)
        header.setSectionResizeMode(1, QHeaderView.ResizeMode.ResizeToContents)
        header.setSectionResizeMode(2, QHeaderView.ResizeMode.ResizeToContents)
        self.groups: dict[str, QTreeWidgetItem] = {}
        for key, label, hint, default in cleanup.CATEGORIES:
            files = self.plan.files.get(key, [])
            if not files:
                continue
            group = QTreeWidgetItem([label, str(len(files)), human_size(self.plan.size(key))])
            group.setToolTip(0, hint)
            on = default and self.recyclable
            group.setCheckState(0, Qt.CheckState.Checked if on else Qt.CheckState.Unchecked)
            for path in files:
                child = QTreeWidgetItem([self._rel(path), "", ""])
                child.setToolTip(0, str(path))
                child.setFlags(child.flags() & ~Qt.ItemFlag.ItemIsUserCheckable)
                group.addChild(child)
            self.groups[key] = group
            self.tree.addTopLevelItem(group)
        self.empty_item = None
        if self.plan.empty_dirs:
            self.empty_item = QTreeWidgetItem(["Cartelle vuote",
                                               str(len(self.plan.empty_dirs)), "—"])
            self.empty_item.setCheckState(0, Qt.CheckState.Checked)
            self.empty_item.setToolTip(0, "Anche quelle che restano vuote togliendo i file scelti")
            for d in self.plan.empty_dirs:
                child = QTreeWidgetItem([self._rel(d), "", ""])
                self.empty_item.addChild(child)
            self.tree.addTopLevelItem(self.empty_item)
        self.tree.itemChanged.connect(lambda *_a: self._update())
        lay.addWidget(self.tree, 1)

        row = QHBoxLayout()
        self.counter = QLabel("", objectName="muted")
        row.addWidget(self.counter)
        row.addStretch(1)
        close = QPushButton("Chiudi", objectName="ghostButton")
        close.clicked.connect(self.reject)
        self.go = QPushButton("Sposta nel Cestino", objectName="goldButton")
        set_icon(self.go, "trash", "#17120a")
        self.go.clicked.connect(self._clean)
        row.addWidget(close)
        row.addWidget(self.go)
        lay.addLayout(row)
        if not self.groups and self.empty_item is None:
            self.counter.setText("✓ Niente da pulire: la collezione è in ordine.")
            self.go.setEnabled(False)
        else:
            self._update()

    def _rel(self, path: Path) -> str:
        try:
            return str(path.relative_to(self.root))
        except ValueError:
            return str(path)

    def chosen(self) -> tuple[list[Path], bool]:
        files = [p for key, item in self.groups.items() if item.checkState(0) == Qt.CheckState.Checked
                 for p in self.plan.files[key]]
        dirs = self.empty_item is not None and self.empty_item.checkState(0) == Qt.CheckState.Checked
        return files, dirs

    def _update(self) -> None:
        files, dirs = self.chosen()
        size = 0
        for p in files:
            try:
                size += p.stat().st_size
            except OSError:
                pass
        parts = []
        if files:
            parts.append(f"{len(files)} file ({human_size(size)})")
        if dirs:
            n = len(self.plan.empty_dirs)
            parts.append(f"{n} cartell{'a vuota' if n == 1 else 'e vuote'}")
        self.counter.setText("Scelti: " + ", ".join(parts) if parts else "Niente di scelto")
        self.go.setEnabled(bool(files or dirs))
        self.go.setText("Sposta nel Cestino" if self.recyclable or not files else "Elimina definitivamente")

    def _clean(self) -> None:
        files, dirs = self.chosen()
        if files and not self.recyclable:
            answer = QMessageBox.warning(
                self, "Eliminare per sempre?",
                f"Su questo disco non c'è il Cestino: {len(files)} file verranno eliminati per sempre, senza "
                "possibilità di recuperarli.\n\nVuoi continuare?",
                QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No, QMessageBox.StandardButton.No)
            if answer != QMessageBox.StandardButton.Yes:
                return
        moved = 0
        if files:
            try:
                trash.send_to_trash(files)
                moved = len(files)
            except trash.FileInUseError as exc:
                QMessageBox.warning(self, "Pulizia", f"Uno dei file è in uso.\n\n{exc}")
                return
            except OSError as exc:
                QMessageBox.critical(self, "Pulizia", f"Non sono riuscito a spostare i file nel Cestino:\n\n{exc}")
                return
        removed = 0
        if dirs:
            chosen_keys = {key for key, item in self.groups.items() if item.checkState(0) == Qt.CheckState.Checked}
            removed = cleanup.remove_empty(cleanup.empty_dirs(self.root, self.plan, chosen_keys))
        parts = []
        if moved:
            parts.append(f"{moved} file " + ("nel Cestino" if self.recyclable else "eliminati"))
        if removed:
            parts.append(f"{removed} cartell{'a vuota tolta' if removed == 1 else 'e vuote tolte'}")
        self.result_text = "Pulizia fatta: " + ", ".join(parts) + "." if parts else ""
        self.accept()
