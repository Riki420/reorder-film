"""Azioni sui singoli titoli: ricerca manuale, genere, serie, riproduzione, menu, eliminazione."""

from __future__ import annotations

import os
import subprocess
import time

from PySide6.QtCore import QModelIndex, Qt, QUrl
from PySide6.QtGui import QDesktopServices
from PySide6.QtWidgets import QAbstractItemView, QApplication, QMenu, QMessageBox

from .. import APP_NAME, organizer, trash
from ..config import cache_dir
from ..organizer import MovieFile, split_part
from ..parser import parse_episode
from . import theme
from .cleanup_dialog import CleanupDialog
from .dialogs import DEFAULT_GENRES, GenreDialog, ManualSearchDialog
from .helpers import expand_series, human_size, trailer_url
from .frost import glass_menu
from .icons import icon
from .player import episode_playlist
from .series_dialog import SeriesDialog
from .tonight import TonightDialog, candidates
from .transfer_dialog import TransferDialog
from .workers import AnalyzeWorker


class ActionsMixin:
    def manual_search(self, movie: MovieFile | None) -> None:
        """Cerca: film oppure serie TV. Un file solo si può far diventare episodio (con
        stagione ed episodio) o film; una serie intera si corregge tutta insieme."""
        if movie is None or self.busy or not self.client:
            return
        group = movie.series_group if movie.kind == "episode" and movie.series_group else [movie]
        whole_series = movie.kind == "episode" and len(group) > 1
        known = {m.match.tmdb_id: m.match for m in self.model.movies if m.kind == "episode" and m.match}
        dlg = ManualSearchDialog(movie, self.client, self.loader, self,
                                 media="tv" if movie.kind == "episode" else "movie",
                                 pick_episode=not whole_series, allow_film=not whole_series, known_shows=known)
        if not dlg.exec():
            return
        if dlg.cleared:
            for m in group:
                m.match = None
                m.status = "Non trovato"
                m.episode_title = None
        elif dlg.chosen and dlg.media == "tv" and dlg.season is not None:
            self._make_episode(movie, known.get(dlg.chosen.tmdb_id, dlg.chosen), dlg.season,
                               dlg.episode_num, dlg.episode_name)
        elif dlg.chosen and dlg.media == "tv":
            for m in group:  # una serie si corregge tutta insieme
                m.match = dlg.chosen
                m.status = "Riconosciuto"
                m.manual_title = m.manual_year = None  # TMDb ora sa cos'è
            self._load_episode_titles(group)
        elif dlg.chosen:
            self._make_film(movie, dlg.chosen)
        if dlg.chosen and not dlg.cleared:
            organizer.remember_manual(group)
        self._after_movie_edit(group)

    def _make_episode(self, movie: MovieFile, show, season: int, number: int, name: str | None) -> None:
        """Il file diventa l'episodio scelto (anche se era un film o il nome non lo dice)."""
        movie.match = show
        movie.status = "Riconosciuto"
        movie.manual_kind, movie.manual_season, movie.manual_episode = "episode", season, number
        movie.manual_title, movie.manual_year = show.title, show.year  # la serie, per ritrovarla
        organizer.apply_manual_kind(movie)
        if not hasattr(show, "episode_order"):
            show.episode_order = self._series_prefs().get(show.tmdb_id, "tmdb")
        try:
            self.client.fill_collection(show)  # generi, ideatori, trailer della serie
        except Exception:  # noqa: BLE001 - offline: restano i dati della ricerca
            pass
        movie.episode_title = None
        organizer.assign_episode_titles([movie])
        if movie.episode_title is None and name and not organizer.is_generic_title(name):
            movie.episode_title = name

    def _make_film(self, movie: MovieFile, film) -> None:
        """Il file diventa il film scelto (anche se sembrava un episodio)."""
        was_episode = movie.kind == "episode"
        movie.manual_title = movie.manual_year = None
        # se il nome o le cartelle dicono «episodio» bisogna ricordare che è un film; in una
        # raccolta numerata, che lo ha scelto l'utente (altrimenti l'analisi lo ricontrolla)
        movie.manual_kind = "film" if (was_episode or parse_episode(movie.path, self.root)
                                         or organizer.in_numbered_set(movie)) else None
        movie.manual_season = movie.manual_episode = None
        organizer.apply_manual_kind(movie)
        movie.match = film
        movie.status = "Riconosciuto"

    def tonight(self) -> None:
        """«Cosa guardo stasera?»: tre proposte a caso tra i titoli filtrati."""
        if not self.model.movies:
            return
        pool = candidates(self.model.movies, lambda row: self.proxy.filterAcceptsRow(row, QModelIndex()))
        if not pool:
            QMessageBox.information(self, APP_NAME, "Nessun titolo con questi filtri: prova ad azzerarli.")
            return
        if not self.proxy.content and not self.proxy.genre:
            pool = [m for m in pool if not m.is_short] or pool   # una serata non è un corto da 7 minuti
        active = [combo.currentText() for combo in (self.genre_combo, self.director_combo, self.period_combo,
                                                    self.quality_combo, self.status_combo)
                  if combo.currentIndex() > 0]
        if self.proxy.content:
            active.insert(0, {"film": "solo film", "short": "solo corti"}.get(self.proxy.content, "solo serie TV"))
        if self.proxy.text:
            active.append(f"«{self.proxy.text}»")
        noun = "titolo" if len(pool) == 1 else "titoli"
        context = f"Proposte a caso tra {len(pool)} {noun}" + (f"  ·  {', '.join(active)}" if active else
                                                                 "  ·  scegli un genere o un decennio per restringere")
        TonightDialog(pool, context, self.model.poster_pixmap, self.loader, self._activate,
                      self.open_detail, self).exec()

    def _load_episode_titles(self, group: list[MovieFile]) -> None:
        """Dopo aver scelto la serie a mano: saga/ideatori e titoli degli episodi."""
        show = group[0].match
        try:
            self.client.fill_collection(show)
            for season in {m.episode.season for m in group if m.episode and m.episode.season is not None}:
                listing = self.client.season_episodes(show, season) or []
                titles = {num: name for num, name, _ in listing}
                for m in group:
                    if m.episode and m.episode.season == season and m.episode.episodes:
                        m.episode_title = titles.get(m.episode.episodes[0])
        except Exception:  # noqa: BLE001 - offline o TMDb non risponde: restano senza titoli
            pass

    def edit_genre(self, movies: list[MovieFile]) -> None:
        movies = expand_series([m for m in movies if m is not None])
        if not movies or self.busy:
            return
        dlg = GenreDialog(movies, self._genre_choices(), self)
        if not dlg.exec():
            return
        for m in movies:
            if dlg.reset_genre:
                m.manual_genre = None
                continue
            if dlg.result_genre:
                # se coincide con quello di TMDb non serve ricordarlo come scelta manuale
                m.manual_genre = None
                if not m.match or m.genre() != dlg.result_genre:  # (uguale a quello di TMDb: niente da ricordare)
                    m.manual_genre = dlg.result_genre
            if dlg.editable_identity:
                m.manual_title = dlg.result_title
                m.manual_year = dlg.result_year if dlg.result_title else None
        organizer.remember_manual(movies)
        self._after_movie_edit(movies)

    def _after_movie_edit(self, movies: list[MovieFile]) -> None:
        if self.library is not None and self.library.available:
            self.library.save(movies)
            self.library.forget(movies)
        ids = {id(m) for m in movies}
        for row, m in enumerate(self.model.movies):
            if id(m) in ids:
                self.model.movie_changed(row)
        self._refresh_genres()
        self._update_stats()
        self._replan()
        self._refresh_home()  # un film diventato episodio (o viceversa) cambia scheda
        self._show_detail(self._current_movie())

    def _genre_choices(self) -> list[str]:
        names = set(DEFAULT_GENRES)
        if self.client and self.client._genres:
            names |= set(self.client._genres.values())
        names |= {m.genre() for m in self.model.movies if m.genre()}
        return sorted(names, key=str.lower)

    def _selected_movies(self) -> list[MovieFile]:
        if self._in_home():
            return [self.home.current_movie] if self.home.current_movie else []
        view = self._current_view()
        rows = sorted({i.row() for i in view.selectionModel().selectedIndexes()})
        movies = [self._movie_at(self.proxy.index(r, 0)) for r in rows]
        movies = [m for m in movies if m is not None]
        if not movies and self._current_movie():
            movies = [self._current_movie()]
        return movies

    def _toggle_all(self, checked: bool) -> None:
        for r in range(self.proxy.rowCount()):
            src = self.proxy.mapToSource(self.proxy.index(r, 0))
            self.model.movies[src.row()].selected = checked
        self.model.refresh_all([Qt.ItemDataRole.CheckStateRole])

    def _toggle_current(self) -> None:
        view = self._current_view()
        rows = {i.row() for i in view.selectionModel().selectedIndexes()} or {view.currentIndex().row()}
        for r in rows:
            if r < 0:
                continue
            idx = self.proxy.index(r, 0)
            movie = self._movie_at(idx)
            if movie:
                self.proxy.setData(idx, Qt.CheckState.Unchecked if movie.selected else Qt.CheckState.Checked,
                                   Qt.ItemDataRole.CheckStateRole)

    def _apply_search(self) -> None:
        if self.search_edit.text().strip():
            self._leave_home_for_results()
        self.proxy.set_filters(text=self.search_edit.text())

    def _activate(self, movie: MovieFile | None) -> None:
        """Doppio clic, Invio o ▶ su una locandina: un film parte, una serie apre la sua
        scheda con stagioni ed episodi."""
        if movie is not None and movie.series_rep and self.proxy.cards:
            self.open_series(movie)
        else:
            self.play(movie)

    def open_series(self, movie: MovieFile | None) -> None:
        if movie is None:
            return
        rep = next((m for m in movie.series_group if m.series_rep), movie) if movie.series_group else movie
        if getattr(self, "tv_view", None) is None and self.proxy.cards:
            # nel Cineportale stagioni ed episodi sono dentro la scheda della serie
            self.open_detail(rep)
            return
        dialog = SeriesDialog(rep, self.model.poster_pixmap(rep), self.play, self.open_trailer, self,
                              on_order=lambda order: self.set_episode_order(rep, order))

        def poster_arrived(*_args) -> None:
            pm = self.model.poster_pixmap(rep)
            if pm is not None:
                dialog.set_poster(pm)

        self.loader.loaded.connect(poster_arrived)
        try:
            dialog.exec()
        finally:
            self.loader.loaded.disconnect(poster_arrived)

    def _series_prefs(self) -> dict[int, str]:
        prefs = {int(k): v for k, v in self.settings.extra.get("ordine_episodi", {}).items()}
        if self.library is not None and self.library.available:
            prefs.update(self.library.series_prefs())
        return prefs

    def _apply_series_prefs(self) -> None:
        """Numerazione scelta per ogni serie (TMDb o italiana) e titoli degli episodi."""
        prefs = self._series_prefs()
        for group in organizer.mark_series(self.model.movies).values():
            show = group[0].match
            if show is None:
                continue
            show.episode_order = prefs.get(show.tmdb_id, "tmdb")
            if show.episode_order != "tmdb":
                organizer.assign_episode_titles(group)

    def set_episode_order(self, rep: MovieFile, order: str) -> None:
        """Dalla scheda della serie: numerazione TMDb o italiana. Ricorda la scelta (anche
        nell'archivio sull'hard disk) e ricalcola titoli e nomi dei file."""
        show = rep.match
        if show is None:
            return
        show.episode_order = order
        self.settings.extra.setdefault("ordine_episodi", {})[str(show.tmdb_id)] = order
        self.settings.save()
        if self.library is not None and self.library.available:
            self.library.set_series_pref(show.tmdb_id, order)
        organizer.assign_episode_titles(rep.series_group or [rep])
        self._after_movie_edit(rep.series_group or [rep])

    def play(self, movie: MovieFile | None) -> None:
        """Guarda il film: con il lettore integrato o, se scelto nelle Impostazioni, con
        quello predefinito di Windows."""
        if movie is None:
            return
        if self.busy and not isinstance(self.worker, AnalyzeWorker):
            # mentre si spostano i file, un film aperto resterebbe bloccato
            QMessageBox.information(self, APP_NAME, "Attendi la fine dell'operazione, poi potrai guardare il film.")
            return
        if movie.elsewhere and not movie.path.exists():
            QMessageBox.information(
                self, APP_NAME,
                f"«{movie.display_title()}» è sul disco «{movie.elsewhere}».\n\nCollegalo al PC e premi Guarda di nuovo "
                "(se Windows gli ha dato un'altra lettera, apri la sua cartella con «Analizza»).")
            return
        if not movie.path.exists():
            QMessageBox.warning(
                self, APP_NAME,
                f"Non trovo più il file:\n{movie.path}\n\nForse è stato spostato o rinominato da fuori. "
                "Premi «Analizza» per aggiornare l'elenco.",
            )
            return
        # due richieste ravvicinate (doppio clic): il film si apre una volta sola
        now = time.monotonic()
        if self._last_play == (str(movie.path), ) and now - self._last_play_at < 1.5:
            return
        self._last_play, self._last_play_at = (str(movie.path), ), now
        if self.settings.extra.get("lettore_esterno"):
            self._play_external(movie)
        else:
            self._play_internal(movie)

    def _play_external(self, movie: MovieFile | None) -> None:
        """Apre il file con il lettore predefinito di Windows (VLC, Film e TV…)."""
        if movie is None:
            return
        try:
            os.startfile(str(movie.path))  # noqa: S606 - lettore predefinito dell'utente
        except OSError as exc:
            QMessageBox.warning(
                self, APP_NAME,
                "Windows non sa con quale programma aprire questo file "
                f"({movie.path.suffix}).\n\nInstalla un lettore come VLC (gratuito) e riprova.\n\n"
                f"Dettagli: {exc}",
            )
            return
        self.progress_label.setText(f"▶  In proiezione: {movie.display_title()}")

    def _reveal(self, movie: MovieFile | None) -> None:
        if movie and movie.path.exists():
            subprocess.Popen(["explorer", "/select,", str(movie.path)])  # noqa: S603,S607

    def _styled_menu(self) -> QMenu:
        menu = glass_menu(QMenu(self))
        menu.setStyleSheet(
            "QMenu { background: rgba(28, 28, 38, 236); border: 1px solid rgba(255, 255, 255, 30); "
            "border-radius: 10px; padding: 6px; }"
            f"QMenu::item {{ padding: 7px 18px; border-radius: 6px; }}"
            f"QMenu::item:selected {{ background: {theme.SURFACE_3}; color: {theme.GOLD}; }}"
        )
        return menu

    def _lists_menu_at(self, button, movies: list[MovieFile] | None = None) -> None:
        """Il tasto «Liste» della scheda: lo stesso menu del tasto destro."""
        movies = [m for m in (movies if movies is not None else self._selected_movies()) if m is not None]
        if not movies:
            return
        menu = self._styled_menu()
        self._add_list_actions(menu, movies)
        menu.exec(button.mapToGlobal(button.rect().bottomLeft()))

    def _context_menu(self, view: QAbstractItemView, pos) -> None:
        idx = view.indexAt(pos)
        movie = self._movie_at(idx)
        if not movie:
            return
        menu = self._styled_menu()
        chosen = self._selected_movies()
        if movie not in chosen:
            chosen = [movie]
        label = "Cambia genere…" if len(chosen) == 1 else f"Cambia genere a {len(chosen)} titoli…"
        if len(chosen) == 1 and not movie.match:
            label = "Lo conosco: titolo e genere a mano…"
        # il film si avvia solo dalla scheda: qui la si apre
        menu.addAction(icon("info", theme.TEXT), "Apri la scheda", lambda: self.open_detail(movie))
        if movie.series_rep and self.proxy.cards:
            menu.addAction(icon("tv", theme.TEXT), "Stagioni ed episodi…", lambda: self.open_series(movie))
        else:
            menu.addAction(icon("external", theme.TEXT), "Apri con il lettore esterno",
                           lambda: self._play_external(movie))
        if movie.match or movie.manual_title:
            menu.addAction(icon("play-circle", theme.TEXT), "Trailer", lambda: self.open_trailer(movie))
        seen = all(self.is_watched(m) for m in chosen)
        menu.addAction(icon("check", theme.TEXT), "Segna come da vedere" if seen else "Segna come visto",
                       lambda: self.set_watched(chosen, not seen))
        menu.addSeparator()
        self._add_list_actions(menu, chosen)
        menu.addSeparator()
        menu.addAction(icon("tag", theme.TEXT), label, lambda: self.edit_genre(chosen))
        menu.addAction(icon("search", theme.TEXT),
                       "Cerca la serie giusta…" if movie.kind == "episode" else "Cerca il film o la serie giusta…",
                       lambda: self.manual_search(movie))
        menu.addAction("Escludi dall'operazione" if movie.selected else "Includi nell'operazione",
                       lambda: self.proxy.setData(self.proxy.index(idx.row(), 0),
                                                  Qt.CheckState.Unchecked if movie.selected else Qt.CheckState.Checked,
                                                  Qt.ItemDataRole.CheckStateRole))
        menu.addSeparator()
        menu.addAction(icon("external", theme.TEXT),
                       "Copia su…" if len(chosen) == 1 else f"Copia {len(chosen)} titoli su…",
                       lambda: self.copy_to(chosen))
        menu.addAction(icon("folder", theme.TEXT), "Mostra nella cartella", lambda: self._reveal(movie))
        menu.addAction(icon("trash", "#e05a6b"), "Elimina file…", lambda: self.delete_movie(movie))
        menu.exec(view.viewport().mapToGlobal(pos))

    def cleanup(self) -> None:
        """«Pulizia…»: file inutili dei download e cartelle vuote della collezione."""
        if self.busy or self.root is None or not self.root.is_dir():
            QMessageBox.information(self, APP_NAME, "Apri prima la collezione con «Analizza».")
            return
        dlg = CleanupDialog(self.root, self)
        if dlg.exec() and dlg.result_text:
            self.progress_label.setText(dlg.result_text)
            self.toast.show_message(dlg.result_text)
        self._update_disk(force=True)

    def copy_to(self, movies: list[MovieFile]) -> None:
        """«Copia su…»: i titoli scelti (una serie intera, tutte le parti di un film) su una
        chiavetta, un altro disco o una cartella. Gli originali non si toccano."""
        if not self.model.movies:
            QMessageBox.information(self, APP_NAME, "Apri prima la collezione con «Analizza».")
            return

        def expand(m: MovieFile) -> list[MovieFile]:
            if m.series_rep and m.series_group:
                return list(m.series_group)
            return episode_playlist(m, self.model.movies) if split_part(m) else [m]

        # una voce per film (la prima parte) e una per serie
        titles = [m for m in self.model.movies
                  if (m.kind == "film" and (split_part(m) or 1) == 1) or m.series_rep
                  or (m.kind == "episode" and not m.series_group)]
        chosen = []
        for m in movies:
            if m is None:
                continue
            if m.kind == "episode" and m.series_group and not m.series_rep:
                m = next((x for x in m.series_group if x.series_rep), m)
            elif split_part(m) and split_part(m) > 1:
                m = next((x for x in expand(m) if (split_part(x) or 1) == 1), m)
            if m not in chosen:
                chosen.append(m)
        poster_dirs = [d for d in (self.library.posters if self.library is not None else None,
                                   self.catalog.posters, cache_dir() / "posters") if d is not None]
        TransferDialog(titles, self.root, poster_dirs, self, selected=chosen, expand=expand,
                       poster=self.model.poster_pixmap).exec()
        self._update_disk(force=True)

    def open_trailer(self, movie: MovieFile | None) -> None:
        """Apre il trailer su YouTube (quello trovato da TMDb, o una ricerca)."""
        if movie is None:
            return
        url = trailer_url(movie)
        if url:
            QDesktopServices.openUrl(QUrl(url))

    def delete_movie(self, movie: MovieFile | None) -> None:
        """Sposta nel Cestino il file del film (e i suoi sottotitoli), dopo conferma."""
        if movie is None or self.busy:
            return
        files = [movie.path] + [s for s in movie.sidecars if s.exists()]
        if not movie.path.exists():
            QMessageBox.warning(self, APP_NAME, "Il file non esiste più.")
            return
        size = human_size(movie.size)
        extra = f"\n…e {len(files) - 1} file collegati (sottotitoli)." if len(files) > 1 else ""
        others = organizer.duplicates_of(movie, self.model.movies)
        keep = ""
        if others:
            keep = "\n\nResteranno:\n" + "\n".join(f"• {o.path.name}  ({human_size(o.size)})" for o in others[:4])
        recyclable = trash.has_recycle_bin(movie.path)
        where = ("Verrà spostato nel Cestino di Windows: potrai recuperarlo da lì."
                 if recyclable else
                 "⚠ Su questo disco (chiavetta USB o disco di rete) Windows non ha il Cestino:\n"
                 "l'eliminazione sarà DEFINITIVA e non si potrà annullare.")
        box = QMessageBox(QMessageBox.Icon.Warning, "Elimina file",
                          f"Eliminare questo file?\n\n{movie.path.name}  ({size})\n{movie.path.parent}{extra}{keep}\n\n{where}",
                          parent=self)
        go = box.addButton("Sposta nel Cestino" if recyclable else "Elimina definitivamente",
                           QMessageBox.ButtonRole.DestructiveRole)
        box.addButton("Annulla", QMessageBox.ButtonRole.RejectRole)
        box.setDefaultButton(QMessageBox.StandardButton.NoButton)
        box.exec()
        if box.clickedButton() is not go:
            return
        try:
            QApplication.setOverrideCursor(Qt.CursorShape.WaitCursor)
            try:
                trash.send_to_trash(files)  # se il file è in uso riprova per qualche secondo
            finally:
                QApplication.restoreOverrideCursor()
        except trash.FileInUseError as exc:
            QMessageBox.warning(self, APP_NAME, f"Non riesco a eliminare il file adesso.\n\n{exc}")
            return
        except OSError as exc:
            QMessageBox.critical(self, APP_NAME, f"Non sono riuscito a eliminare il file:\n\n{exc}")
            return
        self.model.remove_movie(movie)
        if self.library is not None:
            self.library.remove([movie.path])
        self._refresh_genres()
        self._update_stats()
        self._replan()
        self._show_detail(self._current_movie())
        self._update_disk(force=True)
        self.progress_label.setText(f"Eliminato: {movie.path.name}" + (" (nel Cestino)" if recyclable else ""))
