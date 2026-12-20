"""Lettore video integrato (QtMultimedia, con FFmpeg dentro).

A schermo intero, con la barra dei comandi che si nasconde da sola; riprende da dove eri
rimasto, sceglie da solo audio italiano (o i sottotitoli italiani), passa all'episodio
successivo e, se un file non si legge, propone il lettore esterno."""

from __future__ import annotations

import time

from PySide6.QtCore import QEvent, QLocale, QObject, QPoint, QRect, QRectF, Qt, QTimer, QUrl, Signal
from PySide6.QtGui import QAction, QColor, QFont, QFontMetrics, QPainter, QPainterPath, QPen
from PySide6.QtMultimedia import QAudioOutput, QMediaMetaData, QMediaPlayer
from PySide6.QtMultimediaWidgets import QVideoWidget
from PySide6.QtWidgets import (QApplication, QFrame, QHBoxLayout, QLabel, QMenu, QPushButton, QSlider, QStyle,
                               QToolTip, QVBoxLayout, QWidget)

from ..organizer import MovieFile, split_part
from ..subtitles import SubtitleFile, SubtitleTrack, find_subtitles, read_srt
from . import theme
from .frost import glass_menu
from .helpers import film_key
from .icons import set_icon, spaced
from .player_osd import PauseInfo, PlayerOsd
from .seek_preview import FrameGrabber, PreviewPopup
from .power import keep_awake

SEEK_MS = 10_000          # ← → avanti e indietro
HIDE_MS = 2800            # i comandi spariscono dopo un po' che il mouse è fermo
SAVE_MS = 10_000          # ogni quanto si salva il punto raggiunto
RESUME_MIN_MS = 60_000    # si riprende solo dopo almeno un minuto…
WATCHED = 0.93            # …e prima della fine (oltre il 93% è «visto»)
NEXT_COUNTDOWN = 10       # secondi prima dell'episodio successivo
CREDITS_MS = 45_000       # negli ultimi 45 s di un episodio (i titoli di coda) parte già il conto alla rovescia
LONG_SEEK_MS = 60_000     # Maiusc + ← →: un minuto
PAUSE_SCREEN_MS = 4000    # dopo 4 secondi di pausa: titolo e trama sopra il video
SPEEDS = (0.5, 0.75, 1.0, 1.25, 1.5, 2.0)


def speed_label(rate: float) -> str:
    return f"{rate:g}×".replace(".", ",")


def ends_at(position: int, duration: int, rate: float = 1.0, now: float | None = None) -> str:
    """A che ora finisce il film, se lo lasci andare da qui."""
    left = max(0, duration - position) / 1000 / (rate or 1.0)
    return time.strftime("%H:%M", time.localtime((now if now is not None else time.time()) + left))


def fmt_time(ms: int) -> str:
    s = max(0, int(ms) // 1000)
    h, m, s = s // 3600, s % 3600 // 60, s % 60
    return f"{h}:{m:02d}:{s:02d}" if h else f"{m}:{s:02d}"


def resume_point(entry: tuple | None) -> int:
    """Da dove ripartire: 0 se mai visto, finito o appena iniziato."""
    if not entry:
        return 0
    position, duration, _when, watched = entry
    if watched or position < RESUME_MIN_MS or (duration and position >= duration * WATCHED):
        return 0
    return int(position)


def episode_playlist(movie: MovieFile, all_movies: list[MovieFile] | None = None) -> list[MovieFile]:
    """Gli episodi della serie in ordine (stagione, episodio); per un film diviso in più
    file le sue parti (CD1, CD2…); altrimenti solo il film."""
    if movie.kind != "episode" or not movie.series_group:
        part = split_part(movie)
        if part and all_movies:
            key = film_key(movie)
            parts = [m for m in all_movies if split_part(m) and film_key(m) == key
                     and m.path.parent == movie.path.parent]
            return sorted(parts, key=lambda m: split_part(m) or 0) or [movie]
        return [movie]

    def order(m: MovieFile):
        ep = m.episode
        season = ep.season if ep and ep.season is not None else 999
        number = ep.episodes[0] if ep and ep.episodes else 999
        return (season, number, m.path.name.lower())
    return sorted(movie.series_group, key=order)


def _track_label(meta: QMediaMetaData, index: int) -> tuple[str, str]:
    """(testo per il menu, codice lingua) di una traccia audio o di sottotitoli."""
    lang = meta.value(QMediaMetaData.Key.Language)
    title = meta.value(QMediaMetaData.Key.Title) or ""
    code = ""
    name = ""
    if isinstance(lang, QLocale.Language) and lang != QLocale.Language.AnyLanguage:
        code = QLocale(lang).name().split("_")[0]
        name = {"it": "Italiano", "en": "Inglese", "fr": "Francese", "de": "Tedesco", "es": "Spagnolo",
                "ja": "Giapponese"}.get(code, QLocale.languageToString(lang))
    label = name or f"Traccia {index + 1}"
    if title and title.lower() not in label.lower():
        label += f" · {title}"
    return label, code


SUB_STEP_MS = 500  # G / H: sottotitoli 0,5 secondi prima o dopo


SUB_SIZES = {"small": 0.8, "medium": 1.0, "large": 1.25, "xlarge": 1.5}
SUB_COLORS = {"white": "#ffffff", "yellow": "#ffe14d"}


class SubtitleOverlay(QWidget):
    """Il testo dei sottotitoli .srt sopra il video. È una finestrella trasparente a parte,
    perché il video di Qt sta in una finestra sua e non si può disegnarci sopra."""

    def __init__(self, owner: QWidget):
        flags = (Qt.WindowType.Tool | Qt.WindowType.FramelessWindowHint | Qt.WindowType.WindowTransparentForInput
                 | Qt.WindowType.WindowDoesNotAcceptFocus | Qt.WindowType.NoDropShadowWindowHint)
        super().__init__(owner, flags)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating)
        self.text = ""
        # dalle Impostazioni: dimensione, colore e riquadro scuro dietro il testo
        self.style = {"size": "medium", "color": "white", "box": False}
        self.hide()

    def set_style(self, style: dict | None) -> None:
        self.style.update({k: v for k, v in (style or {}).items() if k in self.style})
        self.update()

    def set_text(self, text: str) -> None:
        if text != self.text:
            self.text = text
            self.update()

    def follow(self, target: QWidget) -> None:
        """Si mette sopra la zona del video."""
        if target.isVisible():
            self.setGeometry(QRect(target.mapToGlobal(QPoint(0, 0)), target.size()))

    def paintEvent(self, _event) -> None:  # noqa: N802
        if not self.text:
            return
        p = QPainter(self)
        paint_subtitles(p, self.width(), self.height(), self.text, self.style)
        p.end()


def paint_subtitles(p: QPainter, width: int, height: int, text: str, style: dict) -> None:
    """Il testo dei sottotitoli in basso al centro, con lo stile scelto (anche per l'anteprima
    nelle Impostazioni)."""
    p.setRenderHint(QPainter.RenderHint.Antialiasing)
    font = QFont("Segoe UI")
    scale = SUB_SIZES.get(style.get("size"), 1.0)
    font.setPixelSize(int(max(20, height // 22) * scale))
    font.setWeight(QFont.Weight.DemiBold)
    fm = QFontMetrics(font)
    lines = text.split("\n")
    line_h = fm.height()
    y = height - int(height * 0.08) - line_h * len(lines)
    color = QColor(SUB_COLORS.get(style.get("color"), "#ffffff"))
    if style.get("box"):
        # un riquadro scuro dietro tutte le righe: si leggono anche su scene chiare
        w = max(fm.horizontalAdvance(line) for line in lines)
        pad = font.pixelSize() // 2
        box = QRectF((width - w) / 2 - pad, y - pad / 2, w + 2 * pad, line_h * len(lines) + pad)
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QColor(0, 0, 0, 175))
        p.drawRoundedRect(box, pad / 2, pad / 2)
    for line in lines:
        path = QPainterPath()
        x = (width - fm.horizontalAdvance(line)) / 2
        path.addText(x, y + fm.ascent(), font, line)
        if not style.get("box"):
            p.strokePath(path, QPen(QColor(0, 0, 0, 230), max(4, font.pixelSize() // 6),
                                    Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin))
        p.fillPath(path, color)
        y += line_h


class PlayerWindow(QWidget):
    progress_changed = Signal(object, int, int, bool)  # film, posizione, durata, visto
    external_requested = Signal(object)                # film: apri con il lettore esterno
    volume_changed = Signal(int)                       # il volume scelto, da ricordare per la prossima volta
    closed = Signal()

    def __init__(self, movie: MovieFile, resume_ms: int = 0, playlist: list[MovieFile] | None = None,
                 resume_of=None, parent: QWidget | None = None, volume: int = 90,
                 subtitle_style: dict | None = None):
        super().__init__(parent, Qt.WindowType.Window)
        self.setObjectName("playerWindow")
        self.setWindowTitle("Reorder Film · Lettore")
        self.setStyleSheet((theme.night_stylesheet() if theme.MODE == "chiaro" else "")
                           + "QWidget#playerWindow { background: #000; }")
        self.playlist = playlist or [movie]
        self.movie = movie
        self._resume_of = resume_of or (lambda _m: 0)
        self._resume_ms = resume_ms
        self._countdown = 0
        self._ended = False

        self.player = QMediaPlayer(self)
        self.audio = QAudioOutput(self)
        self.audio.setVolume(max(0, min(100, volume)) / 100)
        self.player.setAudioOutput(self.audio)
        self.video = QVideoWidget(self)
        self.video.setStyleSheet("background: #000;")
        self.player.setVideoOutput(self.video)
        self.overlay = SubtitleOverlay(self)
        self.overlay.set_style(subtitle_style)
        # la miniatura sopra la barra del tempo
        self.grabber = FrameGrabber(self)
        self.preview = PreviewPopup(self)
        self.grabber.frame_ready.connect(lambda _ms, img: self.preview.set_image(img))
        self.osd = PlayerOsd(self)                # indicatore al centro e schermata di pausa
        self._remaining = False                   # clic sulla durata: mostra il tempo che manca
        self.ext_subs: list[SubtitleFile] = []   # .srt accanto al film
        self.ext_track: SubtitleTrack | None = None
        self.ext_index = -1                       # quale .srt è acceso (-1 = nessuno)
        self.sub_offset = 0                       # ms: + i sottotitoli arrivano dopo

        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(0)
        # --- in alto: titolo e chiudi
        self.top = QFrame(objectName="playerTop")
        tl = QHBoxLayout(self.top)
        tl.setContentsMargins(22, 12, 16, 12)
        self.back_btn = QPushButton("", objectName="playerIcon")
        set_icon(self.back_btn, "left", theme.NIGHT.TEXT, size=22)
        self.back_btn.setToolTip("Torna alla collezione (Esc)")
        self.back_btn.clicked.connect(self.close)
        tl.addWidget(self.back_btn)
        self.title = QLabel("", objectName="playerTitle")
        self.title.setFont(theme.display_font(20))
        tl.addWidget(self.title, 1)
        lay.addWidget(self.top)
        lay.addWidget(self.video, 1)

        # --- avvisi: ripreso da…, prossimo episodio, errore
        self.banner = QFrame(objectName="playerBanner")
        bl = QHBoxLayout(self.banner)
        bl.setContentsMargins(22, 10, 22, 10)
        self.banner_text = QLabel("")
        bl.addWidget(self.banner_text, 1)
        self.banner_a = QPushButton("", objectName="goldButton")
        self.banner_b = QPushButton("", objectName="ghostButton")
        for b in (self.banner_a, self.banner_b):
            b.setCursor(Qt.CursorShape.PointingHandCursor)
            bl.addWidget(b)
        self.banner.hide()
        lay.addWidget(self.banner)

        # --- comandi
        self.bar = QFrame(objectName="playerBar")
        outer = QVBoxLayout(self.bar)
        outer.setContentsMargins(22, 10, 22, 14)
        outer.setSpacing(6)
        seek_row = QHBoxLayout()
        self.time_label = QLabel("0:00", objectName="playerTime")
        self.slider = QSlider(Qt.Orientation.Horizontal, objectName="playerSlider")
        self.slider.setRange(0, 0)
        self.slider.sliderMoved.connect(self.player.setPosition)
        self.slider.sliderPressed.connect(lambda: self.player.setPosition(self.slider.value()))
        self.total_label = QLabel("0:00", objectName="playerTime")
        self.total_label.setToolTip("Clic: durata o tempo che manca")
        self.total_label.setCursor(Qt.CursorShape.PointingHandCursor)
        self.ends_label = QLabel("", objectName="playerEnds")
        self.ends_label.setToolTip("A che ora finisce, se lo lasci andare")
        self.ends_label.setMinimumWidth(QFontMetrics(self.ends_label.font()).horizontalAdvance("finisce alle 00:00") + 16)
        seek_row.addWidget(self.time_label)
        seek_row.addWidget(self.slider, 1)
        seek_row.addWidget(self.total_label)
        seek_row.addWidget(self.ends_label)
        self.slider.setMouseTracking(True)
        outer.addLayout(seek_row)
        buttons = QHBoxLayout()
        buttons.setSpacing(6)
        self.play_btn = self._icon_btn("play", "Pausa / riprendi (Spazio)", self.toggle_play, size=24)
        self.play_btn.setObjectName("playerPlay")  # il pulsante grande, tondo e chiaro (icona scura)
        set_icon(self.play_btn, "play", theme.NIGHT.BG, size=24)
        self.back10 = self._icon_btn("undo", "Indietro di 10 secondi (←)", lambda: self.seek(-SEEK_MS))
        self.fwd10 = self._icon_btn("right", "Avanti di 10 secondi (→)", lambda: self.seek(SEEK_MS))
        for b in (self.play_btn, self.back10, self.fwd10):
            buttons.addWidget(b)
        buttons.addSpacing(10)
        self.mute_btn = self._icon_btn("audio", "Muto (M)", self.toggle_mute)
        buttons.addWidget(self.mute_btn)
        self.volume = QSlider(Qt.Orientation.Horizontal, objectName="playerSlider")
        self.volume.setRange(0, 100)
        self.volume.setValue(max(0, min(100, volume)))
        self.volume.setFixedWidth(110)
        self.volume.valueChanged.connect(lambda v: (self.audio.setVolume(v / 100), self.volume_changed.emit(v)))
        buttons.addWidget(self.volume)
        buttons.addStretch(1)
        self.audio_btn = QPushButton("Audio", objectName="playerText")
        set_icon(self.audio_btn, "audio", theme.NIGHT.TEXT)
        self.audio_btn.clicked.connect(lambda: self._tracks_menu(self.audio_btn, audio=True))
        self.subs_btn = QPushButton("Sottotitoli", objectName="playerText")
        set_icon(self.subs_btn, "subtitles", theme.NIGHT.TEXT)
        self.subs_btn.clicked.connect(lambda: self._tracks_menu(self.subs_btn, audio=False))
        self.speed_btn = QPushButton(speed_label(1.0), objectName="playerText")
        self.speed_btn.setToolTip("Velocità ( − e + )")
        self.speed_btn.clicked.connect(self._speed_menu)
        self.next_btn = QPushButton("Prossimo episodio", objectName="playerText")
        set_icon(self.next_btn, "right", theme.NIGHT.TEXT)
        self.next_btn.setToolTip("Episodio successivo (N)")
        self.next_btn.clicked.connect(self.play_next)
        self.ext_btn = QPushButton("Lettore esterno", objectName="playerText")
        set_icon(self.ext_btn, "external", theme.NIGHT.TEXT)
        self.ext_btn.setToolTip("Apri questo file con il lettore di Windows (per esempio VLC)")
        self.ext_btn.clicked.connect(self._external)
        self.full_btn = self._icon_btn("tv", "Schermo intero (F)", self.toggle_fullscreen)
        for b in (self.audio_btn, self.subs_btn, self.speed_btn, self.next_btn, self.ext_btn, self.full_btn):
            b.setCursor(Qt.CursorShape.PointingHandCursor)
            buttons.addWidget(b)
        # niente fuoco da tastiera sui pulsanti: lo spazio resta «pausa»; con ↑ si sceglie il
        # pulsante con le frecce (comodo dal divano e dal telefono)
        for b in self.findChildren(QPushButton):
            b.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.volume.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.slider.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self._nav: int | None = None  # pulsante scelto con le frecce (None = comandi del video)
        outer.addLayout(buttons)
        lay.addWidget(self.bar)

        self.player.positionChanged.connect(self._on_position)
        self.player.durationChanged.connect(self._on_duration)
        self.player.playbackStateChanged.connect(self._on_state)
        self.player.mediaStatusChanged.connect(self._on_status)
        self.player.tracksChanged.connect(self._choose_tracks)
        self.player.errorOccurred.connect(self._on_error)

        self._hide_timer = QTimer(self, singleShot=True, interval=HIDE_MS, timeout=self._hide_controls)
        self._save_timer = QTimer(self, interval=SAVE_MS, timeout=self._save)
        self._banner_timer = QTimer(self, singleShot=True, timeout=self.banner.hide)
        self._next_timer = QTimer(self, interval=1000, timeout=self._tick_next)
        self._pause_timer = QTimer(self, singleShot=True, interval=PAUSE_SCREEN_MS, timeout=self._show_pause)
        self.setMouseTracking(True)
        QApplication.instance().installEventFilter(self)
        self.load(movie, resume_ms)

    def _icon_btn(self, name: str, tip: str, slot, size: int = 20) -> QPushButton:
        b = QPushButton("", objectName="playerIcon")
        set_icon(b, name, theme.NIGHT.TEXT, size=size)
        b.setToolTip(tip)
        b.setCursor(Qt.CursorShape.PointingHandCursor)
        b.clicked.connect(slot)
        return b

    # ------------------------------------------------------------- caricamento
    def load(self, movie: MovieFile, resume_ms: int = 0) -> None:
        self.movie = movie
        self._resume_ms = resume_ms
        self._ended = False
        self._next_cancelled = False   # «Annulla»: niente episodio successivo automatico per questo file
        self._tracks_chosen = False
        self.ext_subs = find_subtitles(movie.path)
        self._set_external(-1)
        self.sub_offset = 0
        title = movie.display_title()
        if split_part(movie):
            title += f"  ·  parte {split_part(movie)}"
        if movie.kind == "episode" and movie.episode and movie.episode.code:
            title += f"  ·  {movie.episode.code}" + (f"  {movie.episode_title}" if movie.episode_title else "")
        self.title.setText(title)
        nxt = self.next_movie()
        self.next_btn.setVisible(nxt is not None)
        if nxt is not None:
            spaced(self.next_btn, "Prossimo episodio" if nxt.kind == "episode" else "Parte successiva")
        self.banner.hide()
        self.player.setSource(QUrl.fromLocalFile(str(movie.path)))
        self.player.play()
        self._save_timer.start()
        self._show_controls()

    def next_movie(self) -> MovieFile | None:
        try:
            i = next(n for n, m in enumerate(self.playlist) if m is self.movie)
        except StopIteration:
            return None
        return self.playlist[i + 1] if i + 1 < len(self.playlist) else None

    def play_next(self) -> None:
        nxt = self.next_movie()
        if nxt is None:
            return
        self._next_timer.stop()
        self._save()
        self.load(nxt, self._resume_of(nxt))

    # ------------------------------------------------------------- comandi
    def _flash(self, symbol: str, text: str = "", gauge: float | None = None) -> None:
        self.osd.follow(self.video)
        self.osd.flash(symbol, text, gauge)

    def toggle_play(self) -> None:
        if self.player.playbackState() == QMediaPlayer.PlaybackState.PlayingState:
            self.player.pause()
            self._save()
            self._flash("❚❚", "Pausa")
        else:
            self.player.play()
            self._flash("▶", fmt_time(self.player.position()))

    def seek(self, delta: int) -> None:
        pos = max(0, min(self.player.duration() or 0, self.player.position() + delta))
        self.player.setPosition(pos)
        self._show_controls()
        step = f"{abs(delta) // 60_000} min" if abs(delta) >= 60_000 else f"{abs(delta) // 1000} s"
        self._flash("«" if delta < 0 else "»", f"{'−' if delta < 0 else '+'}{step}   ·   {fmt_time(pos)}")

    def jump_to(self, fraction: float) -> None:
        """Tasti 0–9: a quel punto del film (5 = a metà)."""
        duration = self.player.duration()
        if duration:
            self.player.setPosition(int(duration * max(0.0, min(0.99, fraction))))
            self._flash("»", f"{int(fraction * 100)}%   ·   {fmt_time(self.player.position())}")

    def change_volume(self, delta: int) -> None:
        self.volume.setValue(self.volume.value() + delta)
        self._flash("🔊" if self.volume.value() else "🔇", f"Volume {self.volume.value()}%", self.volume.value() / 100)

    def set_speed(self, rate: float) -> None:
        self.player.setPlaybackRate(rate)
        spaced(self.speed_btn, speed_label(rate))
        self._update_ends()
        self._flash(speed_label(rate), "Velocità normale" if rate == 1.0 else "Velocità")

    def step_speed(self, direction: int) -> None:
        current = self.player.playbackRate() or 1.0
        i = min(range(len(SPEEDS)), key=lambda n: abs(SPEEDS[n] - current))
        self.set_speed(SPEEDS[max(0, min(len(SPEEDS) - 1, i + direction))])

    def _speed_menu(self) -> None:
        menu = glass_menu(QMenu(self))
        for rate in SPEEDS:
            act = QAction(speed_label(rate) + ("   normale" if rate == 1.0 else ""), menu, checkable=True,
                          checked=abs(rate - (self.player.playbackRate() or 1.0)) < 0.01)
            act.triggered.connect(lambda _c=False, r=rate: self.set_speed(r))
            menu.addAction(act)
        b = self.speed_btn
        menu.exec(b.mapToGlobal(b.rect().topLeft()) - QPoint(0, menu.sizeHint().height()))

    def toggle_mute(self) -> None:
        self.audio.setMuted(not self.audio.isMuted())
        set_icon(self.mute_btn, "x" if self.audio.isMuted() else "audio", theme.NIGHT.TEXT)
        self._flash("🔇" if self.audio.isMuted() else "🔊", "Muto" if self.audio.isMuted() else "Audio acceso")

    # --------------------------------------------------- schermata di pausa
    def pause_info(self) -> PauseInfo:
        m = self.movie
        kicker = "FILM"
        if m.kind == "episode":
            kicker = "SERIE TV" + (f"  ·  {m.episode.code}" if m.episode and m.episode.code else "")
        meta = []
        if m.display_year():
            meta.append(str(m.display_year()))
        genres = m.genres()
        if genres:
            meta.append(" · ".join(genres[:3]))
        if m.kind == "episode" and m.episode_title:
            meta.insert(0, m.episode_title)
        pos, dur = self.player.position(), self.player.duration()
        where = f"Arrivato a {fmt_time(pos)} di {fmt_time(dur)}" if dur else f"Arrivato a {fmt_time(pos)}"
        if dur:
            where += f"   ·   finisce alle {ends_at(pos, dur, self.player.playbackRate() or 1.0)}"
        return PauseInfo(kicker, m.display_title(), "   ·   ".join(meta),
                         (m.match.overview if m.match else "") or "", pos / dur if dur else 0.0, where)

    def _show_pause(self) -> None:
        if self.player.playbackState() == QMediaPlayer.PlaybackState.PausedState and not self._ended:
            self.osd.follow(self.video)
            self.osd.set_pause(self.pause_info())

    def _hide_pause(self) -> None:
        """Un movimento o un tasto: via la schermata di pausa (torna se resti fermo)."""
        if self.osd.pause is not None:
            self.osd.set_pause(None)
        if self.player.playbackState() == QMediaPlayer.PlaybackState.PausedState:
            self._pause_timer.start()

    def toggle_fullscreen(self) -> None:
        if self.isFullScreen():
            self.showNormal()
        else:
            self.showFullScreen()

    def _external(self) -> None:
        movie = self.movie
        self.close()
        self.external_requested.emit(movie)

    # --------------------------------------------------------- tracce
    def _choose_tracks(self) -> None:
        """Audio italiano se c'è; se l'audio non è italiano, sottotitoli italiani se ci sono."""
        if self._tracks_chosen:
            return
        audio = [_track_label(t, i)[1] for i, t in enumerate(self.player.audioTracks())]
        subs = [_track_label(t, i)[1] for i, t in enumerate(self.player.subtitleTracks())]
        if not audio and not subs and not self.ext_subs:
            return
        self._tracks_chosen = True
        italian_srt = next((i for i, f in enumerate(self.ext_subs) if f.lang == "it" and not f.forced), -1)
        if "it" in audio:
            self.player.setActiveAudioTrack(audio.index("it"))
            self.player.setActiveSubtitleTrack(-1)
        elif "it" in subs:
            self.player.setActiveSubtitleTrack(subs.index("it"))
        elif italian_srt >= 0 and audio:
            self._set_external(italian_srt)  # audio straniero, niente sottotitoli italiani dentro: il .srt
        self.audio_btn.setVisible(len(audio) > 1)
        self.subs_btn.setVisible(bool(subs) or bool(self.ext_subs))

    def _tracks_menu(self, button: QPushButton, audio: bool) -> None:
        menu = glass_menu(QMenu(self))
        tracks = self.player.audioTracks() if audio else self.player.subtitleTracks()
        active = self.player.activeAudioTrack() if audio else self.player.activeSubtitleTrack()
        if not audio:
            off = QAction("Nessuno", menu, checkable=True, checked=active < 0 and self.ext_index < 0)
            off.triggered.connect(lambda: (self.player.setActiveSubtitleTrack(-1), self._set_external(-1)))
            menu.addAction(off)
        for i, meta in enumerate(tracks):
            label, _code = _track_label(meta, i)
            act = QAction(label, menu, checkable=True, checked=i == active and (audio or self.ext_index < 0))
            act.triggered.connect(lambda _c=False, i=i: (self.player.setActiveAudioTrack(i) if audio
                                                          else self._choose_embedded(i)))
            menu.addAction(act)
        if not audio and self.ext_subs:
            for i, sub in enumerate(self.ext_subs):
                act = QAction(sub.label, menu, checkable=True, checked=i == self.ext_index)
                act.setToolTip(sub.path.name)
                act.triggered.connect(lambda _c=False, i=i: self._set_external(i))
                menu.addAction(act)
            if self.ext_index >= 0:
                menu.addSeparator()
                early = QAction("Anticipa di 0,5 s   (G)", menu)
                early.triggered.connect(lambda: self.shift_subtitles(-SUB_STEP_MS))
                late = QAction("Ritarda di 0,5 s   (H)", menu)
                late.triggered.connect(lambda: self.shift_subtitles(SUB_STEP_MS))
                menu.addAction(early)
                menu.addAction(late)
                if self.sub_offset:
                    info = QAction(f"Sincronia: {self._offset_text()}", menu)
                    info.setEnabled(False)
                    menu.addAction(info)
        # il menu si apre sopra il pulsante (la barra è in fondo allo schermo)
        menu.exec(button.mapToGlobal(button.rect().topLeft()) - QPoint(0, menu.sizeHint().height()))

    # ------------------------------------------------- sottotitoli .srt
    def _choose_embedded(self, index: int) -> None:
        self._set_external(-1)
        self.player.setActiveSubtitleTrack(index)

    def _set_external(self, index: int) -> None:
        """Accende il .srt numero `index` (-1 = nessuno); spegne quelli dentro il file."""
        self.ext_index = index if 0 <= index < len(self.ext_subs) else -1
        self.ext_track = read_srt(self.ext_subs[self.ext_index].path) if self.ext_index >= 0 else None
        if self.ext_track is not None:
            self.player.setActiveSubtitleTrack(-1)
            if not len(self.ext_track):
                self._show_banner("Questo file di sottotitoli è vuoto o non si legge.", "", None, timeout=4000)
                self.ext_track = None
                self.ext_index = -1
        self.overlay.set_text("")
        self.overlay.setVisible(self.ext_track is not None and self.isVisible())
        if self.ext_track is not None:
            self.overlay.follow(self.video)
            self._update_subtitle(self.player.position())

    def _offset_text(self) -> str:
        sec = self.sub_offset / 1000
        if not self.sub_offset:  # (testo per il menu e l'indicatore)
            return "in pari"
        return f"{'dopo' if sec > 0 else 'prima'} di {abs(sec):.1f} s".replace(".", ",")

    def shift_subtitles(self, delta: int) -> None:
        """G anticipa, H ritarda: per i .srt fuori sincrono."""
        if self.ext_track is None:
            return
        self.sub_offset += delta
        self._update_subtitle(self.player.position())
        self._flash("💬", f"Sottotitoli {self._offset_text()}")

    def _update_subtitle(self, ms: int) -> None:
        if self.ext_track is not None:
            self.overlay.set_text(self.ext_track.text_at(ms - self.sub_offset))

    # ---------------------------------------------------------- stato
    def _on_position(self, ms: int) -> None:
        if not self.slider.isSliderDown():
            self.slider.setValue(ms)
        self.time_label.setText(fmt_time(ms))
        self._update_subtitle(ms)
        if self._remaining or not self.ends_label.text() or ms // 1000 % 15 == 0:
            self._update_ends()
        self._maybe_credits(ms)

    def _maybe_credits(self, ms: int) -> None:
        """Ai titoli di coda di un episodio parte il conto alla rovescia per il successivo."""
        duration = self.player.duration()
        if (self.movie.kind != "episode" or self._next_cancelled or self._next_timer.isActive()
                or duration < 5 * 60_000 or duration - ms > CREDITS_MS or ms < duration * 0.8):
            return
        nxt = self.next_movie()
        if nxt is None or nxt.kind != "episode":
            return
        self._countdown = NEXT_COUNTDOWN
        self._tick_next()
        self._next_timer.start()

    def _cancel_next(self) -> None:
        self._next_cancelled = True
        self._next_timer.stop()
        self.banner.hide()

    def _on_duration(self, ms: int) -> None:
        self.slider.setRange(0, ms)
        self._update_ends()

    def _update_ends(self) -> None:
        """La durata (o quanto manca) e a che ora finisce."""
        pos, dur = self.player.position(), self.player.duration()
        if not dur:
            self.total_label.setText("0:00")
            self.ends_label.setText("")
            return
        self.total_label.setText(f"−{fmt_time(dur - pos)}" if self._remaining else fmt_time(dur))
        self.ends_label.setText(f"finisce alle {ends_at(pos, dur, self.player.playbackRate() or 1.0)}")

    def _on_state(self, state) -> None:
        playing = state == QMediaPlayer.PlaybackState.PlayingState
        keep_awake(playing)  # mentre il film va, lo schermo non si spegne
        if playing:
            self._pause_timer.stop()
            self.osd.set_pause(None)
        elif state == QMediaPlayer.PlaybackState.PausedState:
            self._pause_timer.start()
        set_icon(self.play_btn, "pause" if playing else "play", theme.NIGHT.BG, size=24)

    def _on_status(self, status) -> None:
        if status in (QMediaPlayer.MediaStatus.LoadedMedia, QMediaPlayer.MediaStatus.BufferedMedia) \
                and self._resume_ms:
            ms, self._resume_ms = self._resume_ms, 0
            self.player.setPosition(ms)
            self._show_banner(f"Ripreso da {fmt_time(ms)}", "Ricomincia dall'inizio",
                              lambda: (self.player.setPosition(0), self.banner.hide()), timeout=9000)
        elif status == QMediaPlayer.MediaStatus.EndOfMedia:
            self._ended = True
            self._save()
            nxt = self.next_movie()
            if self._next_timer.isActive():
                pass  # il conto alla rovescia è già partito durante i titoli di coda
            elif nxt is not None and not self._next_cancelled:
                # la parte dopo di un film parte quasi subito; il prossimo episodio dopo un po'
                self._countdown = NEXT_COUNTDOWN if nxt.kind == "episode" else 3
                self._tick_next()
                self._next_timer.start()
            else:
                self._show_controls(keep=True)

    def _tick_next(self) -> None:
        nxt = self.next_movie()
        if nxt is None:
            self._next_timer.stop()
            return
        if self._countdown <= 0:
            self.play_next()
            return
        if nxt.kind == "episode":
            code = nxt.episode.code if nxt.episode and nxt.episode.code else nxt.display_title()
            if nxt.episode_title:
                code += f" · {nxt.episode_title}"
            text = f"Prossimo episodio: {code} tra {self._countdown} s"
        else:
            text = f"Il film continua: parte {split_part(nxt)} tra {self._countdown} s"
        self._show_banner(text, "Guarda ora", self.play_next,
                          "Annulla", self._cancel_next)
        self._countdown -= 1

    def _on_error(self, _error, message: str) -> None:
        self._show_banner("Questo file non si riesce a leggere con il lettore integrato"
                          + (f" ({message})" if message else "") + ".",
                          "Apri con il lettore esterno", self._external, timeout=0)
        self._show_controls(keep=True)

    def _show_banner(self, text: str, a: str, on_a, b: str = "", on_b=None, timeout: int = 0) -> None:
        self.banner_text.setText(text)
        for btn, label, slot in ((self.banner_a, a, on_a), (self.banner_b, b, on_b)):
            try:
                btn.clicked.disconnect()
            except (RuntimeError, TypeError):
                pass
            btn.setText(label)
            btn.setVisible(bool(label))
            if label and slot:
                btn.clicked.connect(slot)
        self.banner.show()
        if timeout:
            self._banner_timer.start(timeout)
        else:
            self._banner_timer.stop()

    # --------------------------------------------------- punto raggiunto
    def watched(self) -> bool:
        duration = self.player.duration()
        return self._ended or bool(duration and self.player.position() >= duration * WATCHED)

    def _save(self) -> None:
        duration = self.player.duration()
        if duration > 0:
            self.progress_changed.emit(self.movie, int(self.player.position()), int(duration), self.watched())

    # ------------------------------------------------- comandi che si nascondono
    def _show_controls(self, keep: bool = False) -> None:
        self.top.show()
        self.bar.show()
        self.unsetCursor()
        if keep or self.player.playbackState() != QMediaPlayer.PlaybackState.PlayingState:
            self._hide_timer.stop()
        else:
            self._hide_timer.start()

    def _hide_controls(self) -> None:
        if self._nav is not None:
            return
        if self.player.playbackState() == QMediaPlayer.PlaybackState.PlayingState and self.isFullScreen():
            self.top.hide()
            self.bar.hide()
            self.setCursor(Qt.CursorShape.BlankCursor)

    def eventFilter(self, obj: QObject, event: QEvent) -> bool:  # noqa: N802
        if obj is self and event.type() in (QEvent.Type.Move, QEvent.Type.Resize, QEvent.Type.Show,
                                            QEvent.Type.WindowStateChange) and self.ext_track is not None:
            QTimer.singleShot(0, lambda: self.overlay.follow(self.video))
        if obj is self.video and event.type() == QEvent.Type.Resize and self.ext_track is not None:
            QTimer.singleShot(0, lambda: self.overlay.follow(self.video))
        if (obj is self or obj is self.video) and event.type() in (QEvent.Type.Move, QEvent.Type.Resize) \
                and self.osd.isVisible():
            QTimer.singleShot(0, lambda: self.osd.follow(self.video))
        if obj is self.slider and event.type() == QEvent.Type.MouseMove:
            # il tempo sotto il mouse, sopra la barra
            x = int(event.position().x())
            value = QStyle.sliderValueFromPosition(self.slider.minimum(), self.slider.maximum(), x, self.slider.width())
            if self.slider.maximum() > 0:
                self.grabber.set_source(self.movie.path)
                self.grabber.request(value)
                self.preview.show_at(self.slider.mapToGlobal(QPoint(x, 0)), fmt_time(value))
            else:
                QToolTip.showText(self.slider.mapToGlobal(QPoint(x - 20, -42)), fmt_time(value), self.slider)
        if obj is self.slider and event.type() == QEvent.Type.Leave:
            self.preview.hide()
        if obj is self.slider and event.type() == QEvent.Type.MouseButtonPress \
                and event.button() == Qt.MouseButton.LeftButton:
            # un clic sulla barra porta proprio lì (non a scatti)
            x = int(event.position().x())
            value = QStyle.sliderValueFromPosition(self.slider.minimum(), self.slider.maximum(), x, self.slider.width())
            self.slider.setValue(value)
            self.player.setPosition(value)
        if obj is self.total_label and event.type() == QEvent.Type.MouseButtonPress:
            self._remaining = not self._remaining
            self._update_ends()
            return True
        if isinstance(obj, QWidget) and obj.window() is self and event.type() == QEvent.Type.MouseMove:
            self._show_controls()
            self._hide_pause()
        if isinstance(obj, QWidget) and obj.window() is self and event.type() == QEvent.Type.MouseButtonDblClick \
                and obj is not self.slider:
            self.toggle_fullscreen()
            return True
        return False

    # ----------------------------------------------- pulsanti con le frecce
    def nav_buttons(self) -> list[QPushButton]:
        order = (self.back_btn, self.play_btn, self.back10, self.fwd10, self.mute_btn, self.audio_btn,
                 self.subs_btn, self.speed_btn, self.next_btn, self.ext_btn, self.full_btn)
        return [b for b in order if not b.isHidden()]

    def _set_nav(self, index: int | None) -> None:
        buttons = self.nav_buttons()
        if index is not None:
            index = max(0, min(len(buttons) - 1, index))
        for i, b in enumerate(buttons):
            b.setProperty("navFocus", i == index)
            b.style().unpolish(b)
            b.style().polish(b)
        self._nav = index
        self._show_controls(keep=index is not None)

    def _nav_key(self, key) -> bool:
        """↑ entra nei pulsanti; ← → li scorrono; Invio li preme; ↓ o Esc tornano al video."""
        if self._nav is None:
            if key == Qt.Key.Key_Up:
                self._set_nav(1)  # parte da «pausa»
                return True
            return False
        if key == Qt.Key.Key_Left:
            self._set_nav(self._nav - 1)
        elif key == Qt.Key.Key_Right:
            self._set_nav(self._nav + 1)
        elif key in (Qt.Key.Key_Return, Qt.Key.Key_Enter, Qt.Key.Key_Space):
            buttons = self.nav_buttons()
            button = buttons[self._nav] if self._nav < len(buttons) else None
            if button is not None:
                button.click()
            if self._nav is not None:
                self._set_nav(self._nav)  # i pulsanti visibili possono essere cambiati
        elif key in (Qt.Key.Key_Down, Qt.Key.Key_Escape, Qt.Key.Key_Backspace):
            self._set_nav(None)
        else:
            return False
        return True

    def keyPressEvent(self, event) -> None:  # noqa: N802
        key = event.key()
        self._hide_pause()
        if self._nav_key(key):
            return
        shift = bool(event.modifiers() & Qt.KeyboardModifier.ShiftModifier)
        if key in (Qt.Key.Key_Space, Qt.Key.Key_K, Qt.Key.Key_MediaPlay, Qt.Key.Key_MediaTogglePlayPause):
            self.toggle_play()
        elif key == Qt.Key.Key_Left:
            self.seek(-(LONG_SEEK_MS if shift else SEEK_MS))
        elif key == Qt.Key.Key_Right:
            self.seek(LONG_SEEK_MS if shift else SEEK_MS)
        elif key == Qt.Key.Key_Up:
            self.change_volume(10)
        elif key == Qt.Key.Key_Down:
            self.change_volume(-10)
        elif Qt.Key.Key_0 <= key <= Qt.Key.Key_9:
            self.jump_to((key - Qt.Key.Key_0) / 10)
        elif key in (Qt.Key.Key_Minus, Qt.Key.Key_BracketLeft):
            self.step_speed(-1)
        elif key in (Qt.Key.Key_Plus, Qt.Key.Key_BracketRight):
            self.step_speed(1)
        elif key == Qt.Key.Key_M:
            self.toggle_mute()
        elif key in (Qt.Key.Key_F, Qt.Key.Key_F11):
            self.toggle_fullscreen()
        elif key == Qt.Key.Key_N:
            self.play_next()
        elif key == Qt.Key.Key_G:
            self.shift_subtitles(-SUB_STEP_MS)
        elif key == Qt.Key.Key_H:
            self.shift_subtitles(SUB_STEP_MS)
        elif key in (Qt.Key.Key_Escape, Qt.Key.Key_Backspace):
            self.close()
        else:
            super().keyPressEvent(event)
            return
        self._show_controls()

    def closeEvent(self, event) -> None:  # noqa: N802
        # prima si ferma tutto quello che si disegna sopra il video, poi il video
        QApplication.instance().removeEventFilter(self)
        for timer in (self._save_timer, self._next_timer, self._pause_timer, self._hide_timer, self._banner_timer):
            timer.stop()
        self.osd.shutdown()
        self.osd.close()
        self.preview.close()
        self.grabber.close()
        self.overlay.close()
        QToolTip.hideText()
        self._save()
        self.player.stop()
        keep_awake(False)
        QApplication.instance().removeEventFilter(self)
        super().closeEvent(event)
        self.closed.emit()
