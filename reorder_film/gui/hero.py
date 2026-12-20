"""La vetrina in cima alla Home: un titolo in evidenza con l'immagine di scena, che
cambia da sola ogni pochi secondi con una dissolvenza."""

from __future__ import annotations

import random
from typing import Callable

from PySide6.QtCore import QEasingCurve, QRect, QRectF, Qt, QTimer, QVariantAnimation, Signal
from PySide6.QtGui import QColor, QFont, QLinearGradient, QPainter, QPainterPath, QPixmap
from PySide6.QtWidgets import QPushButton, QWidget

from ..organizer import MovieFile, split_part
from . import theme
from .icons import set_icon
from .theme import c
from .tv_mode import _clip
from .title_art import paint_title
from .widgets import paint_cover

SLIDES = 6            # titoli in vetrina
INTERVAL_MS = 6000    # ogni quanto cambia
FADE_MS = 700         # durata della dissolvenza
HEIGHT = 390  # la vetrina in cima alla Home (era 340: un po' più di respiro)


def _added(m: MovieFile) -> float:
    if m.kind == "episode" and m.series_group:
        return max((e.added or 0) for e in m.series_group)
    return m.added or 0


def hero_picks(movies: list[MovieFile], content: str = "", n: int = SLIDES,
               rng: random.Random | None = None) -> list[MovieFile]:
    """I titoli della vetrina: metà fra gli ultimi arrivati, metà a caso fra quelli con
    un buon voto. Servono immagine di scena e trama; uno per film o serie."""
    rng = rng or random.Random()
    seen: set = set()
    pool: list[MovieFile] = []
    for m in movies:
        if m.kind == "episode" and m.series_group and not m.series_rep:
            continue
        if (split_part(m) or 1) > 1 or not m.match or not m.match.backdrop_path or not m.match.overview:
            continue
        if (content == "film" and m.kind != "film") or (content == "tv" and m.kind != "episode"):
            continue
        key = (m.kind, m.match.tmdb_id)
        if key in seen:
            continue
        seen.add(key)
        pool.append(m)
    recent = sorted(pool, key=lambda m: -_added(m))[: max(1, n // 2)]
    rest = [m for m in pool if m not in recent and (m.match.vote or 0) >= 6.5] or \
           [m for m in pool if m not in recent]
    picks = recent + rng.sample(rest, min(n - len(recent), len(rest)))
    return picks[:n]


class HomeHero(QWidget):
    open_requested = Signal(object)  # MovieFile

    def __init__(self, backdrop: Callable[[MovieFile], QPixmap | None] | None = None, parent=None):
        super().__init__(parent)
        self.setFixedHeight(HEIGHT)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self._backdrop = backdrop or (lambda _m: None)
        self._logo: Callable[[MovieFile], QPixmap | None] = lambda _m: None
        self.movies: list[MovieFile] = []
        self.index = 0
        self._previous: MovieFile | None = None
        self._fade = 1.0
        self._dots: list[tuple[QRect, int]] = []
        self.open_btn = QPushButton("Apri la scheda", self, objectName="goldButton")
        set_icon(self.open_btn, "info", "#17120a")
        self.open_btn.setMinimumHeight(40)
        self.open_btn.clicked.connect(self._open)
        self.timer = QTimer(self)
        self.timer.setInterval(INTERVAL_MS)
        self.timer.timeout.connect(lambda: self.show_slide(self.index + 1))
        self.anim = QVariantAnimation(self)
        self.anim.setDuration(FADE_MS)
        self.anim.setStartValue(0.0)
        self.anim.setEndValue(1.0)
        self.anim.setEasingCurve(QEasingCurve.Type.InOutQuad)
        self.anim.valueChanged.connect(self._on_fade)

    # ------------------------------------------------------------ contenuto
    def set_source(self, backdrop: Callable[[MovieFile], QPixmap | None],
                   logo: Callable[[MovieFile], QPixmap | None] | None = None) -> None:
        self._backdrop = backdrop
        self._logo = logo or (lambda _m: None)

    def set_movies(self, movies: list[MovieFile]) -> None:
        self.movies = list(movies)
        self.index = 0
        self._previous = None
        self._fade = 1.0
        self.setVisible(bool(self.movies))
        self.timer.stop()
        if len(self.movies) > 1:
            self.timer.start()
        for m in self.movies[:2]:
            self._backdrop(m)  # chiede subito le prime immagini
        self.update()

    @property
    def current(self) -> MovieFile | None:
        return self.movies[self.index] if self.movies else None

    def show_slide(self, index: int) -> None:
        if not self.movies:
            return
        index %= len(self.movies)
        if index == self.index:
            return
        self._previous = self.current
        self.index = index
        self._backdrop(self.movies[(index + 1) % len(self.movies)])  # prepara la successiva
        self.anim.stop()
        self.anim.start()
        if self.timer.isActive():
            self.timer.start()  # riparte da capo dopo un cambio a mano

    def image_loaded(self) -> None:
        self.update()

    def _on_fade(self, value) -> None:
        self._fade = float(value)
        if self._fade >= 1.0:
            self._previous = None
        self.update()

    def _open(self) -> None:
        if self.current is not None:
            self.open_requested.emit(self.current)

    # --------------------------------------------------------------- eventi
    def showEvent(self, event) -> None:  # noqa: N802
        if len(self.movies) > 1:
            self.timer.start()
        super().showEvent(event)

    def hideEvent(self, event) -> None:  # noqa: N802
        self.timer.stop()
        super().hideEvent(event)

    def mouseReleaseEvent(self, event) -> None:  # noqa: N802
        if event.button() != Qt.MouseButton.LeftButton:
            return
        pos = event.position().toPoint()
        for rect, i in self._dots:
            if rect.adjusted(-6, -8, 6, 8).contains(pos):
                self.show_slide(i)
                return
        self._open()

    def resizeEvent(self, event) -> None:  # noqa: N802
        self.open_btn.move(self._text_x(), self.height() - 92)
        super().resizeEvent(event)

    def _text_x(self) -> int:
        return 40

    # -------------------------------------------------------------- disegno
    def paintEvent(self, _event) -> None:  # noqa: N802
        movie = self.current
        if movie is None:
            return
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
        r = QRectF(self.rect()).adjusted(8, 8, -8, -4)
        frame = QPainterPath()
        frame.addRoundedRect(r, 18, 18)
        p.setClipPath(frame)
        p.fillRect(r, c(theme.SURFACE))
        area = QRect(int(r.left() + r.width() * 0.32), int(r.top()), int(r.width() * 0.68), int(r.height()))
        # l'immagine di prima resta sotto mentre la nuova compare
        if self._previous is not None and self._fade < 1.0:
            self._paint_image(p, area, self._previous, 1.0)
        self._paint_image(p, area, movie, self._fade)
        left = QLinearGradient(area.left(), 0, area.left() + area.width() * 0.55, 0)
        left.setColorAt(0.0, c(theme.SURFACE, 255))
        left.setColorAt(1.0, c(theme.SURFACE, 0))
        p.fillRect(area, left)
        bottom = QLinearGradient(0, r.bottom() - 120, 0, r.bottom())
        bottom.setColorAt(0.0, c(theme.SURFACE, 0))
        bottom.setColorAt(1.0, c(theme.SURFACE, 200))
        p.fillRect(r, bottom)

        # testi: dissolvenza anche per loro
        p.setOpacity(0.35 + 0.65 * self._fade)
        x, w = self._text_x(), int(r.width() * 0.46)
        y = int(r.top()) + 34
        p.setPen(c(theme.GOLD))
        kicker = QFont("Segoe UI")
        kicker.setPixelSize(11)
        kicker.setBold(True)
        kicker.setLetterSpacing(QFont.SpacingType.AbsoluteSpacing, 1.6)
        p.setFont(kicker)
        label = "NUOVO NELLA COLLEZIONE" if self.index < max(1, len(self.movies) // 2) else "IN EVIDENZA"
        p.drawText(QRect(x, y, w, 18), Qt.AlignmentFlag.AlignLeft, label)
        y += 26
        used = paint_title(p, QRect(x, y, int(w * 0.85), 96), movie.display_title(), self._logo(movie), 40, 26)
        y += used + 8
        meta = []
        if movie.display_year():
            meta.append(str(movie.display_year()))
        if movie.kind == "episode":
            meta.append("Serie TV")
        if movie.genres():
            meta.append(", ".join(movie.genres()[:2]))
        meta_font = QFont("Segoe UI")
        meta_font.setPixelSize(14)
        p.setFont(meta_font)
        p.setPen(c(theme.MUTED))
        meta_text = "  ·  ".join(meta)
        p.drawText(QRect(x, y, w, 20), Qt.AlignmentFlag.AlignLeft, meta_text)
        if movie.match and movie.match.vote:
            vx = x + p.fontMetrics().horizontalAdvance(meta_text + "    ")
            p.setPen(c(theme.GREEN if movie.match.vote >= 7 else theme.GOLD))
            p.drawText(QRect(vx, y, 120, 20), Qt.AlignmentFlag.AlignLeft, f"★ {movie.match.vote:.1f}")
        y += 30
        body = QFont("Segoe UI")
        body.setPixelSize(14)
        p.setFont(body)
        p.setPen(QColor("#d6d2de"))
        overview = movie.match.overview if movie.match else ""
        lines = max(1, (self.height() - 100 - y) // (p.fontMetrics().lineSpacing() or 1))
        p.drawText(QRect(x, y, w, self.height() - 100 - y), Qt.TextFlag.TextWordWrap,
                   _clip(overview, p.fontMetrics(), w, min(lines, 3)))
        p.setOpacity(1.0)

        # pallini: quale titolo della vetrina si sta guardando
        self._dots = []
        n = len(self.movies)
        if n > 1:
            dx = int(r.right()) - 24 - n * 18
            dy = int(r.bottom()) - 26
            for i in range(n):
                active = i == self.index
                dot = QRect(dx + i * 18, dy, 22 if active else 8, 8)
                if active:
                    dx += 14
                p.setPen(Qt.PenStyle.NoPen)
                p.setBrush(c(theme.GOLD) if active else c("#ffffff", 90))
                p.drawRoundedRect(QRectF(dot), 4, 4)
                self._dots.append((dot, i))
        p.setClipping(False)
        p.setPen(c(theme.BORDER))
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.drawRoundedRect(r, 18, 18)
        p.end()

    def _paint_image(self, p: QPainter, area: QRect, movie: MovieFile, opacity: float) -> None:
        image = self._backdrop(movie)
        if image is None or image.isNull():
            return
        p.setOpacity(opacity)
        paint_cover(p, area, image, anchor_y=0.3)
        p.setOpacity(1.0)
