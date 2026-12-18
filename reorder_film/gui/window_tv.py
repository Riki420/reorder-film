"""Ingresso e uscita dalla modalità TV (schermo intero, frecce e Invio)."""

from __future__ import annotations

from PySide6.QtWidgets import QMessageBox

from .. import APP_NAME
from ..organizer import MovieFile
from .home import build_sections
from .tv_mode import TvView, tv_rows


class TvMixin:
    tv_view: TvView | None = None

    def enter_tv(self) -> None:
        if self.tv_view is not None:
            return
        key = self.library.list_key if self._lists_ready() else None
        sections = build_sections(self.model.movies, self.proxy.content, self.lists, key)
        rows = tv_rows(self.model.movies, sections)
        if not rows:
            QMessageBox.information(self, APP_NAME, "Apri prima la collezione: la modalità TV mostra i tuoi "
                                                    "film e le tue serie a schermo intero.")
            return
        self._was_maximized = self.isMaximized()
        self.tv_view = TvView(rows, self.model.poster_pixmap, self.loader.request, self.centralWidget())
        self.tv_view.activated.connect(self._tv_activate)
        self.tv_view.closed.connect(self.exit_tv)
        self.loader.loaded.connect(self._tv_poster_loaded)
        self.showFullScreen()
        self.tv_view.show()
        self.tv_view.raise_()
        self.tv_view.setFocus()

    def exit_tv(self) -> None:
        tv, self.tv_view = self.tv_view, None
        if tv is None:
            return
        try:
            self.loader.loaded.disconnect(self._tv_poster_loaded)
        except (RuntimeError, TypeError):
            pass
        current = tv.current
        tv.hide()
        tv.deleteLater()
        if getattr(self, "_was_maximized", True):
            self.showMaximized()
        else:
            self.showNormal()
        if current is not None:
            self._show_detail(current)

    def _tv_activate(self, movie: MovieFile) -> None:
        """Invio in modalità TV: un film parte, una serie apre stagioni ed episodi."""
        if movie.series_rep:
            self.open_series(movie)
        else:
            self.play(movie)
        if self.tv_view is not None:
            self.tv_view.setFocus()

    def _tv_poster_loaded(self, key: str, _image) -> None:
        if self.tv_view is not None and not key.startswith("w92"):
            self.tv_view.update()
