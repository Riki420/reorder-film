"""Scheda laterale del titolo selezionato e film simili."""

from __future__ import annotations

from PySide6.QtCore import QSize, Qt
from PySide6.QtGui import QIcon, QImage, QPixmap
from PySide6.QtWidgets import QLabel, QPushButton

from .. import organizer
from ..organizer import MovieFile, split_part
from . import theme
from .helpers import BACKDROP_SIZE, breakable, human_size, rounded, series_html, similar_link, trailer_label, video_html


class DetailMixin:
    def _rel_folder(self, movie: MovieFile) -> str:
        try:
            rel = movie.path.parent.relative_to(self.root) if self.root else movie.path.parent
            return f"📁 {rel}" if str(rel) != "." else "📁 (cartella principale)"
        except ValueError:
            return f"📁 {movie.path.parent}"

    def _show_similar(self, movie: MovieFile | None) -> None:
        while self.d_similar_lay.count():
            item = self.d_similar_lay.takeAt(0)
            if item.widget():
                item.widget().deleteLater()
        similar = movie.match.similar if movie is not None and movie.match and movie.match.similar else []
        owned_by_id: dict[int, MovieFile] = {}
        tv = movie is not None and movie.kind == "episode"
        for m in self.model.movies:
            # i consigliati di un film sono film, quelli di una serie sono serie
            if (m.kind == "episode") != tv or (tv and not m.series_rep):
                continue
            if m.match and m.match.tmdb_id not in owned_by_id and not (split_part(m) or 0) > 1:
                owned_by_id[m.match.tmdb_id] = m
        owned = [owned_by_id[s["id"]] for s in similar if s.get("id") in owned_by_id][:8]
        others = [s for s in similar if s.get("id") not in owned_by_id][:6]
        self.d_similar_title.setVisible(bool(owned or others))
        self.d_similar_box.setVisible(bool(owned or others))
        if owned:
            head = QLabel("Nella tua collezione", objectName="muted")
            self.d_similar_lay.addWidget(head)
            for m in owned:
                year = m.display_year()
                btn = QPushButton(f"▸  {m.display_title()}" + (f"  ({year})" if year else ""))
                btn.setObjectName("ghostButton")
                btn.setStyleSheet("text-align: left; padding: 6px 10px;")
                btn.setCursor(Qt.CursorShape.PointingHandCursor)
                pm = self.model.poster_pixmap(m)
                if pm is not None and not pm.isNull():
                    btn.setIcon(QIcon(pm.scaled(28, 42, Qt.AspectRatioMode.KeepAspectRatio,
                                                Qt.TransformationMode.SmoothTransformation)))
                    btn.setIconSize(QSize(28, 42))
                btn.clicked.connect(lambda _c=False, target=m: self._go_to_movie(target))
                self.d_similar_lay.addWidget(btn)
        if others:
            links = "<br>".join(similar_link(s, "tv" if tv else "movie") for s in others)
            label = QLabel(f"<span style='color:{theme.MUTED}'>Da scoprire (su TMDb)</span><br>{links}")
            label.setTextFormat(Qt.TextFormat.RichText)
            label.setOpenExternalLinks(True)
            label.setWordWrap(True)
            self.d_similar_lay.addWidget(label)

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

    def _show_detail(self, movie: MovieFile | None) -> None:
        has = movie is not None
        self.d_play.setVisible(has)
        self.d_trailer.setVisible(has and bool(movie.match or movie.manual_title))
        if has:
            self.d_trailer.setText(trailer_label(movie))
        self.d_search.setVisible(has)
        self.d_fav.setVisible(has)
        self.d_lists.setVisible(has)
        if has:
            fav = self.in_list("Preferiti", movie)
            self.d_fav.setText("♥  Nei Preferiti" if fav else "♡  Preferito")
            self.d_fav.setStyleSheet(f"color: {theme.RED};" if fav else "")
            lists = [n for n, items in self.lists.items() if n != "Preferiti" and self.in_list(n, movie)]
            self.d_lists.setText(f"📋  Liste ({len(lists)})  ▾" if lists else "📋  Liste  ▾")
            self.d_lists.setToolTip("In: " + ", ".join(lists) if lists else
                                    "Metti il titolo in una tua lista: «Natale», «Con i bambini»…")
        if has:
            self.d_search.setText("🔎  Non è questa serie? Cerca…" if movie.kind == "episode"
                                  else "🔎  Non è questo film? Cerca…")
        self.d_open.setVisible(has)
        self.d_genre.setVisible(has)
        others = organizer.duplicates_of(movie, self.model.movies) if has else []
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
        if has:
            n = len(self._selected_movies())
            if n > 1:
                self.d_genre.setText(f"🏷  Cambia genere a {n} film…")
            elif movie.match:
                self.d_genre.setText("🏷  Cambia genere…")
            else:
                self.d_genre.setText("✍  Lo conosco: titolo e genere a mano…")
            self.d_genre.setObjectName("goldButton" if movie.needs_review else "")
            self.d_genre.style().unpolish(self.d_genre)
            self.d_genre.style().polish(self.d_genre)
        if not has:
            self.d_poster.setPixmap(QPixmap())
            self.d_poster.setText("🎞")
            self.d_poster.setStyleSheet(
                f"background: {theme.SURFACE_2}; border-radius: 12px; color: {theme.BORDER}; font-size: 64px;")
            self._set_backdrop(None)
            self.d_title.setText("Nessun film selezionato")
            self.d_meta.setText("Seleziona una locandina per vedere i dettagli.")
            for w in (self.d_genres, self.d_video, self.d_series, self.d_overview, self.d_file, self.d_target):
                w.setText("")
            return

        pm = self.model.poster_pixmap(movie)
        if pm is not None and not pm.isNull():
            scaled = pm.scaled(self.d_poster.size(), Qt.AspectRatioMode.KeepAspectRatioByExpanding,
                               Qt.TransformationMode.SmoothTransformation)
            self.d_poster.setPixmap(rounded(scaled, self.d_poster.width(), self.d_poster.height(), 12))
        else:
            self.d_poster.setPixmap(QPixmap())
            self.d_poster.setText("🎬" if movie.match else "❔")
            self.d_poster.setStyleSheet(
                f"background: {theme.SURFACE_2}; border-radius: 12px; color: {theme.MUTED}; font-size: 64px;")

        self._set_backdrop(movie)
        self.d_title.setText(movie.display_title())
        meta = []
        if movie.display_year():
            meta.append(str(movie.display_year()))
        if movie.match:
            if movie.match.original_title and movie.match.original_title != movie.match.title:
                meta.append(movie.match.original_title)
            if movie.match.vote:
                meta.append(f"★ {movie.match.vote:.1f}")
            if movie.match.directors:
                who = "Ideata da" if movie.kind == "episode" else "Regia"
                meta.append(f"{who}: " + ", ".join(movie.match.directors))
        elif movie.manual_title:
            meta.append("Inserito a mano")
        else:
            meta.append("Non riconosciuto: cercalo su TMDb o inseriscilo a mano")
        self.d_meta.setText("   ·   ".join(meta))
        if movie.manual_genre:
            tmdb = (f"<br><span style='color:{theme.MUTED}; font-size:11px'>TMDb diceva: {movie.match.genre}</span>"
                    if movie.match and movie.match.genre else "")
            second = movie.genres()[1:]
            second_txt = f"  ·  <span style='color:{theme.TEXT}; font-weight:600'>{second[0]}</span>" if second else ""
            self.d_genres.setText(f"<span style='color:{theme.GOLD}; font-weight:600'>✎ {movie.manual_genre}</span>"
                                  f"<span style='color:{theme.MUTED}'>  ·  scelto a mano</span>{second_txt}{tmdb}")
        elif movie.match and movie.match.genres:
            chips = []
            for i, g in enumerate(movie.genres()):
                color = theme.GOLD if i == 0 else theme.TEXT
                chips.append(f"<span style='color:{color}; font-weight:600'>{g}</span>")
            self.d_genres.setText("  ·  ".join(chips) + f"<br><span style='color:{theme.MUTED}; font-size:11px'>"
                                  "Cartella: il primo genere · filtri: entrambi</span>")
        if movie.match and movie.match.collection:
            self.d_genres.setText(
                self.d_genres.text() + f"<br><span style='color:{theme.TEXT}'>🎞 Saga: "
                f"<b>{organizer.saga_folder_name(movie.match.collection)}</b></span>"
            )
        else:
            self.d_genres.setText("")
        self.d_video.setText(video_html(movie))
        self.d_series.setText(series_html(movie, cards=self.proxy.cards))
        self.d_play.setText("▶   GUARDA IL FILM" if movie.kind == "film" else
                            "📺   STAGIONI ED EPISODI" if movie.series_rep and self.proxy.cards else
                            f"▶   GUARDA {movie.episode.code}" if movie.episode and movie.episode.code
                            else "▶   GUARDA L'EPISODIO")
        self._show_similar(movie)
        overview = movie.match.overview if movie.match else ""
        self.d_overview.setText(overview[:600] + ("…" if len(overview) > 600 else ""))
        if movie.series_rep and self.proxy.cards and len(movie.series_group) > 1:
            group = movie.series_group
            todo = sum(1 for m in group if m.selected and m.target and str(m.target) != str(m.path))
            self.d_file.setText(f"{len(group)} episodi · primo: {breakable(movie.path.name)}")
            target = self.model.target_text(movie) or "—"
            self.d_target.setText(breakable(target) + (f"<br>{todo} episodi da sistemare" if todo else ""))
        else:
            self.d_file.setText(breakable(movie.path.name))
            self.d_target.setText(breakable(self.model.target_text(movie) or "—"))
