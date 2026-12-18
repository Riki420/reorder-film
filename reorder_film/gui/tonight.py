"""«Cosa guardo stasera?»: tre proposte a caso tra i titoli filtrati."""

from __future__ import annotations

import random
from typing import Callable

from PySide6.QtCore import Qt
from PySide6.QtGui import QImage, QPixmap
from PySide6.QtWidgets import QDialog, QFrame, QHBoxLayout, QLabel, QPushButton, QVBoxLayout, QWidget

from ..organizer import MovieFile, split_part
from . import theme
from .helpers import film_key, rounded

PICKS = 3
POSTER_W, POSTER_H = 210, 315


def candidates(movies: list[MovieFile], accepts: Callable[[int], bool]) -> list[MovieFile]:
    """Una scheda per film o serie fra quelli che i filtri lasciano passare. Si
    preferiscono i titoli riconosciuti (con locandina e trama), se ce ne sono."""
    seen: set = set()
    found: list[MovieFile] = []
    for row, m in enumerate(movies):
        if m.kind == "episode" and m.series_group and not m.series_rep:
            continue
        if (split_part(m) or 1) > 1 or not accepts(row):
            continue
        key = film_key(m)
        if key in seen:
            continue
        seen.add(key)
        found.append(m)
    known = [m for m in found if m.match]
    return known or found


def pick(pool: list[MovieFile], shown: set, n: int = PICKS, rng: random.Random | None = None,
         last: list[MovieFile] = ()) -> list[MovieFile]:
    """n titoli a caso, senza ripetere quelli già proposti finché ce ne sono di nuovi.
    Quando sono finiti si ricomincia, evitando se possibile gli ultimi mostrati."""
    rng = rng or random.Random()
    fresh = [m for m in pool if film_key(m) not in shown]
    if len(fresh) < n:
        shown.clear()
        recent = {film_key(m) for m in last}
        fresh = [m for m in pool if film_key(m) not in recent]
        if len(fresh) < n:
            fresh = list(pool)
    chosen = rng.sample(fresh, min(n, len(fresh)))
    shown.update(film_key(m) for m in chosen)
    return chosen


def describe(movie: MovieFile) -> str:
    parts = []
    if movie.display_year():
        parts.append(str(movie.display_year()))
    genres = movie.genres()
    if genres:
        parts.append(" · ".join(genres[:2]))
    if movie.kind == "episode":
        eps = len(movie.series_group) if movie.series_group else 1
        parts.append(f"Serie · {eps} ep.")
    elif movie.video and movie.video.duration_ms:
        parts.append(movie.video.duration_text)
    if movie.match and movie.match.vote:
        parts.append(f"★ {movie.match.vote:.1f}")
    return "   ·   ".join(parts)


class _Card(QFrame):
    def __init__(self, parent: QWidget):
        super().__init__(parent)
        self.setObjectName("tonightCard")
        self.setStyleSheet(f"QFrame#tonightCard {{ background: {theme.SURFACE}; border: 1px solid {theme.BORDER};"
                           f" border-radius: 16px; }}")
        self.movie: MovieFile | None = None
        lay = QVBoxLayout(self)
        lay.setContentsMargins(16, 16, 16, 16)
        lay.setSpacing(8)
        self.poster = QLabel()
        self.poster.setFixedSize(POSTER_W, POSTER_H)
        self.poster.setAlignment(Qt.AlignmentFlag.AlignCenter)
        lay.addWidget(self.poster, 0, Qt.AlignmentFlag.AlignHCenter)
        self.title = QLabel()
        self.title.setFont(theme.display_font(17))
        self.title.setWordWrap(True)
        lay.addWidget(self.title)
        self.meta = QLabel(objectName="muted")
        self.meta.setWordWrap(True)
        lay.addWidget(self.meta)
        self.plot = QLabel()
        self.plot.setWordWrap(True)
        self.plot.setStyleSheet("color: #cfcbd8;")
        self.plot.setAlignment(Qt.AlignmentFlag.AlignTop | Qt.AlignmentFlag.AlignLeft)
        lay.addWidget(self.plot, 1)
        row = QHBoxLayout()
        self.play = QPushButton("▶  Guarda", objectName="goldButton")
        self.show_btn = QPushButton("Scheda", objectName="ghostButton")
        for b in (self.play, self.show_btn):
            b.setCursor(Qt.CursorShape.PointingHandCursor)
            row.addWidget(b)
        lay.addLayout(row)
        self.setFixedWidth(POSTER_W + 60)
        self.setMinimumHeight(POSTER_H + 250)  # locandina, titolo, dati, trama e pulsanti

    def set_movie(self, movie: MovieFile, pixmap: QPixmap | None) -> None:
        self.movie = movie
        self.title.setText(movie.display_title())
        self.meta.setText(describe(movie))
        plot = (movie.match.overview if movie.match else "") or "Nessuna trama disponibile."
        self.plot.setText(plot if len(plot) <= 230 else plot[:227].rsplit(" ", 1)[0] + "…")
        self.play.setText("📺  Episodi" if movie.kind == "episode" else "▶  Guarda")
        self.set_poster(pixmap)

    def set_poster(self, pixmap: QPixmap | None) -> None:
        if pixmap is not None and not pixmap.isNull():
            scaled = pixmap.scaled(POSTER_W, POSTER_H, Qt.AspectRatioMode.KeepAspectRatioByExpanding,
                                   Qt.TransformationMode.SmoothTransformation)
            self.poster.setPixmap(rounded(scaled, POSTER_W, POSTER_H, 12))
            self.poster.setStyleSheet("")
        else:
            self.poster.setPixmap(QPixmap())
            self.poster.setText("🎬")
            self.poster.setStyleSheet(f"background: {theme.SURFACE_2}; border-radius: 12px; "
                                      f"color: {theme.MUTED}; font-size: 64px;")


class TonightDialog(QDialog):
    """Tre proposte; «Altri 3» ne pesca di nuove senza ripetere quelle già viste."""

    def __init__(self, pool: list[MovieFile], context: str, poster: Callable[[MovieFile], QPixmap | None],
                 loader, play: Callable[[MovieFile], None], show: Callable[[MovieFile], None],
                 parent: QWidget | None = None, rng: random.Random | None = None):
        super().__init__(parent)
        self.pool = pool
        self._poster = poster
        self._play = play
        self._show = show
        self._rng = rng or random.Random()
        self.shown: set = set()
        self.loader = loader
        self.setWindowTitle("Cosa guardo stasera?")

        lay = QVBoxLayout(self)
        lay.setContentsMargins(26, 22, 26, 22)
        lay.setSpacing(14)
        title = QLabel("🎲  Cosa guardo stasera?")
        title.setFont(theme.display_font(24))
        lay.addWidget(title)
        sub = QLabel(context, objectName="muted")
        sub.setWordWrap(True)
        lay.addWidget(sub)
        row = QHBoxLayout()
        row.setSpacing(16)
        self.cards: list[_Card] = []
        for _ in range(min(PICKS, len(pool))):
            card = _Card(self)
            card.play.clicked.connect(lambda _c=False, c=card: self._do(self._play, c))
            card.show_btn.clicked.connect(lambda _c=False, c=card: self._do(self._show, c))
            self.cards.append(card)
            row.addWidget(card)
        lay.addLayout(row, 1)
        buttons = QHBoxLayout()
        self.again = QPushButton("🎲  Altri 3", objectName="goldButton")
        self.again.setCursor(Qt.CursorShape.PointingHandCursor)
        self.again.clicked.connect(self.shuffle)
        self.again.setVisible(len(pool) > PICKS)
        close = QPushButton("Chiudi", objectName="ghostButton")
        close.clicked.connect(self.reject)
        buttons.addStretch(1)
        buttons.addWidget(self.again)
        buttons.addWidget(close)
        lay.addLayout(buttons)
        if loader is not None:
            loader.loaded.connect(self._poster_loaded)
        self.shuffle()

    def shuffle(self) -> None:
        last = [c.movie for c in self.cards if c.movie is not None]
        for card, movie in zip(self.cards, pick(self.pool, self.shown, len(self.cards), self._rng, last)):
            card.set_movie(movie, self._poster(movie))

    def _poster_loaded(self, _key: str, _image: QImage) -> None:
        for card in self.cards:
            if card.movie is not None and card.poster.pixmap().isNull():
                pm = self._poster(card.movie)
                if pm is not None:
                    card.set_poster(pm)

    def _do(self, action: Callable[[MovieFile], None], card: _Card) -> None:
        if card.movie is not None:
            movie = card.movie
            self.accept()
            action(movie)

    def done(self, result: int) -> None:  # noqa: D401
        if self.loader is not None:
            try:
                self.loader.loaded.disconnect(self._poster_loaded)
            except (RuntimeError, TypeError):
                pass
        super().done(result)
