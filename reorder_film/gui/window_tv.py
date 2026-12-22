"""Ingresso e uscita dalla modalità TV (schermo intero, frecce e Invio)."""

from __future__ import annotations

from collections import Counter

from PySide6.QtCore import QModelIndex
from PySide6.QtGui import QPixmap
from PySide6.QtWidgets import QMessageBox

from .. import APP_NAME
from ..organizer import MovieFile
from .helpers import film_key
from .home import build_sections
from .model import MovieFilter
from .saga_page import saga_entries
from .tv_mode import TvChoices, TvFilters, TvHooks, TvRow, TvView, result_rows, tv_rows
from .window_lists import FAVORITES, list_label


class TvMixin:
    tv_view: TvView | None = None

    def enter_tv(self) -> None:
        if self.tv_view is not None:
            return
        if self.detail_open():
            self.close_detail()
        if not self.model.movies:
            QMessageBox.information(self, APP_NAME, "Apri prima la collezione: la modalità TV mostra i tuoi "
                                                    "film e le tue serie a schermo intero.")
            return
        # si parte dai filtri della finestra; in TV si cambiano senza toccare quelli
        status = self.proxy.status
        period = self.proxy.period if self.proxy.period == "none" or self.proxy.period.startswith("d") else ""
        filters = TvFilters(text=self.search_edit.text(), content=self.proxy.content, genre=self.proxy.genre,
                            period=period, list=status[5:] if status.startswith("list:") else "")
        self._tv_filter = MovieFilter(self)
        self._tv_filter.setSourceModel(self.model)
        self._was_maximized = self.isMaximized()
        self.tv_view = TvView(self._tv_rows, self.model.poster_pixmap, self.loader.request, self.centralWidget(),
                              filters, self._tv_choices(),
                              text_scale=float(self.settings.extra.get("scala_testo", 1.0)),
                              hooks=TvHooks(
                                  is_favorite=lambda m: self._lists_ready() and self.in_list(FAVORITES, m),
                                  toggle_favorite=lambda m: self.toggle_favorite([m]),
                                  is_watched=lambda m: self.is_watched(m),
                                  toggle_watched=lambda m: self.set_watched([m], not self.is_watched(m)),
                                  progress=lambda m: self.progress_fraction(m),
                                  resume_ms=lambda m: self._resume_for(m),
                                  open_saga=self._tv_open_saga))
        self.tv_view.activated.connect(self._tv_activate)
        self.tv_view.trailer.connect(self.open_trailer)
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
        flt, self._tv_filter = getattr(self, "_tv_filter", None), None
        if flt is not None:
            flt.setSourceModel(None)
            flt.deleteLater()
        if getattr(self, "_was_maximized", True):
            self.showMaximized()
        else:
            self.showNormal()
        if current is not None:
            self._show_detail(current)

    def _tv_rows(self, f: TvFilters) -> list[TvRow]:
        """Senza ricerca né filtri: le righe della Home. Altrimenti i risultati."""
        movies = self.model.movies
        key = self.library.list_key if self._lists_ready() else None
        if not f.narrowed():
            return tv_rows(movies, build_sections(movies, f.content, self.lists, key,
                                                  continue_rows=self.continue_rows(), watched_when=self.watched_when,
                                                  file_watched=self._entry_watched))
        flt = self._tv_filter
        flt.set_lists(self.lists, key)
        flt.set_filters(text=f.text, content=f.content, genre=f.genre, period=f.period,
                        status=f"list:{f.list}" if f.list else "all", director="", quality="")
        found = [m for row, m in enumerate(movies) if flt.filterAcceptsRow(row, QModelIndex())]
        parts = [f"«{f.text.strip()}»"] if f.text.strip() else []
        parts += [x for x in (f.genre, f"Anni {f.period[1:]}" if f.period.startswith("d") else
                              "Anno sconosciuto" if f.period == "none" else "", f.list) if x]
        return result_rows(found, "Risultati  ·  " + "  ·  ".join(parts))

    def _tv_choices(self) -> TvChoices:
        """Generi, decenni e liste della collezione, con quanti titoli ha ognuno."""
        films: dict = {}
        for m in self.model.movies:
            if not (m.kind == "episode" and m.series_group and not m.series_rep):
                films.setdefault(film_key(m), m)
        genres = Counter(g for m in films.values() for g in m.genres())
        decades = Counter((m.display_year() or 0) // 10 * 10 for m in films.values())
        period = [("Tutti gli anni", "")]
        period += [(f"Anni {d}  ({n})", f"d{d}") for d, n in sorted(decades.items(), reverse=True) if d]
        if decades.get(0):
            period.append((f"Anno sconosciuto  ({decades[0]})", "none"))
        lists = [("Nessuna lista", "")]
        lists += [(list_label(name), name) for name, items in self.lists.items() if items or name == FAVORITES]
        return TvChoices(genre=[("Tutti i generi", "")] + [(f"{g}  ({n})", g) for g, n in sorted(genres.items())],
                         period=period, list=lists, shorts=any(m.is_short for m in films.values()))

    def _tv_activate(self, movie: MovieFile) -> None:
        """Invio in modalità TV: un film parte, una serie apre stagioni ed episodi."""
        if movie.series_rep:
            self.open_series(movie)
        else:
            self.play(movie)
        if self.tv_view is not None:
            self.tv_view.setFocus()

    def _tv_poster_loaded(self, key: str, image) -> None:
        tv = self.tv_view
        if tv is None or key.startswith("w92"):
            return
        if key in tv.wanted and not image.isNull():  # le locandine della saga che non hai
            tv.wanted.discard(key)
            tv.image_loaded(key, QPixmap.fromImage(image))
            return
        tv.update()

    def _tv_open_saga(self, movie: MovieFile) -> None:
        """«La saga» nella scheda grande: la saga a tutto schermo (scaricata la prima volta)."""
        def show(info: dict) -> None:
            if self.tv_view is not None:
                self.tv_view.show_saga(info, saga_entries(info, self._owned_cards(False), self.is_watched))
        self._fetch_saga(movie, show)
