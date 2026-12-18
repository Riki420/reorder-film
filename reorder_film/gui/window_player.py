"""Il lettore integrato nella finestra: apertura, punto raggiunto, «Continua a guardare»."""

from __future__ import annotations

import time

from ..organizer import MovieFile, split_part
from .player import PlayerWindow, episode_playlist, resume_point


class PlayerMixin:
    _player: PlayerWindow | None = None

    # ------------------------------------------------------- punto raggiunto
    def _progress_key(self, movie: MovieFile) -> str:
        """Resta uguale anche se il file viene rinominato o spostato: l'ID di TMDb (più
        stagione ed episodio per le serie), altrimenti il percorso."""
        base = self.library.list_key(movie) if self._lists_ready() else None
        base = base or f"file:{str(movie.path).lower()}"
        if movie.kind == "episode":
            code = movie.episode.code if movie.episode and movie.episode.code else movie.path.name.lower()
            base += f":{code}"
        part = split_part(movie)
        if part:
            base += f":cd{part}"
        return base

    def _load_progress(self) -> None:
        self.watch_progress = self.library.progress() if self._lists_ready() else {}

    def _resume_for(self, movie: MovieFile) -> int:
        return resume_point(self.watch_progress.get(self._progress_key(movie)))

    def progress_fraction(self, movie: MovieFile) -> float | None:
        """Quanto è stato visto (per la barretta sulla locandina); 1.0 = visto."""
        entry = self.watch_progress.get(self._progress_key(movie))
        if not entry:
            return None
        position, duration, _when, watched = entry
        if watched:
            return 1.0
        return min(1.0, position / duration) if duration else None

    def continue_rows(self) -> list[int]:
        """Righe del modello per «Continua a guardare»: iniziati e non finiti, dal più
        recente; per una serie solo l'ultimo episodio guardato."""
        found: list[tuple[float, int]] = []
        seen_series: set = set()
        for row, m in enumerate(self.model.movies):
            entry = self.watch_progress.get(self._progress_key(m))
            if not entry or not resume_point(entry):
                continue
            found.append((entry[2], row))
        rows = []
        for _when, row in sorted(found, reverse=True):
            m = self.model.movies[row]
            series = m.match.tmdb_id if m.kind == "episode" and m.match else None
            if series is not None:
                if series in seen_series:
                    continue
                seen_series.add(series)
            rows.append(row)
        return rows

    def _save_progress(self, movie: MovieFile, position: int, duration: int, watched: bool) -> None:
        key = self._progress_key(movie)
        self.watch_progress[key] = (position, duration, time.time(), watched)
        if self._lists_ready():
            self.library.set_progress(key, position, duration, watched)
        self._home_dirty = True

    # ------------------------------------------------------------ apertura
    def _play_internal(self, movie: MovieFile) -> None:
        if self._player is not None:
            self._player.close()
        playlist = episode_playlist(movie)
        player = PlayerWindow(movie, self._resume_for(movie), playlist, resume_of=self._resume_for)
        player.setWindowIcon(self.windowIcon())
        player.progress_changed.connect(self._save_progress)
        player.external_requested.connect(self._play_external)
        player.closed.connect(self._on_player_closed)
        self._player = player
        player.showFullScreen()
        player.activateWindow()
        self.progress_label.setText(f"▶  In proiezione: {movie.display_title()}")

    def _on_player_closed(self) -> None:
        self._player = None
        self._home_dirty = True
        if self._in_home():
            self._refresh_home()
        self.grid.viewport().update()
        if self.detail_open():
            self._show_detail(self._detail_movie)
        tv = getattr(self, "tv_view", None)
        if tv is not None:
            self.activateWindow()
            tv.setFocus()

