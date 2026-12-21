"""La vetrina in cima alla Home: un titolo in evidenza con l'immagine di scena, che
cambia da sola ogni pochi secondi con una dissolvenza."""

from __future__ import annotations

import random
from typing import Callable

from PySide6.QtCore import QEasingCurve, QPointF, QRect, QRectF, Qt, QTimer, QVariantAnimation, Signal
from PySide6.QtGui import QColor, QFont, QImage, QLinearGradient, QPainter, QPainterPath, QPixmap, QRadialGradient
from PySide6.QtWidgets import QPushButton, QWidget

from ..organizer import MovieFile, split_part
from . import theme
from .icons import set_icon, spaced
from .theme import c
from .title_art import paint_title
from .tonight import describe
from .tv_mode import _clip, _hms, _shadow_text, backdrop_tint, quality_tags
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
    open_requested = Signal(object)  # MovieFile: la scheda
    play_requested = Signal(object)  # MovieFile: «Guarda» (per una serie: gli episodi)
    tint_changed = Signal(object)    # QColor del film in vetrina, o None: per i colori dal film

    def __init__(self, backdrop: Callable[[MovieFile], QPixmap | None] | None = None, parent=None):
        super().__init__(parent)
        if theme.MODE == "chiaro":                 # la vetrina resta al buio: scritte chiare sulle immagini
            self.setStyleSheet(theme.night_stylesheet())
        self.setFixedHeight(HEIGHT)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self._backdrop = backdrop or (lambda _m: None)
        self._logo: Callable[[MovieFile], QPixmap | None] = lambda _m: None
        self.movies: list[MovieFile] = []
        self.index = 0
        self._previous: MovieFile | None = None
        self._fade = 1.0
        self._block_h: dict = {}   # altezza del blocco di testo, misurata una volta per film e misura
        self._dots: list[tuple[QRect, int]] = []
        # dalla finestra: punto raggiunto e visti (per «Riprendi da…» e la barretta)
        self.progress: Callable[[MovieFile], float | None] = lambda _m: None
        self.resume: Callable[[MovieFile], int] = lambda _m: 0
        self.watched: Callable[[MovieFile], bool] = lambda _m: False
        self.play_btn = QPushButton("Guarda", self, objectName="playButton")
        set_icon(self.play_btn, "play", "#ffffff")
        self.play_btn.setFixedHeight(44)
        self.play_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.play_btn.clicked.connect(lambda: self.current is not None and self.play_requested.emit(self.current))
        self.open_btn = QPushButton("Scheda", self, objectName="ghostButton")
        set_icon(self.open_btn, "info", theme.NIGHT.TEXT)
        self.open_btn.setFixedHeight(44)
        self.open_btn.setCursor(Qt.CursorShape.PointingHandCursor)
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
        self._tint_key = None  # l'ultimo colore mandato alla finestra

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
        self._send_tint()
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
        self._send_tint()
        if self.timer.isActive():
            self.timer.start()  # riparte da capo dopo un cambio a mano

    def image_loaded(self) -> None:
        self._send_tint()
        self.update()

    def tint(self) -> QColor | None:
        """Il colore dell'immagine del titolo in vetrina (None finché l'immagine non c'è)."""
        movie = self.current
        image = self._backdrop(movie) if movie is not None else None
        if image is None or image.isNull():
            return None
        return backdrop_tint(image)

    def _send_tint(self) -> None:
        """Dice alla finestra di che colore tingersi: solo mentre la vetrina si vede."""
        tint = self.tint() if self.isVisible() and self.movies else None
        key = tint.rgb() if tint is not None else None
        if key != self._tint_key:
            self._tint_key = key
            self.tint_changed.emit(tint)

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
        self._send_tint()

    def hideEvent(self, event) -> None:  # noqa: N802
        self.timer.stop()
        super().hideEvent(event)
        self._send_tint()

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
        self._place_buttons()
        super().resizeEvent(event)

    def _place_buttons(self) -> None:
        y = self.height() - 70
        self.play_btn.adjustSize()
        self.open_btn.adjustSize()
        self.play_btn.move(self._text_x(), y)
        self.open_btn.move(self._text_x() + self.play_btn.width() + 10, y)

    def _text_x(self) -> int:
        return 40

    def _paint_text(self, p: QPainter, movie: MovieFile, x: int, y: int, tw: int, h: int) -> int:
        """Etichetta, titolo (o logo), dati, qualità, punto raggiunto e trama da `y` in giù;
        restituisce dove finisce."""
        start = y
        p.setPen(c(theme.GOLD))
        p.setFont(theme.display_font(16, bold=False))
        label = "NUOVO NELLA COLLEZIONE" if self.index < max(1, len(self.movies) // 2) else "IN EVIDENZA"
        p.drawText(QRect(x, y, tw, 20), Qt.AlignmentFlag.AlignLeft, label)
        y += 26
        used = paint_title(p, QRect(x, y, int(tw * 0.85), 92), movie.display_title(), self._logo(movie), 42, 26)
        y += used + 10
        p.setFont(theme.display_font(17, bold=False))
        _shadow_text(p, QRect(x, y, tw, 24), Qt.AlignmentFlag.AlignLeft, describe(movie), "#bdb8cc")
        y += 30
        y += self._paint_tags(p, movie, x, y)
        y += self._paint_progress(p, movie, x, y, tw)
        body = QFont("Segoe UI")
        body.setPixelSize(14)
        p.setFont(body)
        overview = movie.match.overview if movie.match else ""
        room = max(1, (h - 96 - 26 - (y - start)) // (p.fontMetrics().lineSpacing() or 1))
        if overview:
            text = _clip(overview, p.fontMetrics(), tw, max(1, min(room, 4)))
            height = p.fontMetrics().boundingRect(QRect(0, 0, tw, 10000), Qt.TextFlag.TextWordWrap, text).height()
            _shadow_text(p, QRect(x, y, tw, height + 4), Qt.TextFlag.TextWordWrap, text, QColor("#e6e2ee"))
            y += height
        return y

    # -------------------------------------------------------------- disegno
    def paintEvent(self, _event) -> None:  # noqa: N802
        """Come la modalità TV: l'immagine di scena sfuma nello sfondo, un alone del colore
        del film dietro al testo, logo o titolo, dati, qualità, punto raggiunto e trama."""
        movie = self.current
        if movie is None:
            return
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
        r = QRectF(self.rect())
        w, h = int(r.width()), int(r.height())
        p.fillRect(r, c(theme.NIGHT.BG))
        area = QRect(int(w * 0.30), 0, w - int(w * 0.30), h)
        # l'immagine di prima resta sotto mentre la nuova compare
        if self._previous is not None and self._fade < 1.0:
            self._paint_image(p, area, self._previous, 1.0)
        self._paint_image(p, area, movie, self._fade)
        left = QLinearGradient(area.left(), 0, area.left() + area.width() * 0.62, 0)
        left.setColorAt(0.0, c(theme.NIGHT.BG, 255))
        left.setColorAt(0.45, c(theme.NIGHT.BG, 205))
        left.setColorAt(1.0, c(theme.NIGHT.BG, 0))
        p.fillRect(area, left)
        bottom = QLinearGradient(0, h * 0.55, 0, h)
        bottom.setColorAt(0.0, c(theme.NIGHT.BG, 0))
        bottom.setColorAt(1.0, c(theme.NIGHT.BG, 255))
        p.fillRect(r, bottom)
        top = QLinearGradient(0, 0, 0, 40)
        top.setColorAt(0.0, c(theme.NIGHT.BG, 200))
        top.setColorAt(1.0, c(theme.NIGHT.BG, 0))
        p.fillRect(QRectF(0, 0, w, 40), top)
        # l'alone del colore del film (anche lui in dissolvenza)
        if self._previous is not None and self._fade < 1.0:
            self._paint_glow(p, self._previous, 1.0 - self._fade, w, h)
        self._paint_glow(p, movie, self._fade if self._previous is not None else 1.0, w, h)

        p.setOpacity(0.35 + 0.65 * self._fade)
        x, tw = self._text_x(), int(w * 0.44)
        # il blocco di testo si appoggia sopra i pulsanti (niente vuoto in mezzo): prima si misura
        key = (id(movie), w, h, self._logo(movie) is not None)   # il logo arriva dopo: cambia altezza
        if key not in self._block_h:
            scratch = QImage(w, h, QImage.Format.Format_ARGB32_Premultiplied)
            mp = QPainter(scratch)
            self._block_h[key] = self._paint_text(mp, movie, x, 0, tw, h)
            mp.end()
        top = max(26, h - 96 - self._block_h[key])
        self._paint_text(p, movie, x, top, tw, h)
        p.setOpacity(1.0)

        # pallini: quale titolo della vetrina si sta guardando
        self._dots = []
        n = len(self.movies)
        if n > 1:
            dx = w - 40 - n * 18
            dy = h - 34
            for i in range(n):
                active = i == self.index
                dot = QRect(dx + i * 18, dy, 22 if active else 8, 8)
                if active:
                    dx += 14
                p.setPen(Qt.PenStyle.NoPen)
                p.setBrush(c(theme.GOLD) if active else c("#ffffff", 90))
                p.drawRoundedRect(QRectF(dot), 4, 4)
                self._dots.append((dot, i))
        p.end()
        self._update_buttons(movie)

    def _paint_glow(self, p: QPainter, movie: MovieFile, opacity: float, w: int, h: int) -> None:
        image = self._backdrop(movie)
        if image is None or image.isNull() or opacity <= 0:
            return
        tint = backdrop_tint(image)
        glow = QRadialGradient(QPointF(w * 0.14, h * 0.3), h * 1.1)
        glow.setColorAt(0.0, QColor(tint.red(), tint.green(), tint.blue(), 115))
        glow.setColorAt(0.6, QColor(tint.red(), tint.green(), tint.blue(), 40))
        glow.setColorAt(1.0, QColor(tint.red(), tint.green(), tint.blue(), 0))
        p.setOpacity(opacity)
        p.fillRect(self.rect(), glow)
        p.setOpacity(1.0)

    def _paint_tags(self, p: QPainter, movie: MovieFile, x: int, y: int) -> int:
        """Le etichette della qualità, come in modalità TV; ritorna l'altezza usata."""
        tags = quality_tags(movie)
        if not tags:
            return 0
        font = QFont("Segoe UI")
        font.setPixelSize(12)
        font.setBold(True)
        p.setFont(font)
        fm = p.fontMetrics()
        th = fm.height() + 8
        for i, tag in enumerate(tags):
            tw = fm.horizontalAdvance(tag) + 18
            rect = QRectF(x, y, tw, th)
            path = QPainterPath()
            path.addRoundedRect(rect, 6, 6)
            gold = i == 0
            p.fillPath(path, c(theme.GOLD, 230) if gold else QColor(0, 0, 0, 150))
            p.setPen(c(theme.GOLD if gold else "#ffffff", 220 if gold else 90))
            p.drawPath(path)
            p.setPen(c("#17120a") if gold else c(theme.NIGHT.TEXT))
            p.drawText(rect, Qt.AlignmentFlag.AlignCenter, tag)
            x += tw + 8
        return th + 12

    def _paint_progress(self, p: QPainter, movie: MovieFile, x: int, y: int, width: int) -> int:
        """«Arrivato a 45:12» con la barretta, oppure «✓ Già visto»."""
        done = None if movie.series_rep else self.progress(movie)
        if not self.watched(movie) and not (done is not None and 0 < done < 1):
            return 0
        p.setFont(theme.display_font(15, bold=False))
        line_h = p.fontMetrics().height()
        if self.watched(movie):
            _shadow_text(p, QRect(x, y, width, line_h), Qt.AlignmentFlag.AlignLeft, "✓  GIÀ VISTO", c(theme.GOLD))
            return line_h + 8
        bar_w = int(width * 0.4)
        by = y + (line_h - 5) // 2
        p.fillRect(QRect(x, by, bar_w, 5), QColor(255, 255, 255, 50))
        p.fillRect(QRect(x, by, int(bar_w * done), 5), c(theme.RED))
        resume = self.resume(movie)
        text = f"Arrivato a {_hms(resume)}" if resume else f"Visto al {int(done * 100)}%"
        _shadow_text(p, QRect(x + bar_w + 12, y, width - bar_w - 12, line_h), Qt.AlignmentFlag.AlignLeft,
                     text, "#d8d3e2")
        return line_h + 10

    def _update_buttons(self, movie: MovieFile) -> None:
        resume = 0 if movie.series_rep else self.resume(movie)
        text = "Episodi" if movie.series_rep else (f"Riprendi da {_hms(resume)}" if resume else "Guarda")
        if self.play_btn.text().strip() != text:
            spaced(self.play_btn, text)
            self.play_btn.adjustSize()
            self._place_buttons()

    def _paint_image(self, p: QPainter, area: QRect, movie: MovieFile, opacity: float) -> None:
        image = self._backdrop(movie)
        if image is None or image.isNull():
            return
        p.setOpacity(opacity)
        paint_cover(p, area, image, anchor_y=0.25)
        p.setOpacity(1.0)
