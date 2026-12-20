"""Scheda laterale del titolo selezionato e film simili."""

from __future__ import annotations

from PySide6.QtCore import QSize, Qt, QTimer
from PySide6.QtGui import QColor, QIcon, QImage, QPixmap
from PySide6.QtWidgets import QLabel

from .. import organizer
from ..organizer import MovieFile, split_part
from . import theme
from .detail_widgets import FlowBox, link_chip
from .animated import check_pixmap, draw_check, pulse
from .icons import set_icon, spaced
from .helpers import BACKDROP_SIZE, breakable, human_size, rounded, series_html, similar_link
from .model import MOVIE_ROLE, SIZE
from .saga_page import SagaDialog, saga_entries
from .title_art import LOGO_SIZE
from .workers import CallWorker, start_thread
from .player import fmt_time, resume_point


def poster_tint(pm: QPixmap | None) -> QColor | None:
    """Il colore principale della locandina, più vivo e un po' più scuro: fa da sfondo
    alla scheda quando manca l'immagine di scena."""
    if pm is None or pm.isNull():
        return None
    color = pm.scaled(1, 1, Qt.AspectRatioMode.IgnoreAspectRatio,
                      Qt.TransformationMode.SmoothTransformation).toImage().pixelColor(0, 0)
    h, s, v, _a = color.getHsvF()
    return QColor.fromHsvF(max(h, 0.0), min(1.0, s * 1.3 + 0.1), min(0.75, v * 0.9 + 0.15))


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
        has_saga = bool(cid) and movie.kind == "film"
        self.d_saga_title.setVisible(has_saga)
        self.d_saga.setVisible(show)
        self.d_saga_open.setVisible(has_saga)  # anche con un film solo: la pagina mostra quelli che mancano
        if has_saga:
            name = organizer.saga_folder_name(movie.match.collection) if movie.match.collection else "La saga"
            self.d_saga_title.setText(f"LA SAGA  ·  {name.upper()}  ·  "
                                      + (f"{len(films)} FILM" if len(films) != 1 else "1 FILM NELLA COLLEZIONE"))
        if show:
            current = next((m for m in films if m.match.tmdb_id == movie.match.tmdb_id), None)
            self.d_saga.set_movies(films, self._poster_for_strip, self._go_to_movie, current=current)
        else:
            self.d_saga.clear()

    def open_saga(self, movie: MovieFile | None) -> None:
        """La pagina della saga."""
        self._fetch_saga(movie, self._show_saga_page)

    def _fetch_saga(self, movie: MovieFile | None, done) -> None:
        """La saga dalla cache subito, altrimenti si scarica da TMDb (una chiamata)."""
        cid = movie.match.collection_id if movie is not None and movie.match else None
        if not cid or not self.client:
            return
        info = self.client.collection_info(cid, offline=True)
        if info is not None:
            done(info)
            return
        if getattr(self, "_saga_worker", None) is not None:
            return
        self.d_saga_open.setEnabled(False)
        self.d_saga_open.setText("Carico la saga…")
        worker = CallWorker(lambda: self.client.collection_info(cid))

        def finished(result) -> None:
            self._saga_worker = None
            self.d_saga_open.setEnabled(True)
            self.d_saga_open.setText("Tutta la saga  ›")
            if result:
                self.client.save_cache()
                done(result)
            else:
                self.toast.show_message("La saga non si riesce a scaricare da TMDb: controlla la connessione.")

        worker.result.connect(finished)
        worker.error.connect(lambda _msg: finished(None))
        self._saga_worker = worker
        start_thread(worker)

    def _show_saga_page(self, info: dict) -> None:
        entries = saga_entries(info, self._owned_cards(False), self.is_watched)
        SagaDialog(info, entries, self.loader, self._go_to_movie, self.play, self).exec()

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
        if key.startswith(LOGO_SIZE) and not image.isNull():
            # il logo del titolo: vetrina e modalità TV lo mettono al posto del titolo scritto
            self._logos[key] = QPixmap.fromImage(image)
            self.home.hero.image_loaded()
            tv = getattr(self, "tv_view", None)
            if tv is not None:
                tv.image_loaded(key, self._logos[key])
            return
        if not key.startswith(BACKDROP_SIZE) or image.isNull():
            return
        self._backdrops[key] = QPixmap.fromImage(image)
        while len(self._backdrops) > 40:
            old, _pm = self._backdrops.popitem(last=False)
            self._backdrops_asked.discard(old)  # se servirà di nuovo, si richiede
        if key == self._backdrop_wanted:
            self.d_header.set_backdrop(self._backdrops[key])
        self.home.hero.image_loaded()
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

    def _logo_pixmap(self, movie: MovieFile) -> QPixmap | None:
        """Il logo del titolo, se è già arrivato; altrimenti lo chiede (una volta)."""
        path = movie.match.logo_path if movie.match else None
        if not path:
            return None
        key = f"{LOGO_SIZE}{path}"
        pm = self._logos.get(key)
        if pm is None and key not in self._logos_asked:
            self._logos_asked.add(key)
            self.loader.request(path, LOGO_SIZE)
        return pm

    def _backdrop_pixmap(self, movie: MovieFile) -> QPixmap | None:
        """L'immagine di scena di un titolo, se è già arrivata; altrimenti la chiede."""
        path = movie.match.backdrop_path if movie.match else None
        if not path:
            return None
        key = f"{BACKDROP_SIZE}{path}"
        pm = self._backdrops.get(key)
        if pm is None and key not in self._backdrops_asked:
            self._backdrops_asked.add(key)
            self.loader.request(path, BACKDROP_SIZE)
        return pm

    def _show_detail(self, movie: MovieFile | None) -> None:
        has = movie is not None
        self._detail_movie = movie
        self._thumbs_wanted.clear()
        for w in (self.d_play, self.d_search, self.d_fav, self.d_lists, self.d_open, self.d_genre, self.d_facts,
                  self.d_external, self.d_seen,
                  self.d_file_title, self.d_file, self.d_target, self.d_tools_title):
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
            self.d_header.set_tint(None)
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
            self._clear_facts()
            self.d_episodes.setVisible(False)
            self.d_episodes_title.setVisible(False)
            return

        series_card = movie.series_rep and self.proxy.cards
        self._show_poster(movie)
        self._set_backdrop(movie)
        self._show_heading(movie)
        self._show_actions(movie, series_card)
        self._show_facts(movie)

        overview = movie.match.overview if movie.match else ""
        self.d_overview.setText(overview[:900] + ("…" if len(overview) > 900 else ""))
        self.d_overview.setVisible(bool(overview))
        self.d_overview_title.setVisible(bool(overview))
        # serie: stagioni ed episodi nella scheda (il riepilogo per stagioni non serve più)
        series = "" if series_card else series_html(movie, cards=self.proxy.cards)
        self.d_series.setText(series)
        self.d_series.setVisible(bool(series))
        self.d_series_title.setVisible(bool(series))
        self.d_episodes_title.setVisible(bool(series_card))
        self.d_episodes.setVisible(bool(series_card))
        if series_card:
            self.d_episodes.set_series(movie, self.progress_fraction, self._episode_to_resume(movie))
            self._episode_selected()
        self._show_saga(movie)
        self._show_similar(movie)
        self._show_file(movie, series_card)
        self.d_scroll.verticalScrollBar().setValue(0)

    # ------------------------------------------------------ parti della scheda
    def _show_poster(self, movie: MovieFile) -> None:
        pm = self.model.poster_pixmap(movie)
        self.d_header.set_tint(poster_tint(pm))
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
        if movie.video and movie.video.duration_text:
            meta.append(movie.video.duration_text)
        if movie.genres():
            meta.append(", ".join(movie.genres()[:2]))
        # titolo originale, regia e generi completi sono nel riquadro «Dettagli»
        if not movie.match:
            meta.append("Inserito a mano" if movie.manual_title else
                        "Non riconosciuto: cercalo su TMDb o inseriscilo a mano")
        self.d_meta.setText("  ·  ".join(meta))
        vote = movie.match.vote if movie.match else 0
        if vote:
            color = theme.GREEN if vote >= 7 else theme.GOLD if vote >= 5.5 else theme.ORANGE
            self.d_vote.setText(f"<span style='color:{color}; font-size:18px; font-weight:800'>★ {vote:.1f}</span>"
                                f"<span style='color:{theme.MUTED}'>&nbsp;&nbsp;/ 10 su TMDb</span>")
        else:
            self.d_vote.setText("")

    # ------------------------------------------------- episodi nella scheda
    def _series_in_detail(self) -> bool:
        return self._detail_movie is not None and not self.d_episodes.isHidden()

    def _episode_to_resume(self, rep: MovieFile) -> MovieFile | None:
        """L'episodio iniziato più di recente (se ce n'è uno): la scheda riparte da lì."""
        best = None
        for m in rep.series_group or [rep]:
            entry = self.watch_progress.get(self._progress_key(m))
            if entry and resume_point(entry) and (best is None or entry[2] > best[0]):
                best = (entry[2], m)
        return best[1] if best else None

    def _episode_selected(self) -> None:
        """Il pulsante grande guarda l'episodio scelto nell'elenco."""
        if not self._series_in_detail():
            return
        m = self.d_episodes.current_file()
        self.d_play.setEnabled(m is not None)
        if m is None:
            spaced(self.d_play, "Nessun episodio sul disco")
            return
        code = m.episode.code if m.episode and m.episode.code else "l'episodio"
        resume = self._resume_for(m)
        if resume and not self.settings.extra.get("lettore_esterno"):
            spaced(self.d_play, f"Riprendi {code} da {fmt_time(resume)}")
        else:
            spaced(self.d_play, f"Guarda {code}")

    def _detail_toggle_favorite(self) -> None:
        """♥: aggiunge o toglie dai Preferiti, e il cuore fa un battito."""
        if self._detail_movie is None:
            return
        self.toggle_favorite([self._detail_movie])
        pulse(self.d_fav)

    def _detail_toggle_seen(self) -> None:
        """✓: segna come visto (la spunta si disegna) o di nuovo da vedere."""
        movie = self._detail_movie
        if movie is None:
            return
        seen = not self.is_watched(movie)
        self.set_watched([movie], seen)
        self._show_detail(movie)
        if seen:
            draw_check(self.d_seen, theme.GREEN)

    def _detail_play(self) -> None:
        if self._series_in_detail():
            self.d_episodes.play_current()
        else:
            self._activate(self._detail_movie)

    def _detail_key(self, key) -> bool:
        """Nella scheda di una serie frecce e Invio scelgono stagione ed episodio."""
        return self._series_in_detail() and self.d_episodes.handle_key(key)

    def _show_actions(self, movie: MovieFile, series_card: bool) -> None:
        if movie.kind == "film":
            text, ic = "Guarda il film", "play"
        elif series_card:
            text, ic = "Guarda", "play"  # il testo vero arriva con l'episodio scelto
        else:
            code = movie.episode.code if movie.episode and movie.episode.code else ""
            text, ic = (f"Guarda {code}" if code else "Guarda l'episodio"), "play"
        resume = 0 if series_card else self._resume_for(movie)
        if resume and not self.settings.extra.get("lettore_esterno"):
            text = f"Riprendi da {fmt_time(resume)}"  # il lettore integrato riparte da lì
        self.d_play.setText(text)
        set_icon(self.d_play, ic, "#ffffff")  # rimette anche lo stacco dall'icona
        self.d_external.setVisible(not series_card)
        has_trailer = bool(movie.match and movie.match.trailer)
        lang = {"it": "ITA", "en": "ENG"}.get((movie.match.trailer_lang or "") if movie.match else "", "")
        spaced(self.d_trailer, ("Trailer" + (f" {lang}" if lang else "")) if has_trailer else "Cerca il trailer")
        self.d_trailer.setToolTip("Apre il trailer su YouTube" if has_trailer else
                                  "Cerca il trailer su YouTube")
        fav = self.in_list("Preferiti", movie)
        set_icon(self.d_fav, "heart-fill" if fav else "heart", "#ff4d63" if fav else theme.TEXT, size=18)
        seen = self.is_watched(movie)
        self.d_seen.setIcon(QIcon(check_pixmap(1.0, theme.GREEN if seen else theme.MUTED)))
        self.d_seen.setIconSize(QSize(18, 18))
        self.d_seen.setToolTip("Visto · un clic per segnarlo da vedere" if seen else "Segna come visto")
        self.d_fav.setToolTip("Togli dai Preferiti" if fav else "Aggiungi ai Preferiti (diventano una riga della Home)")
        lists = [n for n in self.lists if n != "Preferiti" and self.in_list(n, movie)]
        spaced(self.d_lists, str(len(lists)) if lists else "")
        self.d_lists.setToolTip("Nelle liste: " + ", ".join(lists) if lists else
                                "Metti il titolo in una tua lista: «Natale», «Con i bambini»…")
        spaced(self.d_search, "Non è questa serie? Cerca…" if movie.kind == "episode" else "Non è questo film? Cerca…")
        self.d_genre.setText("Cambia genere…" if movie.match else "Lo conosco: titolo e genere a mano…")
        set_icon(self.d_genre, "tag" if movie.match else "edit", theme.GOLD if movie.needs_review else theme.MUTED)

    # ------------------------------------------------------- riquadro dettagli
    def _clear_facts(self) -> None:
        grid = self.d_facts_grid
        while grid.count():
            w = grid.takeAt(0).widget()
            if w is not None:
                w.hide()
                w.setParent(None)
                w.deleteLater()

    def _fact(self, key: str, value) -> None:
        """Una riga del riquadro: nome a sinistra, valore (testo o etichette) a destra."""
        row = self.d_facts_grid.rowCount()
        label = QLabel(key, objectName="factKey")
        label.setAlignment(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignTop)
        label.setContentsMargins(0, 2, 0, 0)
        if isinstance(value, str):
            value = QLabel(value, objectName="factValue")
            value.setWordWrap(True)
            value.setTextFormat(Qt.TextFormat.RichText)
        self.d_facts_grid.addWidget(label, row, 0)
        self.d_facts_grid.addWidget(value, row, 1)

    def _show_facts(self, movie: MovieFile) -> None:
        """Regia, generi, saga e i dati del file, in un riquadro ordinato."""
        self._clear_facts()
        if movie.match and movie.match.directors:
            box = FlowBox()
            for name in movie.match.directors[:3]:
                box.add(link_chip(name, lambda _c=False, n=name: self._filter_collection({"director": n}),
                                  "Un clic mostra tutti i suoi titoli"))
            self._fact("Ideata da" if movie.kind == "episode" else "Regia", box)
        genres = movie.genres()
        if genres:
            box = FlowBox()
            for i, g in enumerate(genres):
                box.add(link_chip(g, lambda _c=False, g=g: self._filter_collection({"genre": g}),
                                  f"Tutti i titoli «{g}»", accent=i == 0))
            self._fact("Generi", box)
        if movie.match and movie.match.collection:
            self._fact("Saga", organizer.saga_folder_name(movie.match.collection))
        if movie.match and movie.match.original_title and \
                movie.match.original_title.lower() != movie.match.title.lower():
            self._fact("Titolo originale", movie.match.original_title)
        v = movie.video
        if v is not None:
            if v.quality:
                self._fact("Qualità", f"<b style='color:{theme.GOLD}'>{v.quality}</b>" + (" · HDR" if v.hdr else ""))
            if v.duration_text:
                self._fact("Durata", v.duration_text)
            if v.audio:
                audio = v.audio_text()
                if v.italian_audio is False:
                    audio += "<br><span style='color:#ff7586'>Nessuna traccia in italiano</span>"
                self._fact("Audio", audio)
            subs = [x for x in dict.fromkeys(v.subs) if x]
            if subs:
                self._fact("Sottotitoli", ", ".join(subs))
        if movie.size:
            self._fact("Dimensione", human_size(movie.size))
        if movie.elsewhere:
            on = movie.path.exists()
            self._fact("Disco", f"{movie.elsewhere}  ·  " + ("collegato" if on else "non collegato"))
        self.d_facts.setVisible(self.d_facts_grid.count() > 0)
        note = ""
        if movie.manual_genre:
            note = "Genere scelto a mano" + (f" · TMDb diceva: {movie.match.genre}" if movie.match
                                             and movie.match.genre else "")
        elif len(genres) > 1:
            note = "La cartella usa il primo genere; i filtri li trovano tutti."
        self.d_genre_note.setText(note)
        self.d_genre_note.setVisible(bool(note))
        missing_ita = v is not None and v.italian_audio is False
        self.d_warning.setText("Attenzione: nel file non c'è una traccia audio in italiano." if missing_ita else "")
        self.d_warning.setVisible(missing_ita)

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
