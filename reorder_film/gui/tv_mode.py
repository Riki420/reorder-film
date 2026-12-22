"""Modalità TV: la collezione a schermo intero, da usare da lontano con le frecce.

In alto la barra di ricerca e filtri, poi l'immagine di scena del titolo scelto con
trama e dati; sotto, le righe della Home (o i risultati dei filtri). ← → scorrono la
riga, ↑ ↓ cambiano riga (dalla prima si sale alla barra), Invio guarda, Esc esce.
Scrivendo si cerca subito."""

from __future__ import annotations

import random
import time
from collections import Counter
from dataclasses import dataclass, field
from typing import Callable

from PySide6.QtCore import QEvent, QObject, QPointF, QRect, QRectF, Qt, QTimer, Signal
from PySide6.QtGui import (QColor, QFont, QLinearGradient, QPainter, QPainterPath, QPen,
                           QPixmap, QRadialGradient)
from PySide6.QtWidgets import QWidget

from ..organizer import MovieFile, saga_folder_name, split_part
from . import theme
from .helpers import BACKDROP_SIZE, film_key
from .theme import c
from .tonight import describe
from .title_art import LOGO_SIZE, paint_title
from .widgets import paint_cover, rank_path


@dataclass
class TvRow:
    title: str
    movies: list[MovieFile]
    ranked: bool = False   # «I più votati»: i grandi numeri della classifica accanto alle locandine


def tv_rows(movies: list[MovieFile], sections) -> list[TvRow]:
    """Le righe della Home (build_sections) con i titoli al posto degli indici."""
    return [TvRow(s.title, [movies[i] for i in s.rows], getattr(s, "ranked", False)) for s in sections if s.rows]


@dataclass
class TvFilters:
    text: str = ""
    content: str = ""   # "" | film | short | tv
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
    shorts: bool = False   # c'è almeno un corto: la barra mostra anche «Corti»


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


@dataclass
class TvHooks:
    """Quello che la modalità TV chiede alla finestra: Preferiti, visti, punto raggiunto, saga."""
    is_favorite: Callable[[MovieFile], bool] = lambda _m: False
    toggle_favorite: Callable[[MovieFile], None] = lambda _m: None
    is_watched: Callable[[MovieFile], bool] = lambda _m: False
    toggle_watched: Callable[[MovieFile], None] = lambda _m: None
    progress: Callable[[MovieFile], float | None] = lambda _m: None
    resume_ms: Callable[[MovieFile], int] = lambda _m: 0
    open_saga: Callable[[MovieFile], None] = lambda _m: None


def _hms(ms: int) -> str:
    s = max(0, ms // 1000)
    return f"{s // 3600}:{s // 60 % 60:02d}:{s % 60:02d}" if s >= 3600 else f"{s // 60}:{s % 60:02d}"


_tints: dict[int, QColor] = {}


def backdrop_tint(pm: QPixmap) -> QColor:
    """Il colore che domina l'immagine di scena (i pixel più vivi contano di più), scurito
    quanto basta per fare da sfondo al testo."""
    key = pm.cacheKey()
    if key not in _tints:
        small = pm.toImage().scaled(24, 14, Qt.AspectRatioMode.IgnoreAspectRatio,
                                    Qt.TransformationMode.SmoothTransformation)
        r = g = b = total = 0.0
        for y in range(small.height()):
            for x in range(small.width()):
                col = small.pixelColor(x, y)
                weight = 0.05 + col.saturationF() * col.valueF()
                r, g, b = r + col.redF() * weight, g + col.greenF() * weight, b + col.blueF() * weight
                total += weight
        col = QColor.fromRgbF(r / total, g / total, b / total) if total else QColor(theme.NIGHT.BG)
        hue = col.hsvHueF() if col.hsvHueF() >= 0 else 0.0
        _tints[key] = QColor.fromHsvF(hue, min(0.8, col.hsvSaturationF() * 1.4), 0.42)
    return _tints[key]


SLIDE_RATE = 14.0   # quanto in fretta righe e locandine raggiungono il posto nuovo (circa 0,2 s)
GROW_S = 0.18       # la locandina scelta si ingrandisce (e la precedente torna piccola) in 0,18 s


def _ease(t: float) -> float:
    t = max(0.0, min(1.0, t))
    return 1 - (1 - t) ** 3


SAGA_POSTER = "w342"
FADE_S = 0.45   # le immagini di scena sfumano l'una nell'altra
TV_TEXT = 1.12  # caratteri della modalità TV rispetto alla prima versione
SAVER_IDLE_MS = 5 * 60 * 1000   # salvaschermo dopo 5 minuti senza toccare niente
SAVER_SLIDE_S = 12.0            # ogni immagine resta 12 secondi…
SAVER_FADE_S = 1.6              # …e sfuma nella prossima


def _shadow_text(p: QPainter, rect: QRect, flags, text: str, color, blur: int = 2) -> None:
    """Testo con un'ombra scura sotto: si legge anche sopra un'immagine accesa."""
    pen = p.pen()
    p.setPen(QColor(0, 0, 0, 190))
    for dx, dy in ((blur, blur), (0, blur), (blur, 0), (-1, blur)):
        p.drawText(rect.translated(dx, dy), flags, text)
    p.setPen(color if isinstance(color, QColor) else c(color))
    p.drawText(rect, flags, text)
    p.setPen(pen)


def quality_tags(movie: MovieFile) -> list[str]:
    """Le etichette sotto il titolo: qualità, HDR, audio e sottotitoli italiani."""
    v = movie.video
    if v is None:
        return []
    tags = []
    if v.quality:
        tags.append(v.quality)
    if v.hdr:
        tags.append("HDR")
    known = [a for a in dict.fromkeys(v.audio) if a]
    if known:
        tags.append("Audio " + " · ".join(known[:3]))
    if "ITA" in [s for s in v.subs if s]:
        tags.append("Sottotitoli ITA")
    return tags


class TvView(QWidget):
    activated = Signal(object)  # MovieFile: «Guarda» nella scheda
    trailer = Signal(object)    # MovieFile: «Trailer» nella scheda
    closed = Signal()           # Esc

    def __init__(self, rows: list[TvRow] | Callable[[TvFilters], list[TvRow]],
                 poster: Callable[[MovieFile], QPixmap | None],
                 request_image: Callable[[str, str], None], parent: QWidget,
                 filters: TvFilters | None = None, choices: TvChoices | None = None, text_scale: float = 1.0,
                 hooks: TvHooks | None = None):
        super().__init__(parent)
        if theme.MODE == "chiaro":                 # la TV resta al buio anche col tema chiaro
            self.setStyleSheet(theme.night_stylesheet())
        self.hooks = hooks or TvHooks()
        # la saga a tutto schermo (dal pulsante «La saga» della scheda)
        self.saga: dict | None = None
        self.saga_entries: list = []
        self.saga_idx = 0
        self._saga_hits: list[tuple[QRect, int]] = []
        self.wanted: set[str] = set()  # immagini chieste dalla TV oltre a sfondi e loghi (locandine della saga)
        # dissolvenza fra un'immagine di scena e l'altra
        self._shown_key: str | None = None
        self._prev_key: str | None = None
        self._fade_t0 = 0.0
        self._fade_timer = QTimer(self, interval=16, timeout=self.update)
        self._clock = QTimer(self, interval=20_000, timeout=self.update)  # l'orologio in alto
        self._clock.start()
        # righe e locandine che scivolano invece di saltare
        self._hpos: dict[int, float] = {}   # per riga: la prima locandina mostrata (anche a metà)
        self._vpos = 0.0                    # la prima riga mostrata (anche a metà)
        self._focus_prev: tuple[int, int] | None = None
        self._focus_now: tuple[int, int] | None = None
        self._focus_t0 = 0.0
        self._anim_last = time.monotonic()
        self._anim = QTimer(self, interval=16, timeout=self._animate)
        # caratteri un po' più grandi di prima, per leggere dal divano; × la scelta nelle Impostazioni
        self.scale = TV_TEXT * text_scale
        self._from_random = False
        self._asked_logos: set[str] = set()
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
        self.detail: MovieFile | None = None  # la scheda grande aperta con Invio
        self.detail_btn = 0
        self._detail_hits: list[tuple[QRect, int]] = []
        self._hits: list[tuple[QRect, int, int]] = []
        self._bar_hits: list[tuple[QRect, int]] = []
        self._picker_hits: list[tuple[QRect, int]] = []
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self.setMouseTracking(True)
        self.setAttribute(Qt.WidgetAttribute.WA_OpaquePaintEvent)
        parent.installEventFilter(self)
        self.setGeometry(parent.rect())
        # salvaschermo: dopo qualche minuto senza toccare niente scorrono le immagini di scena
        self.saver = False
        self._saver_movies: list[MovieFile] = []
        self._saver_index = 0
        self._saver_start = 0.0
        self._idle = QTimer(self, singleShot=True, interval=SAVER_IDLE_MS, timeout=self.start_saver)
        self._saver_tick = QTimer(self, interval=40, timeout=self._saver_step)
        self._idle.start()
        self.refresh()

    # ----------------------------------------------------------- filtri
    def refresh(self) -> None:
        """Ricalcola le righe dopo un cambio di filtri, dalla prima locandina."""
        self.rows = self._rows_for(self.filters)
        self.row = 0
        self.cols = [0] * len(self.rows)
        self._hpos, self._vpos = {}, 0.0  # righe nuove: niente scivolate dai posti di prima
        self._focus_prev = self._focus_now = None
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
            *([("content:short", "🎞  Corti", f.content == "short")] if ch.shorts or f.content == "short" else []),
            ("content:tv", "📺  Serie TV", f.content == "tv"),
            ("random", "🎲  A caso", False),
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
        elif key == "random":
            self.open_random()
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

    def _fs(self, minimum: int, div: int, h: int) -> int:
        """Dimensione di un carattere: cresce con lo schermo e con la scelta nelle Impostazioni."""
        return int(max(minimum, h / div) * self.scale)

    def _paint_tags(self, p: QPainter, movie: MovieFile, x: int, y: int, h: int) -> int:
        """Le etichette della qualità; ritorna l'altezza usata (0 se non ce ne sono)."""
        tags = quality_tags(movie)
        if not tags:
            return 0
        font = QFont("Segoe UI")
        font.setPixelSize(self._fs(12, 62, h))
        font.setBold(True)
        p.setFont(font)
        fm = p.fontMetrics()
        th = fm.height() + 10
        for i, tag in enumerate(tags):
            tw = fm.horizontalAdvance(tag) + 20
            rect = QRect(x, y, tw, th)
            path = QPainterPath()
            path.addRoundedRect(QRectF(rect), 6, 6)
            gold = i == 0
            p.fillPath(path, c(theme.GOLD, 230) if gold else QColor(0, 0, 0, 150))
            p.setPen(QPen(c(theme.GOLD if gold else "#ffffff", 220 if gold else 90), 1.2))
            p.drawPath(path)
            p.setPen(c("#17120a") if gold else c(theme.NIGHT.TEXT))
            p.drawText(rect, Qt.AlignmentFlag.AlignCenter, tag)
            x += tw + 8
        return th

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
        self._start_anim()
        self.update()

    def _animate(self) -> None:
        """Un passo dell'animazione: righe e colonne si avvicinano al loro posto."""
        now = time.monotonic()
        k = min(1.0, (now - self._anim_last) * SLIDE_RATE)
        self._anim_last = now
        moving = False
        target_v = float(self.row)
        if abs(self._vpos - target_v) > 0.002:
            self._vpos += (target_v - self._vpos) * k
            moving = True
        else:
            self._vpos = target_v
        for r, pos in list(self._hpos.items()):
            target = float(max(0, self.cols[r] - 1)) if r < len(self.cols) else 0.0
            if abs(pos - target) > 0.002:
                self._hpos[r] = pos + (target - pos) * k
                moving = True
            else:
                self._hpos[r] = target
        if now - self._focus_t0 < GROW_S:
            moving = True
        if not moving:
            self._anim.stop()
        self.update()

    def _start_anim(self) -> None:
        now = (self.row, self.cols[self.row]) if self.rows else None
        if now != self._focus_now:
            self._focus_prev, self._focus_now = self._focus_now, now
            self._focus_t0 = time.monotonic()
        if not self._anim.isActive():
            self._anim_last = time.monotonic()
            self._anim.start()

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

    # ------------------------------------------------------ scheda grande
    def open_detail(self, movie: MovieFile | None = None) -> None:
        movie = movie or self.current
        if movie is None:
            return
        self.detail = movie
        self.detail_btn = 0
        path = movie.match.backdrop_path if movie.match else None
        if path and f"{BACKDROP_SIZE}{path}" not in self._images:
            self._request(path, BACKDROP_SIZE)
        self.update()

    def close_detail(self) -> None:
        self.detail = None
        self._from_random = False
        self.update()

    def open_random(self) -> None:
        """«A caso»: la scheda di un titolo pescato fra quelli mostrati (con i filtri scelti)."""
        seen, pool = set(), []
        for row in self.rows:
            for m in row.movies:
                if id(m) not in seen:
                    seen.add(id(m))
                    pool.append(m)
        if self.detail is not None and len(pool) > 1:
            pool = [m for m in pool if m is not self.detail]
        if not pool:
            return
        self.in_bar = False
        self.open_detail(random.choice(pool))
        self._from_random = True

    def detail_buttons(self) -> list[tuple[str, str]]:
        m = self.detail
        if m is None:
            return []
        resume = 0 if m.series_rep else self.hooks.resume_ms(m)
        play = "Stagioni ed episodi" if m.series_rep else (f"▶  Riprendi da {_hms(resume)}" if resume else "▶  Guarda")
        out = [("play", play)]
        if self._from_random:
            out.append(("random", "🎲  Un altro"))
        out.append(("fav", "♥  Nei Preferiti" if self.hooks.is_favorite(m) else "♡  Preferiti"))
        out.append(("seen", "✓  Visto" if self.hooks.is_watched(m) else "Segna come visto"))
        if m.kind == "film" and m.match and m.match.collection_id:
            out.append(("saga", "La saga"))
        if m.match or m.manual_title:
            out.append(("trailer", "Trailer"))
        out.append(("back", "Indietro"))
        return out

    def _detail_activate(self) -> None:
        key = self.detail_buttons()[self.detail_btn][0]
        movie = self.detail
        if key == "back":
            self.close_detail()
        elif key == "random":
            index = self.detail_btn
            self.open_random()
            self.detail_btn = index  # resta su «Un altro»: Invio di nuovo, un altro ancora
        elif key == "trailer":
            self.trailer.emit(movie)
        elif key == "fav":
            self.hooks.toggle_favorite(movie)
            self.update()
        elif key == "seen":
            self.hooks.toggle_watched(movie)
            self.update()
        elif key == "saga":
            self.hooks.open_saga(movie)
        else:
            self.activated.emit(movie)

    # ------------------------------------------------------------ la saga
    def show_saga(self, info: dict, entries: list) -> None:
        """La saga a tutto schermo: ← → per scegliere, Invio apre la scheda, Esc torna."""
        self.saga, self.saga_entries = info, entries
        self.saga_idx = 0
        if info.get("bd") and f"{BACKDROP_SIZE}{info['bd']}" not in self._images:
            self._request(info["bd"], BACKDROP_SIZE)
        for e in entries:
            if e.movie is None and e.poster and f"{SAGA_POSTER}{e.poster}" not in self._images:
                self.wanted.add(f"{SAGA_POSTER}{e.poster}")
                self._request(e.poster, SAGA_POSTER)
        self.update()

    def close_saga(self) -> None:
        self.saga = None
        self.update()

    def _saga_next(self):
        return next((e for e in self.saga_entries if e.movie is not None and not e.watched), None)

    def saga_items(self) -> list:
        """Le voci da scegliere: prima «Continua la saga» (se c'è un film da vedere), poi i film."""
        nxt = self._saga_next()
        return ([("play", nxt)] if nxt is not None else []) + [("film", e) for e in self.saga_entries]

    def _saga_activate(self) -> None:
        items = self.saga_items()
        if not items:
            return
        kind, entry = items[min(self.saga_idx, len(items) - 1)]
        if entry.movie is None:
            return  # non ce l'hai: niente da aprire
        if kind == "play":
            self.activated.emit(entry.movie)
            return
        self.saga = None
        self.open_detail(entry.movie)

    # ------------------------------------------------------- salvaschermo
    def _woke(self) -> bool:
        """Un tasto o il mouse: si riparte a contare; se c'era il salvaschermo, si chiude
        (e quel tasto non fa altro)."""
        self._idle.start()
        if self.saver:
            self.stop_saver()
            return True
        return False

    def start_saver(self) -> None:
        if self.saver:
            return
        window = self.window()
        if not self.isVisible() or (window is not None and not window.isActiveWindow()):
            self._idle.start()  # c'è il lettore davanti (o l'app è dietro): si riprova più tardi
            return
        seen, pool = set(), []
        for row in self.rows:
            for m in row.movies:
                if id(m) not in seen and m.match and m.match.backdrop_path:
                    seen.add(id(m))
                    pool.append(m)
        if not pool:
            self._idle.start()
            return
        random.shuffle(pool)
        self._saver_movies = pool
        self._saver_index = 0
        self._saver_start = time.monotonic()
        for m in pool[:2]:
            self._want_image(m)
        self.saver = True
        self._saver_tick.start()
        self.update()

    def stop_saver(self) -> None:
        self.saver = False
        self._saver_tick.stop()
        self._idle.start()
        self.update()

    def _logo(self, movie: MovieFile) -> QPixmap | None:
        """Il logo del titolo, se c'è ed è già arrivato (altrimenti lo chiede, una volta)."""
        path = movie.match.logo_path if movie.match else None
        if not path:
            return None
        key = f"{LOGO_SIZE}{path}"
        pm = self._images.get(key)
        if pm is None and key not in self._asked_logos:
            self._asked_logos.add(key)
            self._request(path, LOGO_SIZE)
        return pm

    def _want_image(self, movie: MovieFile) -> None:
        path = movie.match.backdrop_path if movie.match else None
        if path and f"{BACKDROP_SIZE}{path}" not in self._images:
            self._request(path, BACKDROP_SIZE)

    def _saver_step(self) -> None:
        if time.monotonic() - self._saver_start >= SAVER_SLIDE_S:
            self._saver_index = (self._saver_index + 1) % len(self._saver_movies)
            self._saver_start = time.monotonic()
            self._want_image(self._saver_movies[(self._saver_index + 1) % len(self._saver_movies)])
        self.update()

    def _saver_image(self, movie: MovieFile) -> QPixmap | None:
        path = movie.match.backdrop_path if movie.match else None
        return self._images.get(f"{BACKDROP_SIZE}{path}") if path else None

    def _paint_saver(self, p: QPainter, w: int, h: int) -> None:
        """L'immagine si avvicina piano piano; nell'ultimo secondo e mezzo sfuma nella prossima."""
        p.fillRect(self.rect(), QColor(0, 0, 0))
        movies = self._saver_movies
        if not movies:
            return
        t = time.monotonic() - self._saver_start
        cur = movies[self._saver_index]
        nxt = movies[(self._saver_index + 1) % len(movies)]
        fade = max(0.0, (t - (SAVER_SLIDE_S - SAVER_FADE_S)) / SAVER_FADE_S)

        def draw(movie: MovieFile, progress: float, opacity: float) -> None:
            image = self._saver_image(movie)
            if image is None or opacity <= 0:
                return
            zoom = 1.0 + 0.08 * min(1.0, progress)
            rw, rh = int(w * zoom), int(h * zoom)
            area = QRect(-(rw - w) // 2 - int((rw - w) * 0.25 * progress), -(rh - h) // 2, rw, rh)
            p.setOpacity(opacity)
            paint_cover(p, area, image, anchor_y=0.4)
            p.setOpacity(1.0)

        draw(cur, t / SAVER_SLIDE_S, 1.0)
        if fade > 0 and nxt is not cur:
            draw(nxt, 0.0, fade)
        shown = nxt if fade > 0.5 else cur
        shade = QLinearGradient(0, h * 0.6, 0, h)
        shade.setColorAt(0.0, QColor(0, 0, 0, 0))
        shade.setColorAt(1.0, QColor(0, 0, 0, 200))
        p.fillRect(self.rect(), shade)
        p.setFont(theme.display_font(self._fs(26, 22, h)))
        x = int(w * 0.05)
        _shadow_text(p, QRect(x, int(h * 0.82), w - 2 * x, h // 12), Qt.AlignmentFlag.AlignLeft,
                     shown.display_title(), QColor("#f3efe6"))
        p.setFont(theme.display_font(self._fs(13, 60, h), bold=False))
        year = shown.display_year()
        _shadow_text(p, QRect(x, int(h * 0.82) + h // 11, w - 2 * x, h // 26), Qt.AlignmentFlag.AlignLeft,
                     (f"{year}   ·   " if year else "") + "un tasto qualsiasi per tornare", "#bdb8cc")
        self._paint_clock(p, w, h)

    def keyPressEvent(self, event) -> None:  # noqa: N802
        if self._woke():
            return
        key = event.key()
        enter = key in (Qt.Key.Key_Return, Qt.Key.Key_Enter)
        if self.saga is not None:  # la saga a tutto schermo
            n = len(self.saga_items())
            if key in (Qt.Key.Key_Left, Qt.Key.Key_Right, Qt.Key.Key_Up, Qt.Key.Key_Down):
                step = 1 if key in (Qt.Key.Key_Right, Qt.Key.Key_Down) else -1
                self.saga_idx = max(0, min(n - 1, self.saga_idx + step))
                self.update()
            elif enter or key == Qt.Key.Key_Space:
                self._saga_activate()
            elif key in (Qt.Key.Key_Escape, Qt.Key.Key_Backspace):
                self.close_saga()
            elif key == Qt.Key.Key_F11:
                self.closed.emit()
            return
        if self.detail is not None:  # scheda grande aperta
            n = len(self.detail_buttons())
            if key in (Qt.Key.Key_Left, Qt.Key.Key_Right):
                self.detail_btn = max(0, min(n - 1, self.detail_btn + (1 if key == Qt.Key.Key_Right else -1)))
                self.update()
            elif enter or key == Qt.Key.Key_Space:
                self._detail_activate()
            elif key in (Qt.Key.Key_Escape, Qt.Key.Key_Backspace):
                self.close_detail()
            elif key == Qt.Key.Key_F11:
                self.closed.emit()
            return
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
            self.open_detail()  # prima la scheda, da lì si guarda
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

    def mouseMoveEvent(self, event) -> None:  # noqa: N802
        self._woke()
        super().mouseMoveEvent(event)

    def mousePressEvent(self, event) -> None:  # noqa: N802
        if self._woke():
            return
        pos = event.position().toPoint()
        if self.saga is not None:
            for rect, i in self._saga_hits:
                if rect.contains(pos):
                    self.saga_idx = i
                    self._saga_activate()
                    return
            return
        if self.detail is not None:
            for rect, i in self._detail_hits:
                if rect.contains(pos):
                    self.detail_btn = i
                    self._detail_activate()
                    return
            return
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
            self._start_anim()
            self.update()

    def mouseDoubleClickEvent(self, event) -> None:  # noqa: N802
        if self.detail is None and self._hit(event.position().toPoint()) and self.current is not None:
            self.open_detail()

    def wheelEvent(self, event) -> None:  # noqa: N802
        if self._woke() or self.detail is not None:
            if self.saga is not None and event.angleDelta().y():
                n = len(self.saga_items())
                self.saga_idx = max(0, min(n - 1, self.saga_idx + (-1 if event.angleDelta().y() > 0 else 1)))
                self.update()
            return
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
        if self.saver:
            self._paint_saver(p, w, h)
            return
        p.fillRect(self.rect(), c(theme.NIGHT.BG))
        self._hits = []
        if self.saga is not None:
            self._paint_saga(p, w, h)
            return
        if self.detail is not None:
            self._paint_detail(p, self.detail, w, h)
            return
        movie = self.current
        if movie is None:
            p.setPen(c(theme.NIGHT.MUTED))
            p.setFont(theme.display_font(28))
            msg = ("Nessun titolo con questi filtri  ·  ✕ Azzera o Esc" if self.filters.narrowed()
                   or self.filters.content else "Nessun titolo da mostrare  ·  Esc per uscire")
            p.drawText(self.rect(), Qt.AlignmentFlag.AlignCenter, msg)
        else:
            self._paint_hero(p, movie, w, h)
            self._paint_rows(p, w, h)
        self._paint_bar(p, w, h)
        self._paint_clock(p, w, h)
        if self.picker is not None:
            self._paint_picker(p, w, h)

    def _paint_detail(self, p: QPainter, movie: MovieFile, w: int, h: int) -> None:
        """La scheda grande: immagine di scena a tutto schermo, locandina, dati, trama e
        i pulsanti Guarda / Trailer / Indietro da scegliere con le frecce."""
        path = movie.match.backdrop_path if movie.match else None
        image = self._images.get(f"{BACKDROP_SIZE}{path}") if path else None
        if image is not None:
            paint_cover(p, self.rect(), image, anchor_y=0.3)
        # sfumatura più scura dove c'è il testo: si legge anche sopra immagini accese
        left = QLinearGradient(0, 0, w * 0.85, 0)
        left.setColorAt(0.0, c(theme.NIGHT.BG, 252))
        left.setColorAt(0.6, c(theme.NIGHT.BG, 232))
        left.setColorAt(1.0, c(theme.NIGHT.BG, 90))
        p.fillRect(self.rect(), left)
        bottom = QLinearGradient(0, h * 0.55, 0, h)
        bottom.setColorAt(0.0, c(theme.NIGHT.BG, 0))
        bottom.setColorAt(1.0, c(theme.NIGHT.BG, 235))
        p.fillRect(self.rect(), bottom)

        x = int(w * 0.06)
        poster_h = int(h * 0.56)
        poster_w = int(poster_h * 2 / 3)
        top = int(h * 0.16)
        prect = QRect(x, top, poster_w, poster_h)
        clip = QPainterPath()
        clip.addRoundedRect(QRectF(prect), 14, 14)
        p.save()
        p.setClipPath(clip)
        pm = self._poster(movie)
        if pm is not None and not pm.isNull():
            paint_cover(p, prect, pm, anchor_y=0.5)
        else:
            p.fillRect(prect, c(theme.NIGHT.SURFACE_2))
        p.restore()

        tx = prect.right() + int(w * 0.04)
        tw = int(w * 0.48)
        y = top
        p.setPen(c(theme.GOLD))
        p.setFont(QFont(theme.display_font(self._fs(14, 55, h), bold=False)))
        p.drawText(QRect(tx, y, tw, h // 30), Qt.AlignmentFlag.AlignLeft,
                   "SERIE TV" if movie.kind == "episode" else "FILM")
        y += h // 26
        used = paint_title(p, QRect(tx, y, int(tw * 0.9), h // 5), movie.display_title(), self._logo(movie),
                           self._fs(30, 13, h), self._fs(20, 30, h))
        y += used + h // 60
        p.setFont(theme.display_font(self._fs(15, 45, h), bold=False))
        meta_h = p.fontMetrics().height() + 6
        _shadow_text(p, QRect(tx, y, tw, meta_h), Qt.AlignmentFlag.AlignLeft, describe(movie), "#bdb8cc")
        y += meta_h + h // 80
        tags_h = self._paint_tags(p, movie, tx, y, h)
        y += (tags_h + h // 50) if tags_h else h // 60
        y += self._paint_progress(p, movie, tx, y, tw, h)
        plot = (movie.match.overview if movie.match else "") or ""
        if plot:
            body = QFont("Segoe UI")
            body.setPixelSize(self._fs(15, 46, h))
            body.setWeight(QFont.Weight.Normal)
            body.setStretch(QFont.Stretch.Unstretched)
            p.setFont(body)
            line = p.fontMetrics().lineSpacing() or 1
            buttons_top = int(h * 0.16) + int(h * 0.56) - max(48, h // 16) - h // 40
            lines = max(2, min(7, (buttons_top - y) // line))
            _shadow_text(p, QRect(tx, y, tw, lines * line + 4), Qt.TextFlag.TextWordWrap,
                         _clip(plot, p.fontMetrics(), tw, lines), QColor("#eeeaf4"))
        # pulsanti, in basso a destra della locandina
        self._detail_hits = []
        bx, by = tx, prect.bottom() - max(48, h // 16)
        bh = max(48, h // 16)
        buttons = self.detail_buttons()
        size = self._fs(16, 48, h)
        avail = w - bx - int(w * 0.03)
        while True:  # tanti pulsanti: il testo si stringe finché stanno in una riga
            p.setFont(theme.display_font(size))
            gap = max(8, bh // 4)
            pad = max(20, bh * 2 // 3)
            total = sum(p.fontMetrics().horizontalAdvance(lb) + pad + gap for _k, lb in buttons)
            if total <= avail or size <= 12:
                break
            size -= 1
        active = {"fav": self.hooks.is_favorite(movie), "seen": self.hooks.is_watched(movie)}
        for i, (key, label) in enumerate(buttons):
            bw = p.fontMetrics().horizontalAdvance(label) + pad
            rect = QRect(bx, by, bw, bh)
            path_btn = QPainterPath()
            path_btn.addRoundedRect(QRectF(rect), 10, 10)
            focused = i == self.detail_btn
            if key == "play":
                p.fillPath(path_btn, c(theme.RED if focused else "#8e1b2b"))
            else:
                p.fillPath(path_btn, c("#ffffff", 40 if focused else 18))
            if focused:
                p.setPen(QPen(c(theme.NIGHT.TEXT), 3))
                p.drawPath(path_btn)
            if active.get(key):
                p.setPen(c("#ff5470" if key == "fav" else theme.GOLD))
            else:
                p.setPen(c(theme.NIGHT.TEXT if focused or key == "play" else theme.NIGHT.MUTED))
            p.drawText(rect, Qt.AlignmentFlag.AlignCenter, label)
            self._detail_hits.append((rect, i))
            bx += bw + gap
        hint = QFont(theme.display_font(self._fs(13, 60, h), bold=False))
        p.setFont(hint)
        p.setPen(c(theme.NIGHT.MUTED))
        p.drawText(QRect(x, h - h // 14, w - 2 * x, h // 30), Qt.AlignmentFlag.AlignLeft,
                   "←  →  scegli     Invio  conferma     Esc  torna alla collezione")

    def _paint_bar(self, p: QPainter, w: int, h: int) -> None:
        """La barra in alto: ricerca, Tutti/Film/Serie TV, genere, anni, liste."""
        self._bar_hits = []
        font = theme.display_font(self._fs(13, 62, h), bold=False)
        p.setFont(font)
        fm = p.fontMetrics()
        chip_h = self._fs(30, 26, h)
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
                p.fillPath(path, c(theme.NIGHT.SURFACE_2, 200))
            if focused:
                p.setPen(QPen(c(theme.NIGHT.TEXT), 3))
                p.drawPath(path)
            p.setPen(c(theme.NIGHT.BG if active else (theme.NIGHT.TEXT if focused else theme.NIGHT.MUTED)))
            align = Qt.AlignmentFlag.AlignVCenter | (Qt.AlignmentFlag.AlignLeft if key == "search"
                                                     else Qt.AlignmentFlag.AlignHCenter)
            p.drawText(rect.adjusted(pad, 0, -pad, 0) if key == "search" else rect, align, label)
            self._bar_hits.append((rect, i))
            x += width + max(8, chip_h // 3)
            if key in ("search", "content:tv"):
                x += chip_h // 2  # un po' di stacco fra i gruppi

    def _paint_clock(self, p: QPainter, w: int, h: int) -> None:
        """L'ora in alto a destra, come sui televisori."""
        p.setFont(theme.display_font(self._fs(18, 40, h), bold=False))
        rect = QRect(int(w * 0.80), max(12, h // 45), int(w * 0.15), self._fs(30, 26, h))
        _shadow_text(p, rect, Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter,
                     time.strftime("%H:%M"), QColor("#f3efe6"))

    def _paint_picker(self, p: QPainter, w: int, h: int) -> None:
        """Il menu a tendina aperto, al centro, con la voce scelta in oro."""
        self._picker_hits = []
        options = getattr(self.choices, self.picker)
        p.fillRect(self.rect(), c(theme.NIGHT.BG, 170))
        p.setFont(theme.display_font(self._fs(16, 45, h), bold=False))
        fm = p.fontMetrics()
        line = int(fm.height() * 1.9)
        visible = max(3, min(len(options), int(h * 0.7) // line))
        first = max(0, min(self.picker_idx - visible // 2, len(options) - visible))
        width = max(int(w * 0.28), max(fm.horizontalAdvance(lb) for lb, _v in options) + 80)
        height = visible * line + 70
        box = QRect((w - width) // 2, (h - height) // 2, width, height)
        path = QPainterPath()
        path.addRoundedRect(QRectF(box), 18, 18)
        p.fillPath(path, c(theme.NIGHT.SURFACE))
        p.setPen(QPen(c(theme.NIGHT.BORDER), 1))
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
                p.fillPath(sel, c(theme.NIGHT.SURFACE_3))
            p.setPen(c(theme.GOLD if selected else theme.NIGHT.TEXT))
            p.drawText(rect.adjusted(16, 0, -16, 0), Qt.AlignmentFlag.AlignVCenter,
                       ("✓  " if current else "    ") + options[i][0])
            self._picker_hits.append((rect, i))
            y += line

    def _fade(self, key: str | None) -> float:
        """Quanto è entrata la nuova immagine di scena (0 → 1); avvia la dissolvenza al cambio."""
        if key is not None and key != self._shown_key:
            self._prev_key, self._shown_key = self._shown_key, key
            self._fade_t0 = time.monotonic()
            self._fade_timer.start()
        t = min(1.0, (time.monotonic() - self._fade_t0) / FADE_S)
        if t >= 1.0:
            self._fade_timer.stop()
            self._prev_key = None
        return t

    def _paint_tint(self, p: QPainter, image: QPixmap | None, opacity: float, w: int, h: int) -> None:
        """Un alone del colore del film dietro al testo, in alto a sinistra."""
        if image is None or opacity <= 0:
            return
        tint = backdrop_tint(image)
        glow = QRadialGradient(QPointF(w * 0.16, h * 0.2), h * 0.72)
        glow.setColorAt(0.0, QColor(tint.red(), tint.green(), tint.blue(), 120))
        glow.setColorAt(0.6, QColor(tint.red(), tint.green(), tint.blue(), 45))
        glow.setColorAt(1.0, QColor(tint.red(), tint.green(), tint.blue(), 0))
        p.setOpacity(opacity)
        p.fillRect(self.rect(), glow)
        p.setOpacity(1.0)

    def _paint_hero(self, p: QPainter, movie: MovieFile, w: int, h: int) -> None:
        hero = QRect(0, 0, w, int(h * 0.62))
        path = movie.match.backdrop_path if movie.match else None
        key = f"{BACKDROP_SIZE}{path}" if path else None
        image = self._images.get(key) if key else None
        t = self._fade(key if image is not None else None)
        prev = self._images.get(self._prev_key) if self._prev_key else None
        new_alpha = t if prev is not None else 1.0
        area = QRect(int(w * 0.30), 0, w - int(w * 0.30), hero.height())
        if prev is not None and t < 1.0:
            p.setOpacity(1.0 - t)
            paint_cover(p, area, prev, anchor_y=0.25)
            p.setOpacity(1.0)
        if image is not None or prev is not None:
            if image is not None:
                # l'immagine occupa i due terzi di destra e sfuma a sinistra e in basso
                p.setOpacity(new_alpha)
                paint_cover(p, area, image, anchor_y=0.25)
                p.setOpacity(1.0)
            left = QLinearGradient(area.left(), 0, area.left() + area.width() * 0.62, 0)
            left.setColorAt(0.0, c(theme.NIGHT.BG, 255))
            left.setColorAt(0.45, c(theme.NIGHT.BG, 205))
            left.setColorAt(1.0, c(theme.NIGHT.BG, 0))
            p.fillRect(area, left)
            bottom = QLinearGradient(0, hero.height() * 0.55, 0, hero.height())
            bottom.setColorAt(0.0, c(theme.NIGHT.BG, 0))
            bottom.setColorAt(1.0, c(theme.NIGHT.BG, 255))
            p.fillRect(hero, bottom)
        # l'alone del colore del film, sopra tutto e senza bordi (sfuma da solo)
        self._paint_tint(p, prev, 1.0 - t, w, h)
        self._paint_tint(p, image, new_alpha, w, h)
        x = int(w * 0.05)
        text_w = int(w * 0.42)
        y = int(h * 0.11)  # sopra c'è la barra dei filtri
        p.setPen(c(theme.GOLD))
        small = QFont(theme.display_font(self._fs(14, 55, h), bold=False))
        p.setFont(small)
        p.drawText(QRect(x, y, text_w, h // 30), Qt.AlignmentFlag.AlignLeft, self.rows[self.row].title.upper())
        y += h // 26
        used = paint_title(p, QRect(x, y, int(text_w * 0.85), h // 6), movie.display_title(), self._logo(movie),
                           self._fs(28, 15, h), self._fs(18, 32, h))
        y += used + h // 70
        p.setFont(theme.display_font(self._fs(15, 48, h), bold=False))
        meta_h = p.fontMetrics().height() + 4
        _shadow_text(p, QRect(x, y, text_w, meta_h), Qt.AlignmentFlag.AlignLeft, describe(movie), "#bdb8cc")
        y += meta_h + h // 90
        tags_h = self._paint_tags(p, movie, x, y, h)
        y += (tags_h + h // 60) if tags_h else h // 80
        y += self._paint_progress(p, movie, x, y, text_w, h)
        plot = (movie.match.overview if movie.match else "") or ""
        if plot:
            body = QFont("Segoe UI")
            body.setPixelSize(self._fs(15, 50, h))
            body.setWeight(QFont.Weight.Normal)
            body.setStretch(QFont.Stretch.Unstretched)
            p.setFont(body)
            plot_rect = QRect(x, y, text_w, int(h * 0.62) - y - h // 18)
            lines = max(1, plot_rect.height() // (p.fontMetrics().lineSpacing() or 1))
            _shadow_text(p, plot_rect, Qt.TextFlag.TextWordWrap, _clip(plot, p.fontMetrics(), text_w, lines),
                         QColor("#e6e2ee"))
        p.setPen(c(theme.NIGHT.MUTED))
        p.setFont(small)
        p.drawText(QRect(x, int(h * 0.62) - h // 22, w - 2 * x, h // 30), Qt.AlignmentFlag.AlignLeft,
                   "Invio  apri la scheda     ←  →  ↑  ↓  scegli     scrivi per cercare"
                   "     ↑ dalla prima riga: filtri     Esc  esci")

    def _paint_rows(self, p: QPainter, w: int, h: int) -> None:
        card_h = int(h * 0.27)
        card_w = int(card_h * 2 / 3)
        gap = max(10, card_w // 9)
        title_h = self._fs(26, 28, h)
        x0 = int(w * 0.05)
        top = int(h * 0.64)
        row_h = title_h + 8 + card_h + title_h + 18
        sliding = self._anim.isActive()
        if not sliding or abs(self._vpos - self.row) > 1.5:  # salto lungo o senza frecce: subito al posto
            self._vpos = float(self.row)
        grow_t = _ease((time.monotonic() - self._focus_t0) / GROW_S)
        p.save()
        # le righe scivolano su e giù: quella che esce in alto sparisce dietro la parte alta
        p.setClipRect(QRect(0, top - title_h // 2, w, h - top + title_h // 2))
        for r in range(max(0, int(self._vpos)), len(self.rows)):
            y = int(top + (r - self._vpos) * row_h)
            if y > h:
                break
            row = self.rows[r]
            focused_row = r == self.row and not self.in_bar
            p.setFont(theme.display_font(self._fs(18, 40, h)))
            p.setPen(c(theme.NIGHT.TEXT if focused_row else theme.NIGHT.MUTED))
            p.drawText(QRect(x0, y, w - 2 * x0, title_h), Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter,
                       f"{row.title}   {len(row.movies)}")
            y += title_h + 8
            col = self.cols[r]
            target = float(max(0, col - 1))  # la locandina scelta resta la seconda da sinistra
            pos = self._hpos.setdefault(r, target)
            if not sliding or abs(pos - target) > 3:  # salto lungo: si arriva subito
                pos = self._hpos[r] = target
            rank_w = int(card_w * 0.55) if row.ranked else 0  # spazio per il numero, che finisce sotto la locandina
            step = rank_w + card_w + gap
            first = max(0, int(pos) - 1)
            for i in range(first, len(row.movies)):
                x = int(x0 + (i - pos) * step)
                if x > w:
                    break
                if x + step < 0:
                    continue
                here = (r, i)
                if not self.in_bar and here == self._focus_now:
                    amount = grow_t
                elif not self.in_bar and here == self._focus_prev:
                    amount = 1.0 - grow_t
                else:
                    amount = 1.0 if focused_row and i == col else 0.0
                if self._focus_now is None and focused_row and i == col:
                    amount = 1.0
                if row.ranked:
                    self._paint_rank(p, i + 1, x, y, rank_w, card_w, card_h, focused_row and i == col)
                rect = QRect(x + rank_w, y, card_w, card_h)
                self._paint_card(p, row.movies[i], rect, amount)
                self._hits.append((rect, r, i))
        p.restore()

    def _paint_rank(self, p: QPainter, rank: int, x: int, y: int, rank_w: int, card_w: int, card_h: int,
                    focused: bool) -> None:
        """Il grande numero della classifica: contorno oro, la locandina gli si appoggia sopra."""
        font = theme.display_font(int(card_h * 0.82))
        # il numero si allinea a destra nello spazio e si infila un po' sotto la locandina;
        # «10» si stringe invece di finire sopra la locandina di prima
        path = rank_path(str(rank), font, x + rank_w + int(card_w * 0.12), y + card_h - card_h * 0.04,
                         rank_w + card_w * 0.12 - card_w * 0.06)
        p.save()
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.setPen(QPen(c(theme.GOLD, 235 if focused else 170), max(2.0, card_h / 110)))
        p.setBrush(c(theme.NIGHT.BG, 235))
        p.drawPath(path)
        p.restore()

    def _paint_card(self, p: QPainter, movie: MovieFile, rect: QRect, focused: float) -> None:
        """`focused` da 0 a 1: quanto la locandina è «scelta» (si ingrandisce piano piano)."""
        amount = float(focused)
        focused = amount > 0.5
        grow = int(rect.width() / 14 * amount)
        if grow:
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
            p.fillRect(rect, c(theme.NIGHT.SURFACE_2))
            p.setPen(c(theme.NIGHT.TEXT))
            p.setFont(theme.display_font(max(14, rect.width() // 10)))
            p.drawText(rect.adjusted(10, 10, -10, -10), Qt.AlignmentFlag.AlignCenter | Qt.TextFlag.TextWordWrap,
                       movie.display_title())
        if amount < 1.0:
            p.fillRect(rect, c(theme.NIGHT.BG, int(70 * (1.0 - amount))))
        done = None if movie.series_rep else self.hooks.progress(movie)
        if done is not None and 0 < done < 1:  # a metà: la barretta rossa in basso
            bar_h = max(4, rect.height() // 60)
            bar = QRect(rect.left(), rect.bottom() - bar_h + 1, rect.width(), bar_h)
            p.fillRect(bar, QColor(0, 0, 0, 170))
            p.fillRect(QRect(bar.left(), bar.top(), int(bar.width() * done), bar_h), c(theme.RED))
        if movie.kind == "episode":
            badge = QRect(rect.left() + 8, rect.top() + 8, rect.width() // 2, max(18, rect.height() // 14))
            p.fillRect(badge, c("#2f6fd6", 230))
            p.setPen(c("#ffffff"))
            p.setFont(theme.display_font(max(10, badge.height() * 2 // 3)))
            p.drawText(badge, Qt.AlignmentFlag.AlignCenter, "SERIE")
        if self.hooks.is_watched(movie):  # visto: la spunta oro in alto a destra
            _check(p, rect, max(20, rect.width() // 7))
        p.restore()
        if amount > 0.02:  # la cornice oro compare (e sparisce) insieme all'ingrandimento
            p.setPen(QPen(c(theme.GOLD, int(255 * amount)), 4))
            p.setBrush(Qt.BrushStyle.NoBrush)
            p.drawRoundedRect(QRectF(rect).adjusted(-2, -2, 2, 2), radius + 2, radius + 2)

    def _paint_progress(self, p: QPainter, movie: MovieFile, x: int, y: int, width: int, h: int) -> int:
        """«Arrivato a 45:12» con la barretta, oppure «Già visto»; ritorna l'altezza usata."""
        done = None if movie.series_rep else self.hooks.progress(movie)
        watched = self.hooks.is_watched(movie)
        if not watched and not (done is not None and 0 < done < 1):
            return 0
        p.setFont(theme.display_font(self._fs(13, 58, h), bold=False))
        line_h = p.fontMetrics().height()
        if watched:
            _shadow_text(p, QRect(x, y, width, line_h), Qt.AlignmentFlag.AlignLeft, "✓  GIÀ VISTO", c(theme.GOLD))
            return line_h + h // 70
        bar_w, bar_h = int(width * 0.4), max(5, h // 160)
        by = y + (line_h - bar_h) // 2
        p.fillRect(QRect(x, by, bar_w, bar_h), QColor(255, 255, 255, 50))
        p.fillRect(QRect(x, by, int(bar_w * done), bar_h), c(theme.RED))
        resume = self.hooks.resume_ms(movie)
        label = f"Arrivato a {_hms(resume)}" if resume else f"Visto al {int(done * 100)}%"
        _shadow_text(p, QRect(x + bar_w + 14, y, width - bar_w - 14, line_h), Qt.AlignmentFlag.AlignLeft,
                     label, "#d8d3e2")
        return line_h + h // 70

    def _paint_saga(self, p: QPainter, w: int, h: int) -> None:
        """La saga: immagine di scena, nome, quanti ne hai, «Continua la saga» e tutte le locandine."""
        info = self.saga or {}
        image = self._images.get(f"{BACKDROP_SIZE}{info['bd']}") if info.get("bd") else None
        if image is not None:
            paint_cover(p, self.rect(), image, anchor_y=0.3)
        shade = QLinearGradient(0, 0, 0, h)
        shade.setColorAt(0.0, c(theme.NIGHT.BG, 110))
        shade.setColorAt(0.45, c(theme.NIGHT.BG, 215))
        shade.setColorAt(1.0, c(theme.NIGHT.BG, 252))
        p.fillRect(self.rect(), shade)
        self._paint_tint(p, image, 0.8, w, h)
        x = int(w * 0.05)
        y = int(h * 0.08)
        p.setPen(c(theme.GOLD))
        p.setFont(theme.display_font(self._fs(15, 52, h), bold=False))
        p.drawText(QRect(x, y, w, h // 28), Qt.AlignmentFlag.AlignLeft, "LA SAGA")
        y += h // 24
        name = saga_folder_name(info["name"]) if info.get("name") else "La saga"
        y += paint_title(p, QRect(x, y, int(w * 0.6), h // 7), name.upper(), None,
                         self._fs(34, 12, h), self._fs(22, 26, h))
        entries = self.saga_entries
        owned = [e for e in entries if e.movie is not None]
        seen = [e for e in owned if e.watched]
        missing = len(entries) - len(owned)
        stats = f"Ne hai {len(owned)} su {len(entries)}"
        if seen:
            stats += f"   ·   {len(seen)} già vist{'o' if len(seen) == 1 else 'i'}"
        if missing:
            stats += f"   ·   ne mancano {missing}" if missing > 1 else "   ·   ne manca 1"
        p.setFont(theme.display_font(self._fs(16, 44, h), bold=False))
        line_h = p.fontMetrics().height() + 4
        y += h // 80
        _shadow_text(p, QRect(x, y, w - 2 * x, line_h), Qt.AlignmentFlag.AlignLeft, stats, "#d8d3e2")
        y += line_h + h // 40
        items = self.saga_items()
        self.saga_idx = max(0, min(self.saga_idx, len(items) - 1))
        self._saga_hits = []
        index = 0
        if items and items[0][0] == "play":
            nxt = items[0][1]
            label = ("▶  Continua la saga:  " if seen else "▶  Inizia la saga:  ") + nxt.title
            p.setFont(theme.display_font(self._fs(16, 46, h)))
            bh = max(48, h // 16)
            rect = QRect(x, y, p.fontMetrics().horizontalAdvance(label) + bh, bh)
            path = QPainterPath()
            path.addRoundedRect(QRectF(rect), 10, 10)
            focused = self.saga_idx == 0
            p.fillPath(path, c(theme.RED if focused else "#8e1b2b"))
            if focused:
                p.setPen(QPen(c(theme.NIGHT.TEXT), 3))
                p.drawPath(path)
            p.setPen(c(theme.NIGHT.TEXT))
            p.drawText(rect, Qt.AlignmentFlag.AlignCenter, label)
            self._saga_hits.append((rect, 0))
            index = 1
        # le locandine in ordine di uscita: quella scelta resta visibile (seconda da sinistra)
        card_h = int(h * 0.36)
        card_w = int(card_h * 2 / 3)
        gap = max(14, card_w // 7)
        top = int(h * 0.50)
        chosen = self.saga_idx - index
        first = max(0, chosen - 1) if chosen >= 0 else 0
        cx = x
        for i in range(first, len(entries)):
            if cx > w:
                break
            e = entries[i]
            focused = self.saga_idx == i + index
            rect = QRect(cx, top, card_w, card_h)
            if focused:
                grow = card_w // 14
                rect = rect.adjusted(-grow, -grow, grow, grow)
            clip = QPainterPath()
            clip.addRoundedRect(QRectF(rect), 12, 12)
            p.save()
            p.setClipPath(clip)
            pm = self._poster(e.movie) if e.movie is not None else self._images.get(f"{SAGA_POSTER}{e.poster}")
            if pm is not None and not pm.isNull():
                paint_cover(p, rect, pm, anchor_y=0.5)
            else:
                p.fillRect(rect, c(theme.NIGHT.SURFACE_2))
                p.setPen(c(theme.NIGHT.TEXT))
                p.setFont(theme.display_font(max(14, rect.width() // 9)))
                p.drawText(rect.adjusted(10, 10, -10, -10), Qt.AlignmentFlag.AlignCenter | Qt.TextFlag.TextWordWrap,
                           e.title)
            if e.movie is None:
                p.fillRect(rect, QColor(10, 10, 16, 165))
                band = QRect(rect.left(), rect.bottom() - rect.height() // 7, rect.width(), rect.height() // 7 + 1)
                p.fillRect(band, QColor(0, 0, 0, 200))
                p.setPen(c(theme.NIGHT.MUTED))
                p.setFont(theme.display_font(max(12, band.height() // 2), bold=False))
                p.drawText(band, Qt.AlignmentFlag.AlignCenter, "NON CE L'HAI")
            elif e.watched:
                _check(p, rect, max(22, rect.width() // 7))
            p.restore()
            if focused:
                p.setPen(QPen(c(theme.GOLD), 4))
                p.setBrush(Qt.BrushStyle.NoBrush)
                p.drawRoundedRect(QRectF(rect).adjusted(-2, -2, 2, 2), 14, 14)
            p.setFont(theme.display_font(self._fs(13, 62, h), bold=False))
            p.setPen(c(theme.NIGHT.TEXT if focused else theme.NIGHT.MUTED))
            caption = QRect(cx - gap // 2, top + card_h + h // 40, card_w + gap, h // 16)
            p.drawText(caption, Qt.AlignmentFlag.AlignHCenter | Qt.AlignmentFlag.AlignTop | Qt.TextFlag.TextWordWrap,
                       e.title + (f"  ·  {e.year}" if e.year else "  ·  prossimamente"))
            self._saga_hits.append((rect, i + index))
            cx += card_w + gap
        p.setFont(theme.display_font(self._fs(13, 60, h), bold=False))
        p.setPen(c(theme.NIGHT.MUTED))
        p.drawText(QRect(x, h - h // 14, w - 2 * x, h // 30), Qt.AlignmentFlag.AlignLeft,
                   "←  →  scegli     Invio  apri la scheda     Esc  torna al film")
        self._paint_clock(p, w, h)


def _check(p: QPainter, rect: QRect, d: int) -> None:
    """La spunta oro dei titoli visti, in alto a destra della locandina."""
    r = QRect(rect.right() - d - 8, rect.top() + 8, d, d)
    p.setBrush(c(theme.GOLD))
    p.setPen(Qt.PenStyle.NoPen)
    p.drawEllipse(r)
    p.setPen(QPen(QColor("#15120a"), max(2.0, d / 9), Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
    p.drawPolyline([QPointF(r.left() + d * 0.27, r.top() + d * 0.53), QPointF(r.left() + d * 0.44, r.top() + d * 0.70),
                    QPointF(r.left() + d * 0.74, r.top() + d * 0.33)])
    p.setBrush(Qt.BrushStyle.NoBrush)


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
