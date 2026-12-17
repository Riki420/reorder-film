"""Scheda di una serie TV: scelta della stagione e dell'episodio da guardare."""

from __future__ import annotations

import subprocess
import time
from typing import Callable

from PySide6.QtCore import QSize, Qt
from PySide6.QtGui import QPixmap
from PySide6.QtWidgets import (
    QAbstractItemView, QComboBox, QDialog, QHBoxLayout, QLabel, QListWidget, QListWidgetItem, QPushButton,
    QVBoxLayout, QWidget,
)

from ..organizer import MovieFile
from . import theme

PLAYABLE = Qt.ItemDataRole.UserRole + 1  # l'episodio (MovieFile) da riprodurre, se è sul disco


def episode_rows(group: list[MovieFile], season: int, today: str | None = None) -> list[dict]:
    """Le righe di una stagione: tutti gli episodi secondo TMDb (anche quelli che non hai)
    più quelli presenti sul disco che TMDb non elenca.

    [{"number": 1, "title": "...", "file": MovieFile | None, "air_date": "2008-01-20", "aired": True}, ...]
    """
    today = today or time.strftime("%Y-%m-%d")
    files: dict[int, MovieFile] = {}
    for m in group:
        if m.episode and m.episode.season == season:
            for n in m.episode.episodes:
                files.setdefault(n, m)
    show = group[0].match if group and group[0].match else None
    listing = (show.seasons or {}).get(str(season)) if show else None
    rows: dict[int, dict] = {}
    for num, name, date in listing or []:
        rows[num] = {"number": num, "title": name or "", "file": files.get(num), "air_date": date or "",
                     "aired": bool(date) and date <= today}
    for num, m in files.items():
        if num not in rows:
            rows[num] = {"number": num, "title": m.episode_title or "", "file": m, "air_date": "", "aired": True}
    return [rows[n] for n in sorted(rows)]


def seasons_of(group: list[MovieFile]) -> list[int]:
    show = group[0].match if group and group[0].match else None
    found = {m.episode.season for m in group if m.episode and m.episode.season is not None}
    if show and show.season_counts:
        found |= {int(s) for s in show.season_counts if int(s) > 0}
    return sorted(found, key=lambda s: (s == 0, s))  # gli speciali in fondo


class SeriesDialog(QDialog):
    def __init__(self, rep: MovieFile, poster: QPixmap | None, play: Callable[[MovieFile], None],
                 trailer: Callable[[MovieFile], None], parent: QWidget | None = None):
        super().__init__(parent)
        self.group = rep.series_group or [rep]
        self.rep = rep
        self._play = play
        self.setWindowTitle(rep.display_title())
        self.resize(900, 640)
        self.setStyleSheet(f"QDialog {{ background: {theme.BG}; }}")

        outer = QVBoxLayout(self)
        outer.setContentsMargins(26, 22, 26, 22)
        outer.setSpacing(16)

        # --- intestazione: locandina e dati della serie
        head = QHBoxLayout()
        head.setSpacing(22)
        pic = self._pic = QLabel()
        pic.setFixedSize(150, 225)
        pic.setStyleSheet(f"background: {theme.SURFACE_2}; border-radius: 10px;")
        pic.setAlignment(Qt.AlignmentFlag.AlignCenter)
        pic.setText("📺")
        self.set_poster(poster)
        head.addWidget(pic, 0, Qt.AlignmentFlag.AlignTop)

        info = QVBoxLayout()
        info.setSpacing(6)
        title = QLabel(rep.display_title())
        title.setFont(theme.display_font(28))
        title.setWordWrap(True)
        info.addWidget(title)
        meta = []
        if rep.display_year():
            meta.append(str(rep.display_year()))
        show = rep.match
        if show and show.vote:
            meta.append(f"★ {show.vote:.1f}")
        if show and show.directors:
            meta.append("Ideata da " + ", ".join(show.directors))
        genres = rep.genres()
        if genres:
            meta.append(" · ".join(genres))
        meta_label = QLabel("   ·   ".join(meta), objectName="muted")
        meta_label.setWordWrap(True)
        info.addWidget(meta_label)
        if show and show.overview:
            text = show.overview[:420] + ("…" if len(show.overview) > 420 else "")
            overview = QLabel(text)
            overview.setWordWrap(True)
            overview.setStyleSheet("color: #cfcbd8;")
            info.addWidget(overview)
        info.addStretch(1)
        buttons = QHBoxLayout()
        self.play_btn = QPushButton("▶   GUARDA", objectName="playButton")
        self.play_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.play_btn.clicked.connect(self._play_selected)
        buttons.addWidget(self.play_btn)
        trailer_btn = QPushButton("🎬  Trailer", objectName="ghostButton")
        trailer_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        trailer_btn.clicked.connect(lambda: trailer(rep))
        buttons.addWidget(trailer_btn)
        folder_btn = QPushButton("📂  Cartella della stagione", objectName="ghostButton")
        folder_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        folder_btn.clicked.connect(self._open_folder)
        buttons.addWidget(folder_btn)
        buttons.addStretch(1)
        info.addLayout(buttons)
        head.addLayout(info, 1)
        outer.addLayout(head)

        # --- stagione
        row = QHBoxLayout()
        label = QLabel("STAGIONE", objectName="sectionTitle")
        row.addWidget(label)
        self.season_combo = QComboBox()
        self.season_combo.setMinimumWidth(260)
        self._seasons = seasons_of(self.group)
        for season in self._seasons:
            rows = episode_rows(self.group, season)
            have = sum(1 for r in rows if r["file"])
            aired = sum(1 for r in rows if r["aired"])
            name = "Speciali" if season == 0 else f"Stagione {season}"
            mark = "  ✓" if aired and have >= aired else ""
            self.season_combo.addItem(f"{name}   ·   {have}/{aired or have} episodi{mark}", season)
        self.season_combo.currentIndexChanged.connect(lambda _i: self._fill())
        row.addWidget(self.season_combo)
        row.addStretch(1)
        self.counter = QLabel("", objectName="muted")
        row.addWidget(self.counter)
        outer.addLayout(row)

        # --- episodi
        self.list = QListWidget()
        self.list.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
        self.list.setStyleSheet(
            f"QListWidget {{ background: {theme.SURFACE}; border: 1px solid {theme.BORDER}; border-radius: 10px; "
            f"padding: 6px; }} QListWidget::item {{ padding: 10px 12px; border-radius: 8px; }}"
            f"QListWidget::item:selected {{ background: {theme.SURFACE_3}; color: {theme.GOLD}; }}"
            f"QListWidget::item:hover {{ background: {theme.SURFACE_2}; }}")
        self.list.itemDoubleClicked.connect(lambda _it: self._play_selected())
        self.list.itemActivated.connect(lambda _it: self._play_selected())
        self.list.currentItemChanged.connect(lambda *_: self._update_play())
        outer.addWidget(self.list, 1)

        hint = QLabel("Doppio clic o Invio su un episodio per guardarlo. In grigio gli episodi che non hai.",
                      objectName="muted")
        outer.addWidget(hint)

        # si parte dalla prima stagione con episodi sul disco
        first = next((i for i, s in enumerate(self._seasons)
                      if any(r["file"] for r in episode_rows(self.group, s))), 0)
        self.season_combo.setCurrentIndex(first)
        self._fill()

    def set_poster(self, poster: QPixmap | None) -> None:
        """La locandina può arrivare dopo l'apertura (scaricata in quel momento)."""
        if poster is not None and not poster.isNull():
            self._pic.setPixmap(poster.scaled(QSize(150, 225), Qt.AspectRatioMode.KeepAspectRatioByExpanding,
                                              Qt.TransformationMode.SmoothTransformation))

    # ------------------------------------------------------------------ dati
    def _season(self) -> int | None:
        return self.season_combo.currentData()

    def _fill(self) -> None:
        self.list.clear()
        season = self._season()
        if season is None:
            return
        rows = episode_rows(self.group, season)
        first_playable = None
        for r in rows:
            m = r["file"]
            parts = [f"E{r['number']:02d}"]
            if r["title"]:
                parts.append(r["title"])
            text = "   ·   ".join(parts)
            details = []
            if m is not None:
                v = m.video
                if v is not None and v.duration_text:
                    details.append(v.duration_text)
                if v is not None and v.quality:
                    details.append(v.quality)
                if v is not None and v.italian_audio is False:
                    details.append("⚠ no audio ITA")
                text = "▶  " + text
            elif not r["aired"] and r["air_date"]:
                details.append(f"esce il {_date(r['air_date'])}")
            else:
                details.append("non sul disco")
            if details:
                text += "      —  " + "  ·  ".join(details)
            item = QListWidgetItem(text)
            if m is not None:
                item.setData(PLAYABLE, m)
                if first_playable is None:
                    first_playable = item
            else:
                item.setForeground(Qt.GlobalColor.gray)
            self.list.addItem(item)
        have = sum(1 for r in rows if r["file"])
        self.counter.setText(f"{have} episodi sul disco su {len(rows)}")
        if first_playable is not None:
            self.list.setCurrentItem(first_playable)
        self._update_play()

    def _selected_file(self) -> MovieFile | None:
        item = self.list.currentItem()
        return item.data(PLAYABLE) if item is not None else None

    def _update_play(self) -> None:
        m = self._selected_file()
        self.play_btn.setEnabled(m is not None)
        code = m.episode.code if m is not None and m.episode else ""
        self.play_btn.setText(f"▶   GUARDA {code}" if code else "▶   GUARDA")

    def _play_selected(self) -> None:
        m = self._selected_file()
        if m is not None:
            self._play(m)

    def _open_folder(self) -> None:
        m = self._selected_file()
        if m is None:
            season = self._season()
            m = next((x for x in self.group if x.episode and x.episode.season == season), self.rep)
        if m.path.exists():
            subprocess.Popen(["explorer", "/select,", str(m.path)])  # noqa: S603,S607


def _date(iso: str) -> str:
    try:
        y, mo, d = iso.split("-")
        return f"{d}/{mo}/{y}"
    except ValueError:
        return iso

