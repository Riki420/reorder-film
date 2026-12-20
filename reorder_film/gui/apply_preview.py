"""Prima del «Ciak, si gira!»: file per file, cosa sta per succedere. Si può togliere
dall'operazione quello che non convince, poi si gira."""

from __future__ import annotations

from pathlib import Path

from PySide6.QtCore import Qt
from PySide6.QtGui import QColor
from PySide6.QtWidgets import (QDialog, QFrame, QHBoxLayout, QHeaderView, QLabel, QLineEdit, QPushButton, QTreeWidget,
                               QTreeWidgetItem, QVBoxLayout, QWidget)

from ..organizer import UNMATCHED_FOLDER, MovieFile
from . import theme
from .icons import set_icon

FILTERS = (("all", "Tutti"), ("rename", "Rinominati"), ("move", "Spostati"), ("review", UNMATCHED_FOLDER),
           ("subs", "Sottotitoli"))


def _rel(path: Path, root: Path | None) -> str:
    try:
        return str(path.relative_to(root)) if root else str(path)
    except ValueError:
        return str(path)


def describe_change(movie: MovieFile) -> set[str]:
    """Che cosa succede al file: «rename», «move», «review» (va in Da verificare)."""
    kinds = set()
    if movie.target is None:
        return kinds
    if movie.target.name != movie.path.name:
        kinds.add("rename")
    if movie.target.parent != movie.path.parent:
        kinds.add("move")
    if UNMATCHED_FOLDER.lower() in (p.lower() for p in movie.target.parts):
        kinds.add("review")
    return kinds


class ApplyPreview(QDialog):
    """Elenco di cosa succede; le spunte tolte escono dall'operazione (`excluded`)."""

    SEARCH_FIRST = 2  # «Cercali prima»: si torna a Riorganizza con i «da verificare»

    def __init__(self, changes: list[MovieFile], subs: list[tuple[MovieFile, Path, Path]], root: Path | None,
                 parent: QWidget | None = None):
        super().__init__(parent)
        self.changes, self.subs, self.root = changes, subs, root
        self.excluded: set[int] = set()     # id dei film tolti
        self.filter = "all"
        self.setWindowTitle("Ciak, si gira!")
        self.resize(1080, 680)

        lay = QVBoxLayout(self)
        lay.setContentsMargins(26, 22, 26, 22)
        lay.setSpacing(12)
        title = QLabel("PRIMA DEL CIAK")
        title.setFont(theme.display_font(30))
        lay.addWidget(title)
        renames = sum(1 for m in changes if "rename" in describe_change(m))
        moves = sum(1 for m in changes if "move" in describe_change(m))
        folders = len({m.target.parent for m in changes if "move" in describe_change(m)})
        new_folders = len({m.target.parent for m in changes if "move" in describe_change(m)
                           and not m.target.parent.exists()})
        review = sum(1 for m in changes if "review" in describe_change(m))
        parts = [f"<b>{len(changes)}</b> file", f"<b>{renames}</b> rinominati",
                 f"<b>{moves}</b> spostati in {folders} cartell{'a' if folders == 1 else 'e'}"
                 + (f" ({new_folders} nuov{'a' if new_folders == 1 else 'e'})" if new_folders else "")]
        if review:
            parts.append(f"<b>{review}</b> in «{UNMATCHED_FOLDER}»")
        if subs:
            parts.append(f"<b>{len(subs)}</b> sottotitoli accanto al loro film")
        summary = QLabel("  ·  ".join(parts))
        summary.setTextFormat(Qt.TextFormat.RichText)
        lay.addWidget(summary)
        note = QLabel("Togli la spunta a quello che non ti convince: resta com'è. Nessun file viene cancellato, "
                      "e con «Riavvolgi il nastro» si torna indietro.", objectName="muted")
        note.setWordWrap(True)
        lay.addWidget(note)
        if review:
            # meglio cercarli prima che riempire «Da verificare»
            warn = QFrame(objectName="reviewBanner")
            wl = QHBoxLayout(warn)
            wl.setContentsMargins(14, 10, 14, 10)
            text = QLabel(f"⚠  {review} file non {'è riconosciuto' if review == 1 else 'sono riconosciuti'}: "
                          f"{'finirà' if review == 1 else 'finiranno'} in «{UNMATCHED_FOLDER}». Vuoi cercarli a mano "
                          "prima? (Se non hai fretta, è la cosa migliore.)")
            text.setWordWrap(True)
            wl.addWidget(text, 1)
            look = QPushButton("Cercali prima", objectName="goldButton")
            look.setCursor(Qt.CursorShape.PointingHandCursor)
            look.clicked.connect(lambda: self.done(self.SEARCH_FIRST))
            wl.addWidget(look)
            lay.addWidget(warn)

        bar = QHBoxLayout()
        self.chips: dict[str, QPushButton] = {}
        for key, label in FILTERS:
            if key == "review" and not review or key == "subs" and not subs:
                continue
            chip = QPushButton(label, objectName="seasonChip")
            chip.setCheckable(True)
            chip.setCursor(Qt.CursorShape.PointingHandCursor)
            chip.clicked.connect(lambda _c=False, k=key: self._set_filter(k))
            self.chips[key] = chip
            bar.addWidget(chip)
        bar.addStretch(1)
        self.search = QLineEdit()
        self.search.setPlaceholderText("Cerca un titolo…")
        self.search.setFixedWidth(260)
        self.search.textChanged.connect(lambda _t: self._apply_filter())
        bar.addWidget(self.search)
        lay.addLayout(bar)

        self.tree = QTreeWidget(objectName="previewTree")
        self.tree.setHeaderLabels(["", "Titolo", "Ora", "Diventa"])
        self.tree.setRootIsDecorated(False)
        self.tree.setAlternatingRowColors(True)
        self.tree.setUniformRowHeights(True)
        header = self.tree.header()
        header.setSectionResizeMode(0, QHeaderView.ResizeMode.ResizeToContents)
        header.setSectionResizeMode(1, QHeaderView.ResizeMode.Interactive)
        header.setSectionResizeMode(2, QHeaderView.ResizeMode.Stretch)
        header.setSectionResizeMode(3, QHeaderView.ResizeMode.Stretch)
        self.tree.setColumnWidth(1, 220)
        self.rows: list[tuple[QTreeWidgetItem, MovieFile | None, set[str]]] = []
        for m in sorted(changes, key=lambda m: str(m.target).lower()):
            kinds = describe_change(m)
            item = QTreeWidgetItem(["", m.display_title() + (f"  ({m.display_year()})" if m.display_year() else ""),
                                    _rel(m.path, root), _rel(m.target, root)])
            item.setCheckState(0, Qt.CheckState.Checked)
            item.setToolTip(2, str(m.path))
            item.setToolTip(3, str(m.target))
            if "review" in kinds:
                item.setForeground(3, QColor(theme.GOLD))
            self.rows.append((item, m, kinds))
            self.tree.addTopLevelItem(item)
        for movie, sub, dst in subs:
            item = QTreeWidgetItem(["", f"Sottotitolo · {movie.display_title()}", _rel(sub, root), _rel(dst, root)])
            item.setForeground(1, QColor(theme.MUTED))
            self.rows.append((item, None, {"subs"}))
            self.tree.addTopLevelItem(item)
        self.tree.itemChanged.connect(self._toggled)
        lay.addWidget(self.tree, 1)

        buttons = QHBoxLayout()
        self.counter = QLabel("", objectName="muted")
        buttons.addWidget(self.counter)
        buttons.addStretch(1)
        cancel = QPushButton("Annulla", objectName="ghostButton")
        cancel.clicked.connect(self.reject)
        self.go = QPushButton("", objectName="actionButton")
        set_icon(self.go, "play", "#ffffff")
        self.go.setCursor(Qt.CursorShape.PointingHandCursor)
        self.go.clicked.connect(self.accept)
        buttons.addWidget(cancel)
        buttons.addWidget(self.go)
        lay.addLayout(buttons)
        self._set_filter("all")
        self._update_counter()

    # ------------------------------------------------------------ comandi
    def _set_filter(self, key: str) -> None:
        self.filter = key
        for k, chip in self.chips.items():
            chip.setChecked(k == key)
        self._apply_filter()

    def _apply_filter(self) -> None:
        text = self.search.text().strip().lower()
        for item, movie, kinds in self.rows:
            ok = self.filter == "all" or self.filter in kinds
            if ok and text:
                ok = any(text in item.text(c).lower() for c in (1, 2, 3))
            item.setHidden(not ok)

    def _toggled(self, item: QTreeWidgetItem, column: int) -> None:
        if column != 0:
            return
        for row, movie, kinds in self.rows:
            if row is item and movie is not None:
                on = item.checkState(0) == Qt.CheckState.Checked
                if on:
                    self.excluded.discard(id(movie))
                else:
                    self.excluded.add(id(movie))
                # la riga tolta diventa grigia: resta com'è
                self.tree.blockSignals(True)
                for col in (1, 2, 3):
                    color = QColor(theme.GOLD) if on and col == 3 and "review" in kinds else (
                        QColor(theme.TEXT) if on else QColor("#5d5a69"))
                    item.setForeground(col, color)
                self.tree.blockSignals(False)
        self._update_counter()

    def _update_counter(self) -> None:
        n = len(self.changes) - len(self.excluded)
        self.counter.setText(f"{len(self.excluded)} tolti dall'operazione" if self.excluded else "")
        self.go.setText(f"  Ciak, si gira!  ({n})")
        self.go.setEnabled(n > 0 or bool(self.subs))

    def excluded_movies(self) -> list[MovieFile]:
        return [m for _i, m, _k in self.rows if m is not None and id(m) in self.excluded]
