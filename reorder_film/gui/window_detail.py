"""Scheda laterale del titolo selezionato e film simili."""

from __future__ import annotations

from PySide6.QtCore import Qt, QTimer
from PySide6.QtGui import QImage, QPixmap

from .. import organizer
from ..organizer import MovieFile, split_part
from . import theme
from .detail_widgets import info_chip, link_chip
from .helpers import BACKDROP_SIZE, breakable, human_size, rounded, series_html, similar_link, trailer_label
from .model import MOVIE_ROLE, SIZE


class DetailMixin:
    def _rel_folder(self, movie: MovieFile) -> str:
        try:
            rel = movie.path.parent.relative_to(self.root) if self.root else movie.path.parent
            return f"📁 {rel}" if str(rel) != "." else "📁 (cartella principale)"
        except ValueError:
            return f"📁 {movie.path.parent}"

    def _owned_cards(self, tv: bool) -> dict[int, MovieFile]:
        """Un titolo per ID di TMDb (niente CD2 né episodi oltre al primo)."""
        owned: dict[int, MovieFile] = {}
        for m in self.model.movies:
            # i consigliati di un film sono film, quelli di una serie sono serie
            if (m.kind == "episode") != tv or (tv and not m.series_rep):
                continue
            if m.match and m.match.tmdb_id not in owned and not (split_part(m) or 0) > 1:
                owned[m.match.tmdb_id] = m
        return owned

    def _poster_for_strip(self, movie: MovieFile) -> QPixmap | None:
        pm = self.model.poster_pixmap(movie)
        if pm is None and movie.match and movie.match.poster_path:
            self._thumbs_wanted.add(f"{SIZE}{movie.match.poster_path}")  # arriva dopo: si ridisegna
        return pm

    def _show_similar(self, movie: MovieFile | None) -> None:
        similar = movie.match.similar if movie is not None and movie.match and movie.match.similar else []
        tv = movie is not None and movie.kind == "episode"
        owned_by_id = self._owned_cards(tv)
        owned = [owned_by_id[s["id"]] for s in similar if s.get("id") in owned_by_id][:8]
        others = [s for s in similar if s.get("id") not in owned_by_id][:6]
        self.d_similar_title.setText("SERIE SIMILI" if tv else "FILM SIMILI")
        self.d_similar_title.setVisible(bool(owned or others))
        self.d_similar.setVisible(bool(owned))
        self.d_similar.set_movies(owned, self._poster_for_strip, self._go_to_movie)
        if owned:
            self.d_similar_title.setText(self.d_similar_title.text() + "  ·  NELLA TUA COLLEZIONE")
        self.d_similar_more.setVisible(bool(others))
        if others:
            links = "<br>".join(similar_link(s, "tv" if tv else "movie") for s in others)
            self.d_similar_more.setText(f"<span style='color:{theme.MUTED}'>Da scoprire (su TMDb)</span><br>{links}")

    def _show_saga(self, movie: MovieFile | None) -> None:
        """I film della stessa saga che hai, in ordine di uscita (almeno due)."""
        cid = movie.match.collection_id if movie is not None and movie.match else None
        films = []
        if cid and movie.kind == "film":
            films = [m for m in self._owned_cards(False).values() if m.match.collection_id == cid]
            films.sort(key=lambda m: (m.display_year() or 9999, m.display_title().lower()))
        show = len(films) > 1
        self.d_saga_title.setVisible(show)
        self.d_saga.setVisible(show)
        if show:
            name = organizer.saga_folder_name(movie.match.collection) if movie.match.collection else "La saga"
            self.d_saga_title.setText(f"LA SAGA  ·  {name.upper()}  ·  {len(films)} FILM")
            current = next((m for m in films if m.match.tmdb_id == movie.match.tmdb_id), None)
            self.d_saga.set_movies(films, self._poster_for_strip, self._go_to_movie, current=current)
        else:
            self.d_saga.clear()

    def _filter_collection(self, spec: dict) -> None:
        """Clic su un genere o sul regista: la collezione filtrata."""
        self._see_all(spec)

    def _go_to_movie(self, movie: MovieFile) -> None:
        """Porta un film in primo piano (dalla sezione «Film simili»)."""
        if self._in_home():
            self.home.current_movie = movie
            self._show_detail(movie)
            return
        row = next((i for i, m in enumerate(self.model.movies) if m is movie), None)
        if row is None:
            return
        index = self.proxy.mapFromSource(self.model.index(row, 0))
        if not index.isValid():  # nascosto dai filtri: li si azzera
            self.reset_filters()
            index = self.proxy.mapFromSource(self.model.index(row, 0))
        view = self._current_view()
        view.setCurrentIndex(index)
        view.scrollTo(index)


    # ------------------------------------------------------- sfondo di scena
    def _set_backdrop(self, movie: MovieFile | None) -> None:
        path = movie.match.backdrop_path if movie is not None and movie.match else None
        if not path:
            self._backdrop_wanted = None
            self.d_header.set_backdrop(None)
            return
        key = f"{BACKDROP_SIZE}{path}"
        self._backdrop_wanted = key
        pm = self._backdrops.get(key)
        self.d_header.set_backdrop(pm)
        if pm is None:
            self.loader.request(path, BACKDROP_SIZE)

    def _on_image_loaded(self, key: str, image: QImage) -> None:
        if key in self._thumbs_wanted:
            # una locandina della saga o dei simili è arrivata: si ridisegnano le strisce
            self._thumbs_wanted.discard(key)
            QTimer.singleShot(0, self._refresh_strips)
            return
        if not key.startswith(BACKDROP_SIZE) or image.isNull():
            return
        self._backdrops[key] = QPixmap.fromImage(image)
        while len(self._backdrops) > 40:
            self._backdrops.popitem(last=False)
        if key == self._backdrop_wanted:
            self.d_header.set_backdrop(self._backdrops[key])
        tv = getattr(self, "tv_view", None)
        if tv is not None:
            tv.image_loaded(key, self._backdrops[key])

    def _refresh_strips(self) -> None:
        self._show_saga(self._detail_movie)
        self._show_similar(self._detail_movie)

    # ------------------------------------------------------------ il pop-up
    def open_detail(self, movie: MovieFile | None) -> None:
        """La scheda del titolo, a pop-up sopra la collezione."""
        if movie is None:
            return
        if movie is not self._current_movie():
            self._go_to_movie(movie)
        self._show_detail(movie)
        self._update_detail_nav()
        self.detail_popup.open()

    def close_detail(self) -> None:
        self.detail_popup.hide()
        view = self.home if self._in_home() else self._current_view()
        view.setFocus()

    def detail_open(self) -> bool:
        return self.detail_popup.isVisible()

    def _nav_view(self):
        """La vista (o la riga della Home) in cui si scorre con ← →, e l'indice attuale."""
        if self._in_home():
            for view in self.home._carousels:
                idx = view.currentIndex()
                if idx.isValid():
                    return view, idx
            return None, None
        view = self._current_view()
        return view, view.currentIndex()

    def _update_detail_nav(self) -> None:
        view, idx = self._nav_view()
        if view is None or not idx.isValid():
            self.detail_popup.set_nav(False, False)
            return
        rows = view.model().rowCount()
        self.detail_popup.set_nav(idx.row() > 0, idx.row() < rows - 1)

    def _detail_step(self, d: int) -> None:
        view, idx = self._nav_view()
        if view is None or not idx.isValid():
            return
        target = view.model().index(idx.row() + d, 0)
        if not target.isValid():
            return
        view.setCurrentIndex(target)  # aggiorna la scheda (currentChanged)
        view.scrollTo(target)
        self._show_detail(target.data(MOVIE_ROLE))
        self._update_detail_nav()

    def _show_detail(self, movie: MovieFile | None) -> None:
        has = movie is not None
        self._detail_movie = movie
        self._thumbs_wanted.clear()
        for w in (self.d_play, self.d_search, self.d_fav, self.d_lists, self.d_open, self.d_genre, self.d_chips,
                  self.d_tags, self.d_file_title, self.d_file, self.d_target, self.d_tools_title):
            w.setVisible(has)
        self.d_trailer.setVisible(has and bool(movie.match or movie.manual_title))
        self._show_duplicates(movie)
        if not has:
            if getattr(self, "detail_popup", None) is not None and self.detail_popup.isVisible():
                self.detail_popup.hide()  # il titolo non c'è più (nuova analisi, eliminato…)
            self.d_poster.setPixmap(QPixmap())
            self.d_poster.setText("🎞")
            self.d_poster.setStyleSheet(
                f"background: {theme.SURFACE_2}; border-radius: 10px; color: {theme.BORDER}; font-size: 48px;")
            self._set_backdrop(None)
            self.d_kicker.setText("")
            self.d_title.setText("Nessun titolo selezionato")
            self.d_meta.setText("Seleziona una locandina per vedere i dettagli.")
            self.d_vote.setText("")
            for w in (self.d_warning, self.d_genre_note, self.d_overview, self.d_series):
                w.setText("")
                w.setVisible(False)
            for w in (self.d_overview_title, self.d_series_title):
                w.setVisible(False)
            self._show_saga(None)
            self._show_similar(None)
            self.d_chips.clear()
            self.d_tags.clear()
            return

        series_card = movie.series_rep and self.proxy.cards
        self._show_poster(movie)
        self._set_backdrop(movie)
        self._show_heading(movie)
        self._show_chips(movie)
        self._show_actions(movie, series_card)
        self._show_tags(movie)

        overview = movie.match.overview if movie.match else ""
        self.d_overview.setText(overview[:900] + ("…" if len(overview) > 900 else ""))
        self.d_overview.setVisible(bool(overview))
        self.d_overview_title.setVisible(bool(overview))
        series = series_html(movie, cards=self.proxy.cards)
        self.d_series.setText(series)
        self.d_series.setVisible(bool(series))
        self.d_series_title.setVisible(bool(series))
        self._show_saga(movie)
        self._show_similar(movie)
        self._show_file(movie, series_card)
        self.d_scroll.verticalScrollBar().setValue(0)

    # ------------------------------------------------------ parti della scheda
    def _show_poster(self, movie: MovieFile) -> None:
        pm = self.model.poster_pixmap(movie)
        if pm is not None and not pm.isNull():
            scaled = pm.scaled(self.d_poster.size(), Qt.AspectRatioMode.KeepAspectRatioByExpanding,
                               Qt.TransformationMode.SmoothTransformation)
            self.d_poster.setPixmap(rounded(scaled, self.d_poster.width(), self.d_poster.height(), 10))
            self.d_poster.setStyleSheet("")
        else:
            self.d_poster.setPixmap(QPixmap())
            self.d_poster.setText("🎬" if movie.match else "❔")
            self.d_poster.setStyleSheet(
                f"background: {theme.SURFACE_2}; border-radius: 10px; color: {theme.MUTED}; font-size: 48px;")

    def _show_heading(self, movie: MovieFile) -> None:
        if movie.kind == "episode":
            kicker = "SERIE TV"
        elif movie.match and movie.match.media == "tv":
            kicker = "SERIE TV"
        else:
            kicker = "FILM"
        if movie.match and movie.match.collection:
            kicker += "  ·  SAGA"
        self.d_kicker.setText(kicker)
        self.d_title.setText(movie.display_title())
        meta = []
        if movie.display_year():
            meta.append(str(movie.display_year()))
        if movie.match:
            if movie.match.original_title and movie.match.original_title.lower() != movie.match.title.lower():
                meta.append(movie.match.original_title)
        elif movie.manual_title:
            meta.append("Inserito a mano")
        else:
            meta.append("Non riconosciuto: cercalo su TMDb o inseriscilo a mano")
        self.d_meta.setText("  ·  ".join(meta))
        vote = movie.match.vote if movie.match else 0
        if vote:
            color = theme.GREEN if vote >= 7 else theme.GOLD if vote >= 5.5 else theme.ORANGE
            self.d_vote.setText(f"<span style='color:{color}; font-size:17px; font-weight:800'>★ {vote:.1f}</span>"
                                f"<span style='color:{theme.MUTED}'>  / 10 su TMDb</span>")
        else:
            self.d_vote.setText("")

    def _show_chips(self, movie: MovieFile) -> None:
        """Qualità, durata, audio e sottotitoli come etichette."""
        self.d_chips.clear()
        v = movie.video
        if v is not None:
            if v.quality:
                self.d_chips.add(info_chip(v.quality + (" HDR" if v.hdr else ""), theme.GOLD))
            if v.duration_text:
                self.d_chips.add(info_chip(f"⏱ {v.duration_text}"))
            if v.audio:
                self.d_chips.add(info_chip(f"🔊 {v.audio_text()}", tooltip="Tracce audio"))
            subs = [x for x in dict.fromkeys(v.subs) if x]
            if subs:
                self.d_chips.add(info_chip("💬 " + ", ".join(subs[:4]) + ("…" if len(subs) > 4 else ""),
                                           tooltip="Sottotitoli: " + ", ".join(subs)))
        if movie.size:
            self.d_chips.add(info_chip(f"💾 {human_size(movie.size)}"))
        self.d_chips.setVisible(self.d_chips.count() > 0)
        missing_ita = v is not None and v.italian_audio is False
        self.d_warning.setText("⚠  Nessuna traccia audio in italiano" if missing_ita else "")
        self.d_warning.setVisible(missing_ita)

    def _show_actions(self, movie: MovieFile, series_card: bool) -> None:
        self.d_play.setText("▶   GUARDA IL FILM" if movie.kind == "film" else
                            "📺   STAGIONI ED EPISODI" if series_card else
                            f"▶   GUARDA {movie.episode.code}" if movie.episode and movie.episode.code
                            else "▶   GUARDA L'EPISODIO")
        self.d_trailer.setText(trailer_label(movie).replace("Guarda il trailer", "Trailer")
                               .replace("Cerca il trailer su YouTube", "Trailer su YouTube"))
        fav = self.in_list("Preferiti", movie)
        self.d_fav.setText("♥" if fav else "♡")
        self.d_fav.setStyleSheet(f"color: {theme.RED};" if fav else "")
        self.d_fav.setToolTip("Togli dai Preferiti" if fav else "Aggiungi ai Preferiti (diventano una riga della Home)")
        lists = [n for n in self.lists if n != "Preferiti" and self.in_list(n, movie)]
        self.d_lists.setText(f"📋 {len(lists)} ▾" if lists else "📋 ▾")
        self.d_lists.setToolTip("Nelle liste: " + ", ".join(lists) if lists else
                                "Metti il titolo in una tua lista: «Natale», «Con i bambini»…")
        self.d_search.setText("🔎  Non è questa serie? Cerca…" if movie.kind == "episode"
                              else "🔎  Non è questo film? Cerca…")
        n = len(self._selected_movies())
        if n > 1:
            self.d_genre.setText(f"🏷  Cambia genere a {n} titoli…")
        elif movie.match:
            self.d_genre.setText("🏷  Cambia genere…")
        else:
            self.d_genre.setText("✍  Lo conosco: titolo e genere a mano…")
        self.d_genre.setObjectName("goldButton" if movie.needs_review else "toolButton")
        self.d_genre.style().unpolish(self.d_genre)
        self.d_genre.style().polish(self.d_genre)

    def _show_tags(self, movie: MovieFile) -> None:
        """Generi, regia e saga come etichette: un clic filtra la collezione."""
        self.d_tags.clear()
        for i, g in enumerate(movie.genres()):
            label = f"✎ {g}" if i == 0 and movie.manual_genre else g
            self.d_tags.add(link_chip(label, lambda _c=False, g=g: self._filter_collection({"genre": g}),
                                      f"Tutti i titoli «{g}»", accent=i == 0))
        if movie.match:
            for name in (movie.match.directors or [])[:3]:
                who = "Ideata da" if movie.kind == "episode" else "Regia"
                self.d_tags.add(link_chip(f"🎬 {name}", lambda _c=False, n=name: self._filter_collection(
                    {"director": n}), f"{who}: {name} · un clic mostra i suoi titoli"))
        self.d_tags.setVisible(self.d_tags.count() > 0)
        note = ""
        if movie.manual_genre:
            note = "Genere scelto a mano" + (f" · TMDb diceva: {movie.match.genre}" if movie.match
                                             and movie.match.genre else "")
        elif len(movie.genres()) > 1:
            note = "La cartella usa il primo genere; i filtri li trovano tutti."
        self.d_genre_note.setText(note)
        self.d_genre_note.setVisible(bool(note))

    def _show_file(self, movie: MovieFile, series_card: bool) -> None:
        target = self.model.target_text(movie)
        if series_card and len(movie.series_group) > 1:
            group = movie.series_group
            todo = sum(1 for m in group if m.selected and m.target and str(m.target) != str(m.path))
            self.d_file.setText(f"{len(group)} episodi · primo: {breakable(movie.path.name)}"
                                f"<br><span style='color:{theme.MUTED}'>{self._rel_folder(movie)}</span>")
            pending = f"{todo} episodi da sistemare" if todo else ""
        else:
            self.d_file.setText(f"{breakable(movie.path.name)}"
                                f"<br><span style='color:{theme.MUTED}'>{self._rel_folder(movie)}</span>")
            pending = ""
        if target in ("", "(nessuna modifica)") and not pending:
            self.d_target.setText(f"<span style='color:{theme.GREEN}'>✓ Nome e cartella già in ordine</span>")
        elif target == "— escluso —":
            self.d_target.setText(f"<span style='color:{theme.MUTED}'>Escluso dalla sistemazione</span>")
        else:
            text = f"<span style='color:{theme.MUTED}'>Diventerà:</span><br>" \
                   f"<span style='color:{theme.GOLD}'>{breakable(target or '—')}</span>"
            self.d_target.setText(text + (f"<br><span style='color:{theme.ORANGE}'>{pending}</span>"
                                          if pending else ""))

    def _show_duplicates(self, movie: MovieFile | None) -> None:
        others = organizer.duplicates_of(movie, self.model.movies) if movie is not None else []
        self.d_dup_title.setVisible(bool(others))
        self.d_dup.setVisible(bool(others))
        self.d_delete.setVisible(bool(others))
        if others:
            self.d_dup_title.setText(f"DOPPIONE: PRESENTE {movie.copies} VOLTE")
            rows = [f"<b>Questo:</b> {movie.path.name} · {human_size(movie.size)}<br>"
                    f"<span style='color:{theme.MUTED}'>{self._rel_folder(movie)}</span>"]
            for o in others[:6]:
                rows.append(f"{o.path.name} · {human_size(o.size)}<br>"
                            f"<span style='color:{theme.MUTED}'>{self._rel_folder(o)}</span>")
            self.d_dup.setText("<br><br>".join(rows))
