"""Lettore video integrato (QtMultimedia, con FFmpeg dentro).

A schermo intero, con la barra dei comandi che si nasconde da sola; riprende da dove eri
rimasto, sceglie da solo audio italiano (o i sottotitoli italiani), passa all'episodio
successivo e, se un file non si legge, propone il lettore esterno."""

from __future__ import annotations

from PySide6.QtCore import QEvent, QLocale, QObject, QPoint, QRect, Qt, QTimer, QUrl, Signal
from PySide6.QtGui import QAction, QColor, QFont, QFontMetrics, QPainter, QPainterPath, QPen
from PySide6.QtMultimedia import QAudioOutput, QMediaMetaData, QMediaPlayer
from PySide6.QtMultimediaWidgets import QVideoWidget
from PySide6.QtWidgets import (QApplication, QFrame, QHBoxLayout, QLabel, QMenu, QPushButton, QSlider, QVBoxLayout,
                               QWidget)

from ..organizer import MovieFile, split_part
from ..subtitles import SubtitleFile, SubtitleTrack, find_subtitles, read_srt
from . import theme
from .frost import glass_menu
from .helpers import film_key
from .icons import set_icon, spaced
from .power import keep_awake

SEEK_MS = 10_000          # ← → avanti e indietro
HIDE_MS = 2800            # i comandi spariscono dopo un po' che il mouse è fermo
SAVE_MS = 10_000          # ogni quanto si salva il punto raggiunto
RESUME_MIN_MS = 60_000    # si riprende solo dopo almeno un minuto…
WATCHED = 0.93            # …e prima della fine (oltre il 93% è «visto»)
NEXT_COUNTDOWN = 10       # secondi prima dell'episodio successivo
CREDITS_MS = 45_000       # negli ultimi 45 s di un episodio (i titoli di coda) parte già il conto alla rovescia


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
        self.hide()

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
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        font = QFont("Segoe UI")
        font.setPixelSize(max(20, self.height() // 22))
        font.setWeight(QFont.Weight.DemiBold)
        fm = QFontMetrics(font)
        lines = self.text.split("\n")
        line_h = fm.height()
        y = self.height() - int(self.height() * 0.08) - line_h * len(lines)
        for line in lines:
            path = QPainterPath()
            x = (self.width() - fm.horizontalAdvance(line)) / 2
            path.addText(x, y + fm.ascent(), font, line)
            p.strokePath(path, QPen(QColor(0, 0, 0, 230), max(4, font.pixelSize() // 6),
                                    Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin))
            p.fillPath(path, QColor("#ffffff"))
            y += line_h
        p.end()


class PlayerWindow(QWidget):
    progress_changed = Signal(object, int, int, bool)  # film, posizione, durata, visto
    external_requested = Signal(object)                # film: apri con il lettore esterno
    closed = Signal()

    def __init__(self, movie: MovieFile, resume_ms: int = 0, playlist: list[MovieFile] | None = None,
                 resume_of=None, parent: QWidget | None = None):
        super().__init__(parent, Qt.WindowType.Window)
        self.setObjectName("playerWindow")
        self.setWindowTitle("Reorder Film · Lettore")
        self.setStyleSheet("QWidget#playerWindow { background: #000; }")
        self.playlist = playlist or [movie]
        self.movie = movie
        self._resume_of = resume_of or (lambda _m: 0)
        self._resume_ms = resume_ms
        self._countdown = 0
        self._ended = False

        self.player = QMediaPlayer(self)
        self.audio = QAudioOutput(self)
        self.audio.setVolume(0.9)
        self.player.setAudioOutput(self.audio)
        self.video = QVideoWidget(self)
        self.video.setStyleSheet("background: #000;")
        self.player.setVideoOutput(self.video)
        self.overlay = SubtitleOverlay(self)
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
        set_icon(self.back_btn, "left", theme.TEXT, size=22)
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
        seek_row.addWidget(self.time_label)
        seek_row.addWidget(self.slider, 1)
        seek_row.addWidget(self.total_label)
        outer.addLayout(seek_row)
        buttons = QHBoxLayout()
        buttons.setSpacing(6)
        self.play_btn = self._icon_btn("play", "Pausa / riprendi (Spazio)", self.toggle_play, size=24)
        self.back10 = self._icon_btn("undo", "Indietro di 10 secondi (←)", lambda: self.seek(-SEEK_MS))
        self.fwd10 = self._icon_btn("right", "Avanti di 10 secondi (→)", lambda: self.seek(SEEK_MS))
        for b in (self.play_btn, self.back10, self.fwd10):
            buttons.addWidget(b)
        buttons.addSpacing(10)
        self.mute_btn = self._icon_btn("audio", "Muto (M)", self.toggle_mute)
        buttons.addWidget(self.mute_btn)
        self.volume = QSlider(Qt.Orientation.Horizontal, objectName="playerSlider")
        self.volume.setRange(0, 100)
        self.volume.setValue(90)
        self.volume.setFixedWidth(110)
        self.volume.valueChanged.connect(lambda v: self.audio.setVolume(v / 100))
        buttons.addWidget(self.volume)
        buttons.addStretch(1)
        self.audio_btn = QPushButton("Audio", objectName="playerText")
        set_icon(self.audio_btn, "audio", theme.TEXT)
        self.audio_btn.clicked.connect(lambda: self._tracks_menu(self.audio_btn, audio=True))
        self.subs_btn = QPushButton("Sottotitoli", objectName="playerText")
        set_icon(self.subs_btn, "subtitles", theme.TEXT)
        self.subs_btn.clicked.connect(lambda: self._tracks_menu(self.subs_btn, audio=False))
        self.next_btn = QPushButton("Prossimo episodio", objectName="playerText")
        set_icon(self.next_btn, "right", theme.TEXT)
        self.next_btn.setToolTip("Episodio successivo (N)")
        self.next_btn.clicked.connect(self.play_next)
        self.ext_btn = QPushButton("Lettore esterno", objectName="playerText")
        set_icon(self.ext_btn, "external", theme.TEXT)
        self.ext_btn.setToolTip("Apri questo file con il lettore di Windows (per esempio VLC)")
        self.ext_btn.clicked.connect(self._external)
        self.full_btn = self._icon_btn("tv", "Schermo intero (F)", self.toggle_fullscreen)
        for b in (self.audio_btn, self.subs_btn, self.next_btn, self.ext_btn, self.full_btn):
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
        self.setMouseTracking(True)
        QApplication.instance().installEventFilter(self)
        self.load(movie, resume_ms)

    def _icon_btn(self, name: str, tip: str, slot, size: int = 20) -> QPushButton:
        b = QPushButton("", objectName="playerIcon")
        set_icon(b, name, theme.TEXT, size=size)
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
    def toggle_play(self) -> None:
        if self.player.playbackState() == QMediaPlayer.PlaybackState.PlayingState:
            self.player.pause()
            self._save()
        else:
            self.player.play()

    def seek(self, delta: int) -> None:
        self.player.setPosition(max(0, min(self.player.duration() or 0, self.player.position() + delta)))
        self._show_controls()

    def toggle_mute(self) -> None:
        self.audio.setMuted(not self.audio.isMuted())
        set_icon(self.mute_btn, "x" if self.audio.isMuted() else "audio", theme.TEXT)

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
        if not self.sub_offset:
            return "in pari"
        return f"{'dopo' if sec > 0 else 'prima'} di {abs(sec):.1f} s".replace(".", ",")

    def shift_subtitles(self, delta: int) -> None:
        """G anticipa, H ritarda: per i .srt fuori sincrono."""
        if self.ext_track is None:
            return
        self.sub_offset += delta
        self._update_subtitle(self.player.position())
        self._show_banner(f"Sottotitoli {self._offset_text()}", "", None, timeout=2500)

    def _update_subtitle(self, ms: int) -> None:
        if self.ext_track is not None:
            self.overlay.set_text(self.ext_track.text_at(ms - self.sub_offset))

    # ---------------------------------------------------------- stato
    def _on_position(self, ms: int) -> None:
        if not self.slider.isSliderDown():
            self.slider.setValue(ms)
        self.time_label.setText(fmt_time(ms))
        self._update_subtitle(ms)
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
        self.total_label.setText(fmt_time(ms))

    def _on_state(self, state) -> None:
        playing = state == QMediaPlayer.PlaybackState.PlayingState
        keep_awake(playing)  # mentre il film va, lo schermo non si spegne
        set_icon(self.play_btn, "pause" if playing else "play", theme.TEXT, size=24)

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
        if isinstance(obj, QWidget) and obj.window() is self and event.type() == QEvent.Type.MouseMove:
            self._show_controls()
        if isinstance(obj, QWidget) and obj.window() is self and event.type() == QEvent.Type.MouseButtonDblClick \
                and obj is not self.slider:
            self.toggle_fullscreen()
            return True
        return False

    # ----------------------------------------------- pulsanti con le frecce
    def nav_buttons(self) -> list[QPushButton]:
        order = (self.back_btn, self.play_btn, self.back10, self.fwd10, self.mute_btn, self.audio_btn,
                 self.subs_btn, self.next_btn, self.ext_btn, self.full_btn)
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
        if self._nav_key(key):
            return
        if key in (Qt.Key.Key_Space, Qt.Key.Key_K, Qt.Key.Key_MediaPlay, Qt.Key.Key_MediaTogglePlayPause):
            self.toggle_play()
        elif key == Qt.Key.Key_Left:
            self.seek(-SEEK_MS)
        elif key == Qt.Key.Key_Right:
            self.seek(SEEK_MS)
        elif key == Qt.Key.Key_Up:
            self.volume.setValue(self.volume.value() + 10)
        elif key == Qt.Key.Key_Down:
            self.volume.setValue(self.volume.value() - 10)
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
        self._save()
        self._save_timer.stop()
        self._next_timer.stop()
        self.player.stop()
        self.overlay.close()
        keep_awake(False)
        QApplication.instance().removeEventFilter(self)
        super().closeEvent(event)
        self.closed.emit()
