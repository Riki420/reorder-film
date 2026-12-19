"""La pagina della saga: tutti i film secondo TMDb, in ordine di uscita, con quelli
che hai (e quali hai già visto) e quelli che ti mancano."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Callable

from PySide6.QtCore import QRect, QRectF, QSize, Qt, QUrl
from PySide6.QtGui import QColor, QDesktopServices, QIcon, QImage, QLinearGradient, QPainter, QPainterPath, QPixmap
from PySide6.QtWidgets import (QDialog, QHBoxLayout, QLabel, QPushButton, QScrollArea, QToolButton,
                               QVBoxLayout, QWidget)

from ..organizer import MovieFile, saga_folder_name
from . import theme
from .detail_widgets import FlowBox
from .helpers import BACKDROP_SIZE, rounded
from .model import SIZE

CARD_W, CARD_H = 150, 225


@dataclass
class SagaEntry:
    tmdb_id: int | None
    title: str
    year: int | None
    poster: str
    movie: MovieFile | None    # None: non ce l'hai
    watched: bool = False


def saga_entries(info: dict, owned: dict[int, MovieFile], is_watched: Callable[[MovieFile], bool]) -> list[SagaEntry]:
    """I film della saga in ordine di uscita (come li elenca TMDb), con i tuoi abbinati."""
    entries = []
    for part in info.get("parts", []):
        movie = owned.get(part.get("id"))
        entries.append(SagaEntry(part.get("id"), movie.display_title() if movie else part.get("title", ""),
                                 part.get("year"), part.get("poster") or "", movie,
                                 bool(movie and is_watched(movie))))
    return entries


def next_to_watch(entries: list[SagaEntry]) -> SagaEntry | None:
    """Il primo film della saga che hai e non hai ancora visto."""
    return next((e for e in entries if e.movie is not None and not e.watched), None)


def _badge(pm: QPixmap, entry: SagaEntry) -> QPixmap:
    """Locandina con il segno: ✓ visto, oppure grigia con «NON CE L'HAI»."""
    out = QPixmap(pm)
    p = QPainter(out)
    p.setRenderHint(QPainter.RenderHint.Antialiasing)
    if entry.movie is None:
        clip = QPainterPath()
        clip.addRoundedRect(QRectF(out.rect()), 8, 8)
        p.setClipPath(clip)  # la fascia segue gli angoli arrotondati della locandina
        p.fillRect(out.rect(), QColor(10, 10, 16, 165))
        band = QRect(0, out.height() - 34, out.width(), 34)
        p.fillRect(band, QColor(0, 0, 0, 190))
        p.setPen(QColor(theme.MUTED))
        p.setFont(theme.display_font(17, bold=False))
        p.drawText(band, Qt.AlignmentFlag.AlignCenter, "NON CE L'HAI")
    elif entry.watched:
        r = QRect(out.width() - 40, 8, 32, 32)
        p.setBrush(QColor(theme.GOLD))
        p.setPen(Qt.PenStyle.NoPen)
        p.drawEllipse(r)
        p.setPen(QColor("#15120a"))
        font = p.font()
        font.setPixelSize(19)
        font.setBold(True)
        p.setFont(font)
        p.drawText(r, Qt.AlignmentFlag.AlignCenter, "✓")
    p.end()
    return out


class SagaDialog(QDialog):
    """Intestazione con l'immagine della saga, poi tutte le locandine in ordine di uscita."""

    def __init__(self, info: dict, entries: list[SagaEntry], loader, show: Callable[[MovieFile], None],
                 play: Callable[[MovieFile], None], parent: QWidget | None = None):
        super().__init__(parent)
        self.info, self.entries, self.loader = info, entries, loader
        self._show, self._play = show, play
        name = saga_folder_name(info["name"]) if info.get("name") else "La saga"
        self.name = name
        self.setWindowTitle(name)
        self.resize(980, 720)

        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 18)
        lay.setSpacing(12)
        self.header = QLabel()
        self.header.setFixedHeight(230)
        self.header.setAlignment(Qt.AlignmentFlag.AlignBottom | Qt.AlignmentFlag.AlignLeft)
        self.header.setStyleSheet(f"background: {theme.SURFACE_2};")
        lay.addWidget(self.header)

        body = QVBoxLayout()
        body.setContentsMargins(28, 0, 28, 0)
        body.setSpacing(10)
        owned = [e for e in entries if e.movie is not None]
        seen = [e for e in owned if e.watched]
        missing = len(entries) - len(owned)
        stats = f"Ne hai {len(owned)} su {len(entries)}"
        if seen:
            stats += f"  ·  {len(seen)} già vist{'o' if len(seen) == 1 else 'i'}"
        if missing:
            stats += f"  ·  ne mancano {missing}" if missing > 1 else "  ·  ne manca 1"
        self.stats = QLabel(stats, objectName="muted")
        row = QHBoxLayout()
        row.addWidget(self.stats)
        row.addStretch(1)
        self.next_entry = next_to_watch(entries)
        self.play_btn = QPushButton(objectName="goldButton")
        self.play_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        if self.next_entry is not None:
            label = "Inizia la saga" if not seen else "Continua la saga"
            self.play_btn.setText(f"▶  {label}: {self.next_entry.title}")
            self.play_btn.clicked.connect(lambda: self._do(self._play, self.next_entry.movie))
        self.play_btn.setVisible(self.next_entry is not None)
        row.addWidget(self.play_btn)
        body.addLayout(row)
        if info.get("overview"):
            overview = QLabel(info["overview"])
            overview.setWordWrap(True)
            body.addWidget(overview)

        self.grid = FlowBox(spacing=14)
        self.cards: dict[str, list[tuple[QToolButton, SagaEntry]]] = {}
        for entry in entries:
            btn = QToolButton(objectName="posterThumb")
            btn.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonTextUnderIcon)
            btn.setIconSize(QSize(CARD_W, CARD_H))
            btn.setFixedWidth(CARD_W + 12)
            title = entry.title if len(entry.title) <= 20 else entry.title[:19].rstrip() + "…"
            btn.setText(title + (f"\n{entry.year}" if entry.year else "\nprossimamente"))
            btn.setCursor(Qt.CursorShape.PointingHandCursor)
            if entry.movie is not None:
                btn.setToolTip(f"{entry.title}  ·  apri la scheda")
                btn.clicked.connect(lambda _c=False, m=entry.movie: self._do(self._show, m))
            else:
                btn.setToolTip(f"{entry.title}  ·  non è nella tua collezione: apri la pagina su TMDb")
                btn.clicked.connect(lambda _c=False, i=entry.tmdb_id: QDesktopServices.openUrl(
                    QUrl(f"https://www.themoviedb.org/movie/{i}")))
            btn.setIcon(QIcon(_badge(self._blank(), entry)))
            if entry.poster:
                self.cards.setdefault(f"{SIZE}{entry.poster}", []).append((btn, entry))
            self.grid.add(btn)
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QScrollArea.Shape.NoFrame)
        holder = QWidget()
        hl = QVBoxLayout(holder)
        hl.setContentsMargins(0, 4, 0, 4)
        hl.addWidget(self.grid)
        hl.addStretch(1)
        scroll.setWidget(holder)
        body.addWidget(scroll, 1)
        lay.addLayout(body, 1)
        close = QPushButton("Chiudi", objectName="ghostButton")
        close.clicked.connect(self.reject)
        foot = QHBoxLayout()
        foot.setContentsMargins(28, 0, 28, 0)
        foot.addStretch(1)
        foot.addWidget(close)
        lay.addLayout(foot)

        self._backdrop: QPixmap | None = None
        self._paint_header()
        if loader is not None:
            loader.loaded.connect(self._image_loaded)
            for key in self.cards:
                loader.request(key[len(SIZE):], SIZE)
            if info.get("bd"):
                loader.request(info["bd"], BACKDROP_SIZE)

    @staticmethod
    def _blank() -> QPixmap:
        pm = QPixmap(CARD_W, CARD_H)
        pm.fill(QColor(theme.SURFACE_3))
        return rounded(pm, CARD_W, CARD_H, 8)

    def _paint_header(self) -> None:
        w, h = max(self.width(), 980), self.header.height()
        pm = QPixmap(w, h)
        pm.fill(QColor(theme.SURFACE_2))
        p = QPainter(pm)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        if self._backdrop is not None:
            src = self._backdrop.scaled(w, h, Qt.AspectRatioMode.KeepAspectRatioByExpanding,
                                        Qt.TransformationMode.SmoothTransformation)
            p.drawPixmap(0, (h - src.height()) // 2, src)
        grad = QLinearGradient(0, 0, 0, h)
        grad.setColorAt(0, QColor(0, 0, 0, 40))
        grad.setColorAt(1, QColor(theme.BG))
        p.fillRect(pm.rect(), grad)
        p.setPen(QColor(theme.GOLD))
        p.setFont(theme.display_font(18, bold=False))
        p.drawText(QRect(28, h - 92, w - 56, 24), Qt.AlignmentFlag.AlignLeft, "LA SAGA")
        p.setPen(QColor(theme.TEXT))
        p.setFont(theme.display_font(44))
        p.drawText(QRect(28, h - 70, w - 56, 62), Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter,
                   self.name.upper())
        p.end()
        self.header.setPixmap(pm)

    def _image_loaded(self, key: str, image: QImage) -> None:
        if image.isNull():
            return
        if self.info.get("bd") and key == f"{BACKDROP_SIZE}{self.info['bd']}":
            self._backdrop = QPixmap.fromImage(image)
            self._paint_header()
            return
        for btn, entry in self.cards.get(key, []):
            pm = QPixmap.fromImage(image).scaled(CARD_W, CARD_H, Qt.AspectRatioMode.KeepAspectRatioByExpanding,
                                                 Qt.TransformationMode.SmoothTransformation)
            btn.setIcon(QIcon(_badge(rounded(pm, CARD_W, CARD_H, 8), entry)))

    def _do(self, action: Callable[[MovieFile], None], movie: MovieFile | None) -> None:
        if movie is not None:
            self.accept()
            action(movie)

    def done(self, result: int) -> None:  # noqa: D401
        if self.loader is not None:
            try:
                self.loader.loaded.disconnect(self._image_loaded)
            except (RuntimeError, TypeError):
                pass
        super().done(result)
