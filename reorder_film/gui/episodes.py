"""Stagioni ed episodi dentro la scheda della serie (niente finestra a parte).

← → cambiano stagione, ↑ ↓ scorrono gli episodi, Invio guarda: funziona uguale con la
tastiera e con il telefono come telecomando."""

from __future__ import annotations

from ..parser import season_name

from typing import Callable

from PySide6.QtCore import QSize, Qt, Signal
from PySide6.QtWidgets import (QAbstractItemView, QComboBox, QHBoxLayout, QLabel, QListWidget, QListWidgetItem,
                               QPushButton, QVBoxLayout, QWidget)

from ..organizer import MovieFile, episode_order, italian_order_suggested
from .detail_widgets import FlowBox
from .series_dialog import PLAYABLE, episode_rows, seasons_of

ROW_H = 44
MAX_ROWS = 12


class EpisodesPanel(QWidget):
    play = Signal(object)          # MovieFile: l'episodio da guardare
    order_changed = Signal(str)    # "tmdb" | "ita"
    selection_changed = Signal()

    def __init__(self, parent: QWidget | None = None):
        super().__init__(parent)
        self.rep: MovieFile | None = None
        self.group: list[MovieFile] = []
        self.seasons: list[int] = []
        self.season_index = 0
        self._fraction: Callable[[MovieFile], float | None] = lambda _m: None
        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(10)
        self.season_box = FlowBox(spacing=6)
        lay.addWidget(self.season_box)
        order_row = QHBoxLayout()
        self.order_label = QLabel("Numerazione", objectName="factKey")
        self.order_combo = QComboBox()
        self.order_combo.addItem("Come TMDb", "tmdb")
        self.order_combo.addItem("Italiana (senza gli episodi non trasmessi in Italia)", "ita")
        self.order_combo.currentIndexChanged.connect(
            lambda _i: self.order_changed.emit(self.order_combo.currentData()))
        order_row.addWidget(self.order_label)
        order_row.addWidget(self.order_combo, 1)
        self.order_row = QWidget()
        self.order_row.setLayout(order_row)
        order_row.setContentsMargins(0, 0, 0, 0)
        lay.addWidget(self.order_row)
        self.counter = QLabel("", objectName="muted")
        lay.addWidget(self.counter)
        self.list = QListWidget(objectName="episodeList")
        self.list.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
        self.list.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.list.itemDoubleClicked.connect(lambda _it: self.play_current())
        self.list.itemActivated.connect(lambda _it: self.play_current())
        self.list.currentItemChanged.connect(lambda *_: self.selection_changed.emit())
        lay.addWidget(self.list)
        self.hint = QLabel("← → stagione   ·   ↑ ↓ episodio   ·   Invio guarda", objectName="muted")
        self.hint.setStyleSheet("font-size: 11px;")
        lay.addWidget(self.hint)

    # ------------------------------------------------------------- contenuto
    def set_series(self, rep: MovieFile, fraction: Callable[[MovieFile], float | None],
                   start: MovieFile | None = None) -> None:
        """La serie; `start` è l'episodio da cui ripartire (selezionato all'apertura)."""
        self.rep = rep
        self.group = rep.series_group or [rep]
        self._fraction = fraction
        self.seasons = seasons_of(self.group)
        show = rep.match
        has_order = show is not None and bool(show.seasons)
        self.order_row.setVisible(has_order and (episode_order(show) == "ita" or italian_order_suggested(show)))
        if has_order:
            self.order_combo.blockSignals(True)
            self.order_combo.setCurrentIndex(1 if episode_order(show) == "ita" else 0)
            self.order_combo.blockSignals(False)
        index = 0
        if start is not None and start.episode and start.episode.season in self.seasons:
            index = self.seasons.index(start.episode.season)
        else:
            index = next((i for i, s in enumerate(self.seasons)
                          if any(r["file"] for r in episode_rows(self.group, s))), 0)
        self._build_seasons()
        self.show_season(index, select=start)

    def _build_seasons(self) -> None:
        self.season_box.clear()
        self._season_btns: list[QPushButton] = []
        for i, season in enumerate(self.seasons):
            rows = episode_rows(self.group, season)
            have = sum(1 for r in rows if r["file"])
            name = season_name(season)
            b = QPushButton(f"{name}  ·  {have}/{sum(1 for r in rows if r['aired']) or have}",
                            objectName="seasonChip", checkable=True)
            b.setCursor(Qt.CursorShape.PointingHandCursor)
            b.setFocusPolicy(Qt.FocusPolicy.NoFocus)
            b.clicked.connect(lambda _c=False, i=i: self.show_season(i))
            self.season_box.add(b)
            self._season_btns.append(b)

    def show_season(self, index: int, select: MovieFile | None = None) -> None:
        if not self.seasons:
            return
        index = max(0, min(len(self.seasons) - 1, index))
        self.season_index = index
        for i, b in enumerate(getattr(self, "_season_btns", [])):
            b.setChecked(i == index)
        self.list.clear()
        rows = episode_rows(self.group, self.seasons[index])
        chosen = None
        first_new = None
        for r in rows:
            m = r["file"]
            text = f"E{r['number']:02d}" + (f"   {r['title']}" if r["title"] else "")
            details = []
            if m is not None:
                seen = self._fraction(m)
                if seen is not None and seen >= 1.0:
                    text = "✓  " + text
                else:
                    text = "▶  " + text
                    if first_new is None:
                        first_new = m
                if seen is not None and 0 < seen < 1.0:
                    details.append(f"visto al {int(seen * 100)}%")
                v = m.video
                if v is not None and v.duration_text:
                    details.append(v.duration_text)
                if v is not None and v.italian_audio is False:
                    details.append("no audio ITA")
            elif not r["aired"] and r["air_date"]:
                details.append(f"esce il {r['air_date'][8:10]}/{r['air_date'][5:7]}/{r['air_date'][:4]}")
            else:
                details.append("non sul disco")
            if details:
                text += "      ·  " + "  ·  ".join(details)
            item = QListWidgetItem(text)
            item.setSizeHint(QSize(0, ROW_H))
            if m is not None:
                item.setData(PLAYABLE, m)
                if m is select:
                    chosen = item
            else:
                item.setForeground(Qt.GlobalColor.gray)
            self.list.addItem(item)
        have = sum(1 for r in rows if r["file"])
        self.counter.setText(f"{have} episodi sul disco su {len(rows)}")
        target = chosen
        if target is None:
            wanted = first_new
            for i in range(self.list.count()):
                it = self.list.item(i)
                if it.data(PLAYABLE) is not None and (wanted is None or it.data(PLAYABLE) is wanted):
                    target = it
                    break
        if target is not None:
            self.list.setCurrentItem(target)
            self.list.scrollToItem(target)
        self.list.setFixedHeight(min(MAX_ROWS, max(1, self.list.count())) * ROW_H + 14)
        self.selection_changed.emit()

    # ------------------------------------------------------------- comandi
    def current_file(self) -> MovieFile | None:
        item = self.list.currentItem()
        return item.data(PLAYABLE) if item is not None else None

    def move_episode(self, delta: int) -> None:
        row = max(0, min(self.list.count() - 1, self.list.currentRow() + delta))
        self.list.setCurrentRow(row)
        self.list.scrollToItem(self.list.item(row))

    def move_season(self, delta: int) -> None:
        self.show_season(self.season_index + delta)

    def play_current(self) -> None:
        m = self.current_file()
        if m is not None:
            self.play.emit(m)

    def handle_key(self, key) -> bool:
        """Tastiera e telecomando: True se il tasto è servito qui."""
        if key == Qt.Key.Key_Up:
            self.move_episode(-1)
        elif key == Qt.Key.Key_Down:
            self.move_episode(1)
        elif key == Qt.Key.Key_Left:
            self.move_season(-1)
        elif key == Qt.Key.Key_Right:
            self.move_season(1)
        elif key in (Qt.Key.Key_Return, Qt.Key.Key_Enter):
            self.play_current()
        else:
            return False
        return True
