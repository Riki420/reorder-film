"""Viste, Home, filtri, modalità e statistiche della finestra principale."""

from __future__ import annotations

import time
from collections import Counter

from PySide6.QtCore import QEvent, QModelIndex, Qt
from PySide6.QtWidgets import QAbstractItemView, QApplication, QLabel, QMessageBox, QPushButton

from .. import diskhealth, organizer
from ..tmdb import SHORT_FILTERS
from ..organizer import MovieFile
from ..videoinfo import QUALITIES
from . import theme
from .helpers import disk_space, film_key, human_size
from .hero import hero_picks
from .home import build_sections, saga_ids as home_saga_ids
from .icons import pixmap, set_icon, spaced
from .model import is_in_order
from .widgets import MOVIE_ROLE, PosterDelegate
from .workers import AnalyzeWorker, CallWorker, start_thread


class ViewsMixin:
    # ============================================================ helpers UI
    def _set_view(self, mode: str, save: bool = True) -> None:
        mode = mode if mode in ("home", "grid", "list") else "home"
        {"home": self.home_btn, "grid": self.grid_btn, "list": self.list_btn}[mode].setChecked(True)
        cards = mode != "list"  # nell'Elenco ogni episodio ha la sua riga
        if self.proxy.cards != cards:
            self.proxy.cards = cards
            self.proxy.invalidateFilter()
        if self.model.movies:
            if mode == "home" and self._home_dirty:
                self._refresh_home()
            self.stack.setCurrentWidget({"home": self.home, "grid": self.grid, "list": self.table}[mode])
            self._show_detail(self._current_movie())
        if save:
            self.settings.view_mode = mode
            self.settings.save()
        self._sync_nav()

    # ------------------------------------------------- schede Home · Film · Serie TV
    def _nav(self, key: str) -> None:
        """Cineportale: Home, oppure tutti i film / tutte le serie in griglia (dalla A alla Z).
        Riorganizza: le stesse schede mostrano l'Elenco (Tutti, solo film, solo serie)."""
        content = "" if key == "home" else key
        if self.sort_combo.currentIndex() != 0:
            self.sort_combo.setCurrentIndex(0)  # dalla A alla Z («Vedi tutti» può averlo cambiato)
        if content in ("film", "tv") and self.genre_combo.currentData() in SHORT_FILTERS:
            self.genre_combo.setCurrentIndex(0)  # dai Corti ai Film: quel filtro li nasconderebbe tutti
        if self.proxy.content != content:
            self._set_content(content)
        if self.organize_btn.isChecked():
            self._set_view("list")
        else:
            # i Corti hanno una riga per raccolta (Looney Tunes, Disney, Pixar…), come la Home
            self._set_view("home" if key in ("home", "short") else "grid")

    def _sync_nav(self) -> None:
        """La scheda accesa segue vista e contenuto (anche dopo «Vedi tutti» o un filtro)."""
        if not hasattr(self, "nav_btns"):
            return
        organize = self.organize_btn.isChecked()
        first = self.nav_btns["home"]
        label, ic = ("Tutti", "rows") if organize else ("Home", "home")
        if first.text().strip() != label:
            first.setText(label)
            set_icon(first, ic, theme.MUTED, theme.GOLD)
        content = self.proxy.content
        if organize:
            key = content or "home"
        elif self._view_mode() == "home":
            key = "short" if content == "short" else "home"
        else:
            key = content or None  # griglia di tutto: nessuna scheda
        self.nav_group.setExclusive(False)
        for k, b in self.nav_btns.items():
            b.setChecked(k == key)
        self.nav_group.setExclusive(True)

    def _current_view(self) -> QAbstractItemView:
        return self.table if self.list_btn.isChecked() else self.grid

    def _view_mode(self) -> str:
        return "home" if self.home_btn.isChecked() else "list" if self.list_btn.isChecked() else "grid"

    def _in_home(self) -> bool:
        return self.home_btn.isChecked()

    def _refresh_home(self) -> None:
        self.proxy.saga_ids = home_saga_ids(self.model.movies)
        if self._in_home() or self.stack.currentWidget() is self.home:
            key = self.library.list_key if self._lists_ready() else None
            sections = build_sections(self.model.movies, self.proxy.content, self.lists, key,
                                      continue_rows=self.continue_rows(), watched_when=self.watched_when,
                                      file_watched=self._entry_watched)
            self.home.rebuild(self.model, sections, hero_picks(self.model.movies, self.proxy.content))
            self._home_dirty = False
        else:
            self._home_dirty = True

    def _see_all(self, spec: dict) -> None:
        """«Vedi tutti» di una riga della Home: le locandine con quel filtro/ordinamento."""
        if spec == {"content": "short"}:
            self._nav("short")
            return
        self.reset_filters()
        for key, combo in (("genre", self.genre_combo), ("director", self.director_combo),
                           ("period", self.period_combo), ("quality", self.quality_combo),
                           ("status", self.status_combo), ("sort", self.sort_combo)):
            if key in spec:
                i = combo.findData(spec[key])
                if i >= 0:
                    combo.setCurrentIndex(i)
        self._set_view("grid")

    def _leave_home_for_results(self) -> None:
        """Cercando o filtrando dalla Home si passa alle locandine filtrate."""
        if self._in_home() and self.model.movies:
            self._set_view("grid")

    def _movie_at(self, proxy_index: QModelIndex) -> MovieFile | None:
        if not proxy_index.isValid():
            return None
        return proxy_index.data(MOVIE_ROLE)

    def _current_movie(self) -> MovieFile | None:
        if self._in_home():
            return self.home.current_movie
        return self._movie_at(self._current_view().currentIndex())

    def _shimmer_tick(self) -> None:
        """Fa scorrere il riflesso sulle locandine in arrivo (solo se ce ne sono)."""
        if not PosterDelegate.pending or not self.isVisible():
            return
        PosterDelegate.shimmer_phase = (time.monotonic() % 1.3) / 1.3
        current = self.stack.currentWidget()
        if current is self.home:
            for view in self.home._carousels:
                view.viewport().update()
        elif current is self.grid:
            self.grid.viewport().update()

    # ------------------------------------------------------- pannello dei filtri
    def _filter_combos(self):
        return (("genre", self.genre_combo), ("director", self.director_combo), ("period", self.period_combo),
                ("quality", self.quality_combo), ("status", self.status_combo))

    def _toggle_filters_panel(self) -> None:
        if self.filters_panel.isVisible():
            self._close_filters_panel()
        else:
            self._place_filters_panel()
            self.filters_panel.refresh_backdrop()  # vetro: lo sfondo sotto, sfocato
            self.filters_panel.show()
            self.filters_panel.raise_()
            self.filters_btn.setChecked(True)

    def _close_filters_panel(self) -> None:
        self.filters_panel.hide()
        self.filters_btn.setChecked(False)

    def _place_filters_panel(self) -> None:
        panel, btn = self.filters_panel, self.filters_btn
        panel.adjustSize()
        parent = panel.parentWidget()
        corner = btn.mapTo(parent, btn.rect().bottomRight())
        x = max(12, min(corner.x() - panel.width(), parent.width() - panel.width() - 12))
        panel.move(x, corner.y() + 8)

    def eventFilter(self, obj, event) -> bool:  # noqa: N802
        """Un clic fuori dal pannello dei filtri lo chiude (non mentre si sceglie in un menu)."""
        panel = getattr(self, "filters_panel", None)
        if panel is not None and panel.isVisible():
            etype = event.type()
            if etype == QEvent.Type.MouseButtonPress and QApplication.activePopupWidget() is None:
                pos = event.globalPosition().toPoint()
                inside = panel.rect().contains(panel.mapFromGlobal(pos))
                on_button = self.filters_btn.rect().contains(self.filters_btn.mapFromGlobal(pos))
                if not inside and not on_button:
                    self._close_filters_panel()
            elif etype == QEvent.Type.KeyPress and event.key() == Qt.Key.Key_Escape \
                    and QApplication.activePopupWidget() is None:
                self._close_filters_panel()
            elif etype == QEvent.Type.Resize and obj is self:
                self._place_filters_panel()
        return super().eventFilter(obj, event)

    def _update_filter_chips(self) -> None:
        """I filtri attivi come etichette con la ✕ accanto alla ricerca; il pulsante ne dice quanti."""
        active = [(key, combo, combo.currentText().split("  (")[0].strip())
                  for key, combo in self._filter_combos() if combo.currentIndex() > 0]
        signature = tuple((k, t) for k, _c, t in active)
        if signature == getattr(self, "_chips_signature", None):
            return
        self._chips_signature = signature
        lay = self.filter_chips_lay
        while lay.count():
            w = lay.takeAt(0).widget()
            if w is not None:
                w.hide()
                w.setParent(None)
                w.deleteLater()
        for _key, combo, text in active[:4]:
            chip = QPushButton(f"{text}  ✕", objectName="filterChip")
            chip.setCursor(Qt.CursorShape.PointingHandCursor)
            chip.setToolTip("Togli questo filtro")
            chip.clicked.connect(lambda _c=False, cb=combo: cb.setCurrentIndex(0))
            lay.addWidget(chip)
        if len(active) > 4:
            lay.addWidget(QLabel(f"+{len(active) - 4}", objectName="muted"))
        spaced(self.filters_btn, f"Filtri · {len(active)}" if active else "Filtri")
        self.filter_chips.setVisible(bool(active))

    def _update_source_box(self) -> None:
        """Cartella, Analizza e spazio sul disco servono in Riorganizza; nel Cineportale
        si vedono solo finché non c'è una collezione da mostrare (per sceglierla).
        La riga di stato, nel Cineportale, solo durante l'analisi."""
        needed = self.organize_btn.isChecked() or not self.model.movies
        self.source_box.setVisible(needed)
        self.status_row.setVisible(needed or self.busy)
        self._sync_disks_bar()

    def _status_changed(self, text: str) -> None:
        """Se la riga di stato è nascosta il messaggio compare in basso a destra."""
        if text and not self.status_row.isVisible() and not self.busy:
            self.toast.show_message(text)

    def _set_collection_enabled(self, enabled: bool) -> None:
        self._update_source_box()
        for w in (self.search_edit, self.genre_combo, self.director_combo, self.period_combo, self.quality_combo,
                  self.status_combo, self.sort_combo, self.reset_filters_btn, self.select_all, self.tonight_btn,
                  self.filters_btn,
                  self.my_lists_btn):
            w.setEnabled(enabled)
        self.action_btn.setEnabled(enabled and not self.busy and bool(self._changes()))

    def _set_busy(self, busy: bool, text: str = "") -> None:
        self.busy = busy
        self.analyze_btn.setEnabled(not busy or isinstance(self.worker, AnalyzeWorker))
        spaced(self.analyze_btn, "Interrompi" if busy and isinstance(self.worker, AnalyzeWorker) else "Analizza")
        self.path_edit.setEnabled(not busy)
        for cb in (self.opt_rename, self.opt_organize):
            cb.setEnabled(not busy)
        self.opt_unmatched.setEnabled(not busy and self.opt_organize.isChecked())
        self.opt_sagas.setEnabled(not busy and self.opt_organize.isChecked())
        self.progress.setVisible(busy)
        self._update_source_box()
        self.progress_label.setText(text)
        if busy:
            self.progress.setRange(0, 0)
            self.action_btn.setEnabled(False)
            self.undo_btn.setEnabled(False)
        else:
            self._update_undo_button()
            self._set_collection_enabled(bool(self.model.movies))

    def _on_progress(self, done: int, total: int, text: str) -> None:
        if total:
            self.progress.setRange(0, total)
            self.progress.setValue(done)
        if self._queue_running and self._queue_done:
            text = f"«{self._queue_done[-1]}» ({len(self._queue_done)} di {self._queue_total})  ·  {text}"
        self.progress_label.setText(text)

    def _changes(self) -> list[MovieFile]:
        return organizer.pending_changes(self.model.movies) if self.model.movies else []

    def _update_undo_button(self) -> None:
        last = organizer.latest_undo()
        self.undo_btn.setEnabled(last is not None and not self.busy)
        self.undo_btn.setToolTip(f"Ripristina i nomi e le posizioni precedenti ({last.stem[5:]})" if last else "Niente da annullare")


    # ============================================================ aggiornamenti
    def _org_filter(self, key: str) -> None:
        """Un clic su «Da sistemare», «Da verificare»…: si vede solo quel gruppo."""
        i = self.status_combo.findData(key)
        if i >= 0:
            self.status_combo.setCurrentIndex(i)
        self._sync_org_chips()

    def _sync_org_chips(self) -> None:
        current = self.status_combo.currentData() or "all"
        for key, chip in getattr(self, "org_chips", {}).items():
            chip.setChecked(key == current)

    def _update_org_chips(self) -> None:
        """I conteggi sui filtri di Riorganizza (solo il disco aperto)."""
        chips = getattr(self, "org_chips", None)
        if not chips:
            return
        own = [m for m in self.model.movies if not m.elsewhere and (m.kind == "film" or m.series_rep or not m.series_group)]
        counts = {
            "all": len(own),
            "pending": sum(1 for m in own if m.target and str(m.target) != str(m.path)),
            "unmatched": sum(1 for m in own if m.needs_review),
            "inorder": sum(1 for m in own if is_in_order(m)),
            "dup": sum(1 for m in own if m.copies > 1),
        }
        labels = {"all": "Tutti", "pending": "Da sistemare", "unmatched": "Da verificare",
                  "inorder": "Già in ordine", "dup": "Doppioni"}
        for key, chip in chips.items():
            n = counts[key]
            spaced(chip, f"{labels[key]}  {n}")
            chip.setVisible(key != "dup" or n > 0)
        self._sync_org_chips()

    def _sync_opt_chips(self) -> None:
        """Gli interruttori seguono le caselle (attive o spente: «Saghe» vale solo «Per genere»)."""
        for cb, short in ((self.opt_rename, "Rinomina"), (self.opt_organize, "Per genere"),
                          (self.opt_sagas, "Saghe"), (self.opt_unmatched, "«Da verificare»")):
            chip = self.opt_chips.get(short)
            if chip is not None:
                chip.setEnabled(cb.isEnabled())

    def _options_changed(self) -> None:
        self.opt_unmatched.setEnabled(self.opt_organize.isChecked() and not self.busy)
        self.opt_sagas.setEnabled(self.opt_organize.isChecked() and not self.busy)
        self._sync_opt_chips()
        self.settings.group_sagas = self.opt_sagas.isChecked()
        self.settings.rename = self.opt_rename.isChecked()
        self.settings.organize = self.opt_organize.isChecked()
        self.settings.unmatched_folder = self.opt_unmatched.isChecked()
        self.settings.save()
        self._plan_timer.start()

    def _on_model_changed(self, top_left: QModelIndex, _br, roles=()) -> None:
        if not self.busy and Qt.ItemDataRole.CheckStateRole in (roles or []):
            self._plan_timer.start()
        cur = self._current_movie()
        if cur is not None and top_left.isValid() and self.model.movies[top_left.row()] is cur:
            self._show_detail(cur)

    def _replan(self) -> None:
        if self.busy or not self.model.movies or not self.root:
            self.summary.setText("")
            return
        organizer.plan(
            self.model.movies, self.root,
            rename=self.opt_rename.isChecked(),
            organize=self.opt_organize.isChecked(),
            unmatched_folder=self.opt_unmatched.isChecked(),
            known_genres=set(self._genre_choices()),
            group_sagas=self.opt_sagas.isChecked(),
        )
        self.model.refresh_all([Qt.ItemDataRole.DisplayRole])
        changes = self._changes()
        subs = organizer.pending_subtitles(self.model.movies)
        renames = sum(1 for m in changes if m.target.name != m.path.name)
        moves = sum(1 for m in changes if m.target.parent != m.path.parent)
        self.summary.setText(
            f"<span style='color:{theme.TEXT}; font-size:15px'><b>{len(changes)}</b></span> film da sistemare<br>"
            f"{renames} rinomine · {moves} spostamenti"
            + (f" · {len(subs)} sottotitoli" if subs else "")
        )
        self.action_btn.setEnabled(bool(changes or subs) and not self.busy)
        self._update_org_chips()
        if self.proxy.sort_mode == "organize":
            self.proxy.invalidate()
            self.proxy.sort(0, Qt.SortOrder.AscendingOrder)
        todo = len(changes) + len(subs)
        spaced(self.organize_btn, f"Riorganizza  ·  {todo}" if todo else "Riorganizza")
        self._show_detail(self._current_movie())

    def _set_mode(self, mode: str, save: bool = True) -> None:
        """Cineportale: solo la collezione, a tutto schermo. Riorganizza: numeri, opzioni,
        riepilogo e «Ciak, si gira!», con l'Elenco che mostra dove finirà ogni file."""
        organize = mode == "organize"
        (self.organize_btn if organize else self.cinema_btn).setChecked(True)
        # nel Cineportale le locandine sono pulite: spunta, qualità e generi solo in Riorganizza
        PosterDelegate.organize = organize
        self.proxy.hide_elsewhere = organize
        # Riorganizza: niente «Cosa guardo stasera?» e liste; elenco ordinato per importanza
        self.tonight_btn.setVisible(not organize)
        self.my_lists_btn.setVisible(not organize)
        if organize and self.proxy.sort_mode != "organize":
            self._sort_before_organize = self.proxy.sort_mode
            self.proxy.set_sort("organize")
        elif not organize and self.proxy.sort_mode == "organize":
            self.proxy.set_sort(getattr(self, "_sort_before_organize", None) or "title")
        self.proxy.invalidateFilter()
        self.grid.viewport().update()
        for view in self.home._carousels:
            view.viewport().update()
        self.stats_box.setVisible(organize)
        self.action_bar.setVisible(organize)
        self._update_source_box()
        if organize and not self.list_btn.isChecked():
            self._view_before_organize = self._view_mode()
            self._set_view("list", save=False)
        elif not organize and getattr(self, "_view_before_organize", None):
            self._set_view(self._view_before_organize, save=False)
            self._view_before_organize = None
        if not organize:
            # nel Cineportale l'Elenco non c'è: si torna alla Home, che mostra tutto
            if self._view_mode() == "list":
                self._set_view("home", save=False)
            if self._view_mode() == "home" and self.proxy.content:
                self._set_content("")
        if save:
            self.settings.extra["modalita"] = mode
            self.settings.save()
        self._sync_nav()

    def _update_disk(self, force: bool = False) -> None:
        """Spazio libero sul disco della collezione (al massimo ogni 10 secondi)."""
        now = time.monotonic()
        if not force and now - getattr(self, "_disk_checked", -100.0) < 10:
            return
        self._disk_checked = now
        info = disk_space(self.root) if self.root else None
        self.disk_label.setVisible(info is not None)
        self.disk_icon.setVisible(info is not None)
        if info is None:
            return
        text, level, tip = info
        color = {"full": theme.RED, "low": theme.ORANGE}.get(level, theme.MUTED)
        self.disk_icon.setPixmap(pixmap("warning" if level != "ok" else "disk", color, 16))
        self.disk_icon.setToolTip(tip)
        self.disk_label.setText(text)
        self.disk_label.setStyleSheet(f"color: {color};")
        self.disk_label.setToolTip(tip)
        self._check_health(force)

    # ---------------------------------------------------------- salute del disco
    def _check_health(self, force: bool = False) -> None:
        """In sottofondo (Windows ci mette un paio di secondi), al massimo ogni 10 minuti."""
        root = self.root
        if root is None:
            return
        anchor = root.anchor.upper()
        fresh = getattr(self, "_health_for", None) == anchor and \
            time.monotonic() - getattr(self, "_health_at", -1e9) < 600
        if (fresh and not force) or getattr(self, "_health_worker", None) is not None:
            return
        self._health_for, self._health_at = anchor, time.monotonic()
        worker = CallWorker(lambda: diskhealth.check(root))
        worker.result.connect(self._on_health)
        worker.error.connect(lambda _m: setattr(self, "_health_worker", None))
        self._health_worker = worker
        start_thread(worker)

    def _on_health(self, health) -> None:
        self._health_worker = None
        self.disk_health = health
        if health is None:
            self.health_btn.setVisible(False)
            return
        color = {"good": theme.GREEN, "warn": theme.ORANGE, "bad": theme.RED}.get(health.level, theme.MUTED)
        self.health_btn.setText(f"●  Salute: {health.label.split(':')[0].lower()}")
        self.health_btn.setStyleSheet(f"QPushButton#healthButton {{ color: {color}; }}")
        self.health_btn.setToolTip(f"{health.name} · {health.kind}: un clic per i dettagli")
        self.health_btn.setVisible(True)

    def show_disk_health(self) -> None:
        health = getattr(self, "disk_health", None)
        if health is None:
            return
        rows = [("Disco", health.name), ("Tipo", health.kind), ("Giudizio di Windows", health.label)]
        if health.total:
            used = 1 - (health.free or 0) / health.total
            rows.append(("Spazio", f"liberi {human_size(health.free or 0)} su {human_size(health.total)} "
                                   f"({used:.0%} occupato)"))
        extra = [("Temperatura", f"{health.temperature} °C" if health.temperature is not None else None),
                 ("Ore di accensione", f"{health.hours:,}".replace(",", ".") if health.hours is not None else None),
                 ("Usura", f"{health.wear}%" if health.wear is not None else None),
                 ("Errori di lettura", str(health.read_errors) if health.read_errors is not None else None)]
        rows += [(k, v) for k, v in extra if v is not None]
        html = "<table cellspacing='6'>" + "".join(
            f"<tr><td style='color:{theme.MUTED}'>{k}</td><td><b>{v}</b></td></tr>" for k, v in rows) + "</table>"
        advice = {
            "good": "Windows non segnala problemi.",
            "warn": "Windows segnala qualcosa da tenere d'occhio (o lo spazio sta finendo): una copia dei film "
                    "più importanti su un altro disco è una buona idea.",
            "bad": "⚠ Windows segnala che il disco potrebbe guastarsi: copia al più presto i film su un altro "
                   "disco (Copia su… nel tasto destro).",
        }.get(health.level, "Windows non ha dato un giudizio su questo disco.")
        if all(v is None for _k, v in extra):
            advice += ("<br><br><span style='color:%s'>Temperatura, ore di accensione ed errori non sono "
                       "disponibili: Windows li fornisce solo con i permessi da amministratore, e molti dischi USB "
                       "non li passano.</span>" % theme.MUTED)
        box = QMessageBox(self)
        box.setWindowTitle("Salute del disco")
        box.setTextFormat(Qt.TextFormat.RichText)
        box.setText(html + "<br>" + advice)
        box.exec()

    def _update_stats(self) -> None:
        self._update_disk()
        self._update_filter_chips()
        # una scheda per film e una per serie (non per episodio)
        organizer.mark_series(self.model.movies)
        movies = [m for m in self.model.movies if (m.kind == "film" or m.series_rep) and not m.elsewhere]
        if self.proxy.content:
            movies = [m for m in movies if m.content == self.proxy.content]
        self.stat_total.set_value(len(movies))
        if not movies:
            for card in (self.stat_matched, self.stat_unmatched, self.stat_genres):
                card.set_value("—")
            return
        self.stat_matched.set_value(sum(1 for m in movies if m.identified or m.manual_genre))
        self.stat_unmatched.set_value(sum(1 for m in movies if m.needs_review))
        self.stat_genres.set_value(len({m.genre() for m in movies if m.genre()}))


    def _set_content(self, content: str) -> None:
        """Tutti / solo Film / solo Serie TV: vale per Home, Locandine ed Elenco."""
        self.content_btns[content].setChecked(True)
        self.proxy.set_filters(content=content)
        self._home_dirty = True
        self._refresh_home()
        self._update_stats()
        self._sync_nav()

    def _refresh_genres(self) -> None:
        organizer.mark_series(self.model.movies)
        organizer.mark_duplicates(self.model.movies)
        self.model.refresh_all()
        has_shorts = any(m.is_short for m in self.model.movies)
        self.nav_btns["short"].setVisible(has_shorts)
        if not has_shorts and self.proxy.content == "short":
            self._nav("home")
        current = self.genre_combo.currentData()
        # si contano i film, non i file: "Avatar - CD1" e "- CD2" valgono uno
        # e ogni film conta in entrambi i suoi generi (principale e secondario)
        counts = Counter(g for g, _ in {(g, film_key(m)) for m in self.model.movies for g in m.genres()})
        self.genre_combo.blockSignals(True)
        self.genre_combo.clear()
        self.genre_combo.addItem("Tutti i generi", "")
        for genre, n in sorted(counts.items()):
            self.genre_combo.addItem(f"{genre}  ({n})", genre)
        i = self.genre_combo.findData(current)
        self.genre_combo.setCurrentIndex(max(i, 0))
        self.genre_combo.blockSignals(False)
        self.proxy.set_filters(genre=self.genre_combo.currentData() or "")
        self._refresh_directors()
        self._refresh_periods()
        self._refresh_qualities()
        self._refresh_home()

    def _refresh_qualities(self) -> None:
        current = self.quality_combo.currentData()
        films = {(m.video.quality if m.video else None, film_key(m)) for m in self.model.movies}
        counts = Counter(q for q, _ in films)
        no_ita = len({film_key(m) for m in self.model.movies if m.video and m.video.italian_audio is False})
        self.quality_combo.blockSignals(True)
        self.quality_combo.clear()
        self.quality_combo.addItem("Tutte le qualità", "")
        for q in QUALITIES:
            if counts.get(q):
                self.quality_combo.addItem(f"{q}  ({counts[q]})", q)
        if no_ita:
            self.quality_combo.addItem(f"⚠ Senza audio italiano  ({no_ita})", "noita")
        if counts.get(None):
            self.quality_combo.addItem(f"Qualità non letta  ({counts[None]})", "unknown")
        i = self.quality_combo.findData(current)
        self.quality_combo.setCurrentIndex(max(i, 0))
        self.quality_combo.blockSignals(False)
        self.proxy.set_filters(quality=self.quality_combo.currentData() or "")

    def _on_header_sort(self, column: int, order) -> None:
        self.proxy.sort_mode = "column"
        self.proxy.sort(column, order)

    def reset_filters(self) -> None:
        self.search_edit.clear()
        for combo in (self.genre_combo, self.director_combo, self.period_combo, self.quality_combo, self.status_combo):
            combo.setCurrentIndex(0)
        self._update_filter_chips()

    def _refresh_periods(self) -> None:
        current = self.period_combo.currentData()
        films = {(m.display_year(), film_key(m)) for m in self.model.movies}
        years = Counter(y for y, _ in films if y)
        unknown = sum(1 for y, _ in films if not y)
        decades = Counter()
        for y, n in years.items():
            decades[y // 10 * 10] += n
        self.period_combo.blockSignals(True)
        self.period_combo.clear()
        self.period_combo.addItem("Tutti gli anni", "")
        # solo i decenni: con un anno per riga il menu diventava lunghissimo
        for decade in sorted(decades, reverse=True):
            self.period_combo.addItem(f"Anni {decade}  ({decades[decade]})", f"d{decade}")
        if unknown:
            self.period_combo.addItem(f"Anno sconosciuto  ({unknown})", "none")
        i = self.period_combo.findData(current)
        self.period_combo.setCurrentIndex(max(i, 0))
        self.period_combo.blockSignals(False)
        self.proxy.set_filters(period=self.period_combo.currentData() or "")

    def _refresh_directors(self) -> None:
        current = self.director_combo.currentData()
        counts = Counter(d for d, _ in {(d, m.match.tmdb_id) for m in self.model.movies if m.match
                                        for d in (m.match.directors or [])})
        self.director_combo.blockSignals(True)
        self.director_combo.clear()
        self.director_combo.addItem("Tutti i registi", "")
        for name, n in sorted(counts.items(), key=lambda kv: (-kv[1], kv[0].lower())):
            self.director_combo.addItem(f"{name}  ({n})", name)
        i = self.director_combo.findData(current)
        self.director_combo.setCurrentIndex(max(i, 0))
        self.director_combo.blockSignals(False)
        self.proxy.set_filters(director=self.director_combo.currentData() or "")
