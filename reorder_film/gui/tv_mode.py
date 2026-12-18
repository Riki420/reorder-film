"""Modalità TV: la collezione a schermo intero, da usare da lontano con le frecce.

In alto la barra di ricerca e filtri, poi l'immagine di scena del titolo scelto con
trama e dati; sotto, le righe della Home (o i risultati dei filtri). ← → scorrono la
riga, ↑ ↓ cambiano riga (dalla prima si sale alla barra), Invio guarda, Esc esce.
Scrivendo si cerca subito."""

from __future__ import annotations

from collections import Counter
from dataclasses import dataclass, field
from typing import Callable

from PySide6.QtCore import QEvent, QObject, QRect, QRectF, Qt, Signal
from PySide6.QtGui import QColor, QFont, QLinearGradient, QPainter, QPainterPath, QPen, QPixmap
from PySide6.QtWidgets import QWidget

from ..organizer import MovieFile, split_part
from . import theme
from .helpers import BACKDROP_SIZE, film_key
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


@dataclass
class TvFilters:
    text: str = ""
    content: str = ""   # "" | film | tv
    genre: str = ""
    period: str = ""    # "" | d1990 | none
    list: str = ""      # nome della lista

    def narrowed(self) -> bool:
        """Oltre a Film/Serie TV c'è qualcosa che restringe (allora si mostrano i risultati)."""
        return bool(self.text.strip() or self.genre or self.period or self.list)


@dataclass
class TvChoices:
    """Le voci dei menu a tendina della barra: [(testo, valore)]."""
    genre: list[tuple[str, str]] = field(default_factory=list)
    period: list[tuple[str, str]] = field(default_factory=list)
    list: list[tuple[str, str]] = field(default_factory=list)


def result_rows(movies: list[MovieFile], title: str) -> list[TvRow]:
    """I titoli filtrati: una riga con tutti (dalla A alla Z) e, se sono tanti, una
    riga per decennio. Una sola locandina per film o serie."""
    seen: set = set()
    found: list[MovieFile] = []
    for m in sorted(movies, key=lambda m: (not m.series_rep, split_part(m) or 0, m.path.name.lower())):
        if (split_part(m) or 1) > 1 or film_key(m) in seen:
            continue
        seen.add(film_key(m))
        found.append(m)
    if not found:
        return []
    found.sort(key=lambda m: m.display_title().lower())
    rows = [TvRow(title, found)]
    decades = Counter((m.display_year() or 0) // 10 * 10 for m in found)
    if len(found) > 12 and len(decades) > 1:
        for decade in sorted(decades, reverse=True):
            items = sorted((m for m in found if (m.display_year() or 0) // 10 * 10 == decade),
                           key=lambda m: (m.display_year() or 0, m.display_title().lower()))
            rows.append(TvRow(f"Anni {decade}" if decade else "Anno sconosciuto", items))
    return rows


def _choice_label(choices: list[tuple[str, str]], value: str, default: str) -> str:
    for label, v in choices:
        if v == value and value:
            return label.split("  (")[0]
    return default


class TvView(QWidget):
    activated = Signal(object)  # MovieFile: Invio o doppio clic
    closed = Signal()           # Esc

    def __init__(self, rows: list[TvRow] | Callable[[TvFilters], list[TvRow]],
                 poster: Callable[[MovieFile], QPixmap | None],
                 request_image: Callable[[str, str], None], parent: QWidget,
                 filters: TvFilters | None = None, choices: TvChoices | None = None):
        super().__init__(parent)
        self._rows_for = rows if callable(rows) else (lambda _f, r=rows: r)
        self.filters = filters or TvFilters()
        self.choices = choices or TvChoices()
        self._poster = poster
        self._request = request_image
        self._images: dict[str, QPixmap] = {}
        self.rows: list[TvRow] = []
        self.row = 0
        self.cols: list[int] = []
        self.in_bar = False      # la barra in alto ha il fuoco
        self.bar_col = 0
        self.picker: str | None = None  # menu a tendina aperto: genre | period | list
        self.picker_idx = 0
        self._hits: list[tuple[QRect, int, int]] = []
        self._bar_hits: list[tuple[QRect, int]] = []
        self._picker_hits: list[tuple[QRect, int]] = []
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self.setMouseTracking(True)
        self.setAttribute(Qt.WidgetAttribute.WA_OpaquePaintEvent)
        parent.installEventFilter(self)
        self.setGeometry(parent.rect())
        self.refresh()

    # ----------------------------------------------------------- filtri
    def refresh(self) -> None:
        """Ricalcola le righe dopo un cambio di filtri, dalla prima locandina."""
        self.rows = self._rows_for(self.filters)
        self.row = 0
        self.cols = [0] * len(self.rows)
        if not self.rows:
            self.in_bar = True  # niente titoli: resta solo la barra per cambiare i filtri
        self._want_backdrop()
        self.update()

    def bar_items(self) -> list[tuple[str, str, bool]]:
        """(chiave, testo, attiva) di ogni voce della barra."""
        f, ch = self.filters, self.choices
        text = f.text
        searching = self.in_bar and self.bar_col == 0
        search = f"🔍  {text}" + ("▏" if searching else "") if text or searching else "🔍  Cerca"
        return [
            ("search", search, bool(text)),
            ("content:", "Tutti", f.content == ""),
            ("content:film", "🎬  Film", f.content == "film"),
            ("content:tv", "📺  Serie TV", f.content == "tv"),
            ("genre", _choice_label(ch.genre, f.genre, "Genere") + "  ▾", bool(f.genre)),
            ("period", _choice_label(ch.period, f.period, "Anni") + "  ▾", bool(f.period)),
            ("list", _choice_label(ch.list, f.list, "Liste") + "  ▾", bool(f.list)),
            ("reset", "✕  Azzera", False),
        ]

    def set_filter(self, **changes) -> None:
        for k, v in changes.items():
            setattr(self.filters, k, v)
        self.refresh()

    def _bar_activate(self) -> None:
        key = self.bar_items()[self.bar_col][0]
        if key == "search":
            if self.rows:
                self.in_bar = False  # Invio dopo aver scritto: ai risultati
                self.update()
        elif key.startswith("content:"):
            self.set_filter(content=key.split(":", 1)[1])
        elif key == "reset":
            self.filters = TvFilters()
            self.refresh()
        else:
            options = getattr(self.choices, key)
            if options:
                self.picker = key
                current = getattr(self.filters, key)
                self.picker_idx = next((i for i, (_l, v) in enumerate(options) if v == current), 0)
                self.update()

    def _picker_choose(self) -> None:
        key, self.picker = self.picker, None
        label, value = getattr(self.choices, key)[self.picker_idx]
        self.set_filter(**{key: value})
        if self.rows:
            self.in_bar = False  # scelto il filtro, si va ai titoli

    def _type(self, text: str) -> None:
        self.in_bar, self.bar_col = True, 0
        self.set_filter(text=self.filters.text + text)

    # ----------------------------------------------------------- stato
    @property
    def current(self) -> MovieFile | None:
        if not self.rows:
            return None
        row = self.rows[self.row]
        return row.movies[min(self.cols[self.row], len(row.movies) - 1)] if row.movies else None

    def move(self, d_row: int = 0, d_col: int = 0) -> None:
        if self.in_bar:
            if d_col:
                self.bar_col = max(0, min(len(self.bar_items()) - 1, self.bar_col + d_col))
            if d_row > 0 and self.rows:
                self.in_bar = False
            self.update()
            return
        if not self.rows:
            return
        if d_row < 0 and self.row == 0:
            self.in_bar = True
            self.update()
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
        enter = key in (Qt.Key.Key_Return, Qt.Key.Key_Enter)
        if self.picker is not None:  # menu a tendina aperto
            n = len(getattr(self.choices, self.picker))
            if key in (Qt.Key.Key_Up, Qt.Key.Key_Down):
                self.picker_idx = max(0, min(n - 1, self.picker_idx + (1 if key == Qt.Key.Key_Down else -1)))
            elif key in (Qt.Key.Key_PageUp, Qt.Key.Key_PageDown):
                self.picker_idx = max(0, min(n - 1, self.picker_idx + (8 if key == Qt.Key.Key_PageDown else -8)))
            elif enter or key == Qt.Key.Key_Space:
                self._picker_choose()
            elif key in (Qt.Key.Key_Escape, Qt.Key.Key_Backspace, Qt.Key.Key_Left, Qt.Key.Key_Right):
                self.picker = None
            self.update()
            return
        typing = self.in_bar and self.bar_col == 0
        text = event.text()
        printable = bool(text) and text.isprintable() and not (event.modifiers() & (
            Qt.KeyboardModifier.ControlModifier | Qt.KeyboardModifier.AltModifier))
        moves = {Qt.Key.Key_Left: (0, -1), Qt.Key.Key_Right: (0, 1), Qt.Key.Key_Up: (-1, 0), Qt.Key.Key_Down: (1, 0)}
        if key in moves:
            self.move(*moves[key])
        elif key == Qt.Key.Key_Backspace and self.filters.text:
            self.set_filter(text=self.filters.text[:-1])
        elif key == Qt.Key.Key_Escape and self.filters.text:
            self.set_filter(text="")  # Esc prima cancella la ricerca, poi esce
        elif key == Qt.Key.Key_Backspace and typing:
            pass  # cancellando la ricerca non si esce per sbaglio
        elif key in (Qt.Key.Key_Escape, Qt.Key.Key_Backspace, Qt.Key.Key_F11):
            self.closed.emit()
        elif self.in_bar and (enter or (key == Qt.Key.Key_Space and not typing)):
            self._bar_activate()
        elif printable and (key != Qt.Key.Key_Space or typing):
            self._type(text)  # basta scrivere per cercare
        elif enter or key == Qt.Key.Key_Space:
            if self.current is not None:
                self.activated.emit(self.current)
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
        pos = event.position().toPoint()
        if self.picker is not None:
            for rect, i in self._picker_hits:
                if rect.contains(pos):
                    self.picker_idx = i
                    self._picker_choose()
                    return
            self.picker = None
            self.update()
            return
        for rect, i in self._bar_hits:
            if rect.contains(pos):
                self.in_bar, self.bar_col = True, i
                self._bar_activate()
                self.update()
                return
        hit = self._hit(pos)
        if hit:
            self.in_bar = False
            self.row, self.cols[hit[0]] = hit
            self._want_backdrop()
            self.update()

    def mouseDoubleClickEvent(self, event) -> None:  # noqa: N802
        if self._hit(event.position().toPoint()) and self.current is not None:
            self.activated.emit(self.current)

    def wheelEvent(self, event) -> None:  # noqa: N802
        delta = event.angleDelta()
        if self.picker is not None:
            n = len(getattr(self.choices, self.picker))
            self.picker_idx = max(0, min(n - 1, self.picker_idx + (-1 if delta.y() > 0 else 1)))
            self.update()
            return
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
            msg = ("Nessun titolo con questi filtri  ·  ✕ Azzera o Esc" if self.filters.narrowed()
                   or self.filters.content else "Nessun titolo da mostrare  ·  Esc per uscire")
            p.drawText(self.rect(), Qt.AlignmentFlag.AlignCenter, msg)
        else:
            self._paint_hero(p, movie, w, h)
            self._paint_rows(p, w, h)
        self._paint_bar(p, w, h)
        if self.picker is not None:
            self._paint_picker(p, w, h)

    def _paint_bar(self, p: QPainter, w: int, h: int) -> None:
        """La barra in alto: ricerca, Tutti/Film/Serie TV, genere, anni, liste."""
        self._bar_hits = []
        font = theme.display_font(max(13, h // 62), bold=False)
        p.setFont(font)
        fm = p.fontMetrics()
        chip_h = max(30, h // 26)
        pad = chip_h // 2
        x, y = int(w * 0.05), max(12, h // 45)
        for i, (key, label, active) in enumerate(self.bar_items()):
            width = fm.horizontalAdvance(label) + 2 * pad
            if key == "search":
                width = max(width, int(w * 0.18))
            rect = QRect(x, y, width, chip_h)
            focused = self.in_bar and i == self.bar_col
            path = QPainterPath()
            path.addRoundedRect(QRectF(rect), chip_h / 2, chip_h / 2)
            if active:
                p.fillPath(path, c(theme.GOLD, 230))
            else:
                p.fillPath(path, c(theme.SURFACE_2, 200))
            if focused:
                p.setPen(QPen(c(theme.TEXT), 3))
                p.drawPath(path)
            p.setPen(c(theme.BG if active else (theme.TEXT if focused else theme.MUTED)))
            align = Qt.AlignmentFlag.AlignVCenter | (Qt.AlignmentFlag.AlignLeft if key == "search"
                                                     else Qt.AlignmentFlag.AlignHCenter)
            p.drawText(rect.adjusted(pad, 0, -pad, 0) if key == "search" else rect, align, label)
            self._bar_hits.append((rect, i))
            x += width + max(8, chip_h // 3)
            if key in ("search", "content:tv"):
                x += chip_h // 2  # un po' di stacco fra i gruppi

    def _paint_picker(self, p: QPainter, w: int, h: int) -> None:
        """Il menu a tendina aperto, al centro, con la voce scelta in oro."""
        self._picker_hits = []
        options = getattr(self.choices, self.picker)
        p.fillRect(self.rect(), c(theme.BG, 170))
        p.setFont(theme.display_font(max(16, h // 45), bold=False))
        fm = p.fontMetrics()
        line = int(fm.height() * 1.9)
        visible = max(3, min(len(options), int(h * 0.7) // line))
        first = max(0, min(self.picker_idx - visible // 2, len(options) - visible))
        width = max(int(w * 0.28), max(fm.horizontalAdvance(lb) for lb, _v in options) + 80)
        height = visible * line + 70
        box = QRect((w - width) // 2, (h - height) // 2, width, height)
        path = QPainterPath()
        path.addRoundedRect(QRectF(box), 18, 18)
        p.fillPath(path, c(theme.SURFACE))
        p.setPen(QPen(c(theme.BORDER), 1))
        p.drawPath(path)
        title = {"genre": "Genere", "period": "Anni", "list": "Liste"}[self.picker]
        p.setPen(c(theme.GOLD))
        p.drawText(QRect(box.left() + 30, box.top() + 14, width - 60, 40), Qt.AlignmentFlag.AlignVCenter,
                   title.upper())
        y = box.top() + 58
        for i in range(first, min(len(options), first + visible)):
            rect = QRect(box.left() + 14, y, width - 28, line - 6)
            selected = i == self.picker_idx
            current = options[i][1] == getattr(self.filters, self.picker)
            if selected:
                sel = QPainterPath()
                sel.addRoundedRect(QRectF(rect), 10, 10)
                p.fillPath(sel, c(theme.SURFACE_3))
            p.setPen(c(theme.GOLD if selected else theme.TEXT))
            p.drawText(rect.adjusted(16, 0, -16, 0), Qt.AlignmentFlag.AlignVCenter,
                       ("✓  " if current else "    ") + options[i][0])
            self._picker_hits.append((rect, i))
            y += line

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
        y = int(h * 0.11)  # sopra c'è la barra dei filtri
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
                   f"{hint}     ←  →  ↑  ↓  scegli     scrivi per cercare     ↑ dalla prima riga: filtri"
                   f"     Esc  esci")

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
            focused_row = r == self.row and not self.in_bar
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
