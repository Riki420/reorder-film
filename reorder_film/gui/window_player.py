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

    # ------------------------------------------------------------------ visti
    def _entry_watched(self, movie: MovieFile) -> float | None:
        """Quando è stato visto il file (o, per un film in più parti, una parte dopo)."""
        key = self._progress_key(movie)
        keys = [key]
        part = split_part(movie)
        if part:
            base = key.rsplit(":cd", 1)[0]
            keys = [f"{base}:cd{n}" for n in range(part, part + 6)]
        times = [e[2] for k in keys if (e := self.watch_progress.get(k)) and e[3]]
        return max(times) if times else None

    def watched_when(self, movie: MovieFile) -> float | None:
        """Per una serie: quando è stato visto l'ultimo episodio, se li hai visti tutti."""
        if movie.series_rep and movie.series_group:
            times = [self._entry_watched(e) for e in movie.series_group]
            return max(times) if times and all(times) else None
        return self._entry_watched(movie)

    def is_watched(self, movie: MovieFile) -> bool:
        return self.watched_when(movie) is not None

    def set_watched(self, movies: list[MovieFile], watched: bool) -> None:
        """Dal tasto destro: segna come visto o da vedere (anche tutta una serie, o tutte
        le parti di un film)."""
        files: list[MovieFile] = []
        for m in movies:
            if m.series_rep and m.series_group:
                files.extend(m.series_group)
            elif split_part(m):
                files.extend(episode_playlist(m, self.model.movies))
            else:
                files.append(m)
        keys = list(dict.fromkeys(self._progress_key(m) for m in files))
        now = time.time()
        for key in keys:
            if watched:
                old = self.watch_progress.get(key)
                self.watch_progress[key] = (old[1] if old else 0, old[1] if old else 0, now, True)
            else:
                self.watch_progress.pop(key, None)
        if self._lists_ready():
            if watched:
                for key in keys:
                    pos, dur, _w, _v = self.watch_progress[key]
                    self.library.set_progress(key, pos, dur, True)
            else:
                self.library.clear_progress(keys)
        self.proxy.invalidateFilter()
        self._home_dirty = True
        self._refresh_home()
        self.grid.viewport().update()
        what = "visto" if watched else "da vedere"
        title = movies[0].display_title() if len(movies) == 1 else f"{len(movies)} titoli"
        self.progress_label.setText(f"{title}: segnato come {what}")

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
        if self.proxy.status in ("watched", "unwatched"):
            self.proxy.invalidateFilter()

    # ------------------------------------------------------------ apertura
    def _play_internal(self, movie: MovieFile) -> None:
        if self._player is not None:
            self._player.close()
        playlist = episode_playlist(movie, self.model.movies)
        player = PlayerWindow(movie, self._resume_for(movie), playlist, resume_of=self._resume_for,
                              volume=int(self.settings.extra.get("volume_lettore", 90)),
                              subtitle_style=self.settings.extra.get("sottotitoli"))
        player.volume_changed.connect(lambda v: self.settings.extra.__setitem__("volume_lettore", int(v)))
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
        try:
            self.settings.save()  # il volume scelto vale anche la prossima volta
        except OSError:
            pass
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

