"""Modalità TV: la collezione a schermo intero, da usare da lontano con le frecce.

In alto l'immagine di scena del titolo scelto con trama e dati; sotto, le righe della
Home. ← → scorrono la riga, ↑ ↓ cambiano riga, Invio guarda, Esc esce."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Callable

from PySide6.QtCore import QEvent, QObject, QRect, QRectF, Qt, Signal
from PySide6.QtGui import QColor, QFont, QLinearGradient, QPainter, QPainterPath, QPen, QPixmap
from PySide6.QtWidgets import QWidget

from ..organizer import MovieFile
from . import theme
from .helpers import BACKDROP_SIZE
from .theme import c
from .tonight import describe
from .widgets import paint_cover


@dataclass
class TvRow:
    title: str
    movies: list[MovieFile]


def tv_rows(movies: list[MovieFile], sections) -> list[TvRow]:
    """Le righe della Home (build_sections) con i titoli al posto degli indici."""
    return [TvRow(s.title, [movies[i] for i in s.rows]) for s in sections if s.rows]


class TvView(QWidget):
    activated = Signal(object)  # MovieFile: Invio o doppio clic
    closed = Signal()           # Esc

    def __init__(self, rows: list[TvRow], poster: Callable[[MovieFile], QPixmap | None],
                 request_image: Callable[[str, str], None], parent: QWidget):
        super().__init__(parent)
        self.rows = rows
        self._poster = poster
        self._request = request_image
        self._images: dict[str, QPixmap] = {}
        self.row = 0
        self.cols = [0] * len(rows)
        self._hits: list[tuple[QRect, int, int]] = []
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self.setMouseTracking(True)
        self.setAttribute(Qt.WidgetAttribute.WA_OpaquePaintEvent)
        parent.installEventFilter(self)
        self.setGeometry(parent.rect())
        self._want_backdrop()

    # ----------------------------------------------------------- stato
    @property
    def current(self) -> MovieFile | None:
        if not self.rows:
            return None
        row = self.rows[self.row]
        return row.movies[min(self.cols[self.row], len(row.movies) - 1)] if row.movies else None

    def move(self, d_row: int = 0, d_col: int = 0) -> None:
        if not self.rows:
            return
        if d_row:
            self.row = max(0, min(len(self.rows) - 1, self.row + d_row))
        if d_col:
            n = len(self.rows[self.row].movies)
            self.cols[self.row] = max(0, min(n - 1, self.cols[self.row] + d_col))
        self._want_backdrop()
        self.update()

    def image_loaded(self, key: str, pixmap: QPixmap) -> None:
        self._images[key] = pixmap
        self.update()

    def _want_backdrop(self) -> None:
        m = self.current
        path = m.match.backdrop_path if m is not None and m.match else None
        if path and f"{BACKDROP_SIZE}{path}" not in self._images:
            self._request(path, BACKDROP_SIZE)

    # ---------------------------------------------------------- eventi
    def eventFilter(self, obj: QObject, event: QEvent) -> bool:  # noqa: N802
        if obj is self.parent() and event.type() == QEvent.Type.Resize:
            self.setGeometry(self.parent().rect())
        return False

    def keyPressEvent(self, event) -> None:  # noqa: N802
        key = event.key()
        moves = {Qt.Key.Key_Left: (0, -1), Qt.Key.Key_Right: (0, 1), Qt.Key.Key_Up: (-1, 0), Qt.Key.Key_Down: (1, 0)}
        if key in moves:
            self.move(*moves[key])
        elif key in (Qt.Key.Key_Return, Qt.Key.Key_Enter, Qt.Key.Key_Space):
            if self.current is not None:
                self.activated.emit(self.current)
        elif key in (Qt.Key.Key_Escape, Qt.Key.Key_Backspace, Qt.Key.Key_F11):
            self.closed.emit()
        elif key == Qt.Key.Key_Home:
            self.move(d_col=-10_000)
        elif key == Qt.Key.Key_End:
            self.move(d_col=10_000)
        else:
            super().keyPressEvent(event)

    def _hit(self, pos) -> tuple[int, int] | None:
        for rect, r, col in self._hits:
            if rect.contains(pos):
                return r, col
        return None

    def mousePressEvent(self, event) -> None:  # noqa: N802
        hit = self._hit(event.position().toPoint())
        if hit:
            self.row, self.cols[hit[0]] = hit
            self._want_backdrop()
            self.update()

    def mouseDoubleClickEvent(self, event) -> None:  # noqa: N802
        if self._hit(event.position().toPoint()) and self.current is not None:
            self.activated.emit(self.current)

    def wheelEvent(self, event) -> None:  # noqa: N802
        delta = event.angleDelta()
        if abs(delta.x()) > abs(delta.y()):
            self.move(d_col=-1 if delta.x() > 0 else 1)
        elif delta.y():
            self.move(d_row=-1 if delta.y() > 0 else 1)

    # ---------------------------------------------------------- disegno
    def paintEvent(self, _event) -> None:  # noqa: N802
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
        w, h = self.width(), self.height()
        p.fillRect(self.rect(), c(theme.BG))
        self._hits = []
        movie = self.current
        if movie is None:
            p.setPen(c(theme.MUTED))
            p.setFont(theme.display_font(28))
            p.drawText(self.rect(), Qt.AlignmentFlag.AlignCenter, "Nessun titolo da mostrare  ·  Esc per uscire")
            return
        self._paint_hero(p, movie, w, h)
        self._paint_rows(p, w, h)

    def _paint_hero(self, p: QPainter, movie: MovieFile, w: int, h: int) -> None:
        hero = QRect(0, 0, w, int(h * 0.62))
        path = movie.match.backdrop_path if movie.match else None
        image = self._images.get(f"{BACKDROP_SIZE}{path}") if path else None
        if image is not None:
            # l'immagine occupa i due terzi di destra e sfuma a sinistra e in basso
            area = QRect(int(w * 0.30), 0, w - int(w * 0.30), hero.height())
            paint_cover(p, area, image, anchor_y=0.25)
            left = QLinearGradient(area.left(), 0, area.left() + area.width() * 0.45, 0)
            left.setColorAt(0.0, c(theme.BG, 255))
            left.setColorAt(1.0, c(theme.BG, 0))
            p.fillRect(area, left)
            bottom = QLinearGradient(0, hero.height() * 0.55, 0, hero.height())
            bottom.setColorAt(0.0, c(theme.BG, 0))
            bottom.setColorAt(1.0, c(theme.BG, 255))
            p.fillRect(hero, bottom)
        x = int(w * 0.05)
        text_w = int(w * 0.42)
        y = int(h * 0.09)
        p.setPen(c(theme.GOLD))
        small = QFont(theme.display_font(max(14, h // 55), bold=False))
        p.setFont(small)
        p.drawText(QRect(x, y, text_w, h // 30), Qt.AlignmentFlag.AlignLeft, self.rows[self.row].title.upper())
        y += h // 26
        title_font = theme.display_font(max(28, h // 15))
        p.setFont(title_font)
        p.setPen(c(theme.TEXT))
        title_rect = QRect(x, y, text_w, h // 6)
        bound = p.boundingRect(title_rect, Qt.TextFlag.TextWordWrap, movie.display_title())
        p.drawText(title_rect, Qt.TextFlag.TextWordWrap, movie.display_title())
        y += min(bound.height(), title_rect.height()) + h // 70
        p.setFont(theme.display_font(max(15, h // 48), bold=False))
        p.setPen(c(theme.MUTED))
        p.drawText(QRect(x, y, text_w, h // 25), Qt.AlignmentFlag.AlignLeft, describe(movie))
        y += h // 22
        plot = (movie.match.overview if movie.match else "") or ""
        if plot:
            body = QFont("Segoe UI")
            body.setPixelSize(max(15, h // 50))
            body.setWeight(QFont.Weight.Normal)
            body.setStretch(QFont.Stretch.Unstretched)
            p.setFont(body)
            p.setPen(QColor("#d8d4e2"))
            plot_rect = QRect(x, y, text_w, int(h * 0.62) - y - h // 18)
            lines = max(1, plot_rect.height() // (p.fontMetrics().lineSpacing() or 1))
            p.drawText(plot_rect, Qt.TextFlag.TextWordWrap, _clip(plot, p.fontMetrics(), text_w, lines))
        p.setPen(c(theme.MUTED))
        p.setFont(small)
        hint = "📺  Invio: episodi" if movie.kind == "episode" else "▶  Invio: guarda"
        p.drawText(QRect(x, int(h * 0.62) - h // 22, w - 2 * x, h // 30), Qt.AlignmentFlag.AlignLeft,
                   f"{hint}     ←  →  ↑  ↓  scegli     Esc  esci")

    def _paint_rows(self, p: QPainter, w: int, h: int) -> None:
        card_h = int(h * 0.27)
        card_w = int(card_h * 2 / 3)
        gap = max(10, card_w // 9)
        title_h = max(26, h // 28)
        x0 = int(w * 0.05)
        y = int(h * 0.64)
        for r in range(self.row, len(self.rows)):
            if y > h:
                break
            row = self.rows[r]
            focused_row = r == self.row
            p.setFont(theme.display_font(max(18, h // 40)))
            p.setPen(c(theme.TEXT if focused_row else theme.MUTED))
            p.drawText(QRect(x0, y, w - 2 * x0, title_h), Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter,
                       f"{row.title}   {len(row.movies)}")
            y += title_h + 8
            col = self.cols[r]
            first = max(0, col - 1)  # la locandina scelta resta la seconda da sinistra
            x = x0
            for i in range(first, len(row.movies)):
                if x > w:
                    break
                rect = QRect(x, y, card_w, card_h)
                self._paint_card(p, row.movies[i], rect, focused_row and i == col)
                self._hits.append((rect, r, i))
                x += card_w + gap
            y += card_h + title_h + 18

    def _paint_card(self, p: QPainter, movie: MovieFile, rect: QRect, focused: bool) -> None:
        if focused:
            grow = rect.width() // 14
            rect = rect.adjusted(-grow, -grow, grow, grow)
        radius = max(8, rect.width() // 18)
        clip = QPainterPath()
        clip.addRoundedRect(QRectF(rect), radius, radius)
        p.save()
        p.setClipPath(clip)
        pm = self._poster(movie)
        if pm is not None and not pm.isNull():
            paint_cover(p, rect, pm, anchor_y=0.5)
        else:
            p.fillRect(rect, c(theme.SURFACE_2))
            p.setPen(c(theme.TEXT))
            p.setFont(theme.display_font(max(14, rect.width() // 10)))
            p.drawText(rect.adjusted(10, 10, -10, -10), Qt.AlignmentFlag.AlignCenter | Qt.TextFlag.TextWordWrap,
                       movie.display_title())
        if not focused:
            p.fillRect(rect, c(theme.BG, 70))
        if movie.kind == "episode":
            badge = QRect(rect.left() + 8, rect.top() + 8, rect.width() // 2, max(18, rect.height() // 14))
            p.fillRect(badge, c("#2f6fd6", 230))
            p.setPen(c("#ffffff"))
            p.setFont(theme.display_font(max(10, badge.height() * 2 // 3)))
            p.drawText(badge, Qt.AlignmentFlag.AlignCenter, "SERIE")
        p.restore()
        if focused:
            p.setPen(QPen(c(theme.GOLD), 4))
            p.setBrush(Qt.BrushStyle.NoBrush)
            p.drawRoundedRect(QRectF(rect).adjusted(-2, -2, 2, 2), radius + 2, radius + 2)


def _clip(text: str, metrics, width: int, lines: int) -> str:
    """Il testo tagliato a `lines` righe, con i puntini."""
    words, out, line = text.split(), [], ""
    for word in words:
        test = f"{line} {word}".strip()
        if metrics.horizontalAdvance(test) <= width:
            line = test
            continue
        out.append(line)
        line = word
        if len(out) == lines:
            break
    else:
        out.append(line)
        return " ".join(out)
    last = out[-1]
    while last and metrics.horizontalAdvance(last + "…") > width:
        last = last.rsplit(" ", 1)[0] if " " in last else last[:-1]
    out[-1] = last + "…"
    return " ".join(out)
