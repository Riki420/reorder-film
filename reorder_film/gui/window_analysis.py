"""Analisi della collezione, applicazione, annullamento e copie di sicurezza."""

from __future__ import annotations

import shutil
import sys
import threading
import time
from pathlib import Path

from PySide6.QtCore import QTimer
from PySide6.QtWidgets import QFileDialog, QInputDialog, QMessageBox

from .. import APP_NAME, organizer, updater
from .. import catalog as catalog_mod
from ..catalog import Catalog
from ..library import Library
from ..organizer import MovieFile
from ..parser import parse_filename
from ..tmdb import TMDbClient
from .apply_preview import ApplyPreview
from .attribution import AboutDialog
from .settings_dialog import SettingsDialog
from .helpers import antivirus_name
from .update_dialog import UpdateDialog
from .welcome import WelcomeWizard
from .workers import AnalyzeWorker, ApplyWorker, CallWorker, start_thread, UndoWorker


class AnalysisMixin:
    # ============================================================== azioni
    def browse(self) -> None:
        start = self.path_edit.text() or self.settings.last_folder or str(Path.home())
        folder = QFileDialog.getExistingDirectory(self, "Scegli la cartella dei film", start)
        if folder:
            self.path_edit.setText(str(Path(folder)))
            self.analyze()

    def open_settings(self, first_run: bool = False) -> bool:
        dlg = SettingsDialog(self.settings, self, first_run=first_run,
                             on_backups=None if first_run else self.manage_backups, on_about=self.open_about,
                             on_updates=None if first_run else self.open_updates)
        if dlg.exec():
            self.client = TMDbClient(self.settings.api_key)
            self.loader.client = self.client
            self._move_catalog()
            self.client.catalog_posters = self.catalog.posters
            self.ambient.set_enabled(self.settings.extra.get("colori_dal_film", True))
            if self.ambient.enabled:
                self.ambient.set_target(self.home.hero.tint() if self.home.hero.isVisible() else None)
            return True
        return False

    # ------------------------------------------------- catalogo di tutti i dischi
    def _move_catalog(self) -> None:
        """Cartella del catalogo cambiata nelle Impostazioni: ci si copia quello che c'è."""
        wanted = Path(self.settings.extra["catalogo_dir"]) if self.settings.extra.get("catalogo_dir") else None
        new = Catalog(wanted)
        if new.folder == self.catalog.folder:
            return
        old = self.catalog
        old.close()
        try:
            if (old.folder / catalog_mod.DB_NAME).exists() and not (new.folder / catalog_mod.DB_NAME).exists():
                shutil.copytree(old.folder, new.folder, dirs_exist_ok=True)
        except OSError as exc:
            QMessageBox.warning(self, APP_NAME, f"Non riesco a copiare il catalogo nella nuova cartella:\n{exc}")
        self.catalog = new

    def _merge_catalog(self) -> None:
        """Fine analisi: il disco aperto va nel catalogo, e accanto ai suoi film compaiono
        quelli degli altri dischi (anche scollegati), con liste e punto raggiunto."""
        lib = self.library
        cid = lib.collection_id if lib is not None and lib.available else None
        own = [m for m in self.model.movies if not m.elsewhere]
        if cid and self.root is not None:
            lists = {name: list(items) for name, items in self.lists.items()}
            progress = dict(getattr(self, "watch_progress", {}) or {})
            self._catalog_thread = threading.Thread(
                target=self.catalog.update_disk, name="catalogo", args=(cid, self.root, list(own), lib.posters),
                kwargs={"lists": lists, "progress": progress}, daemon=True)
            self._catalog_thread.start()
            if self.settings.extra.get("ultimo_disco") != cid:
                self.settings.extra["ultimo_disco"] = cid
                self.settings.save()
        self._refresh_disks()
        others = self.catalog.load_others(exclude=cid, places=self._disk_places())
        if not others:
            return
        self.model.set_movies(own + others, self.root)
        organizer.mark_series(self.model.movies)
        self._add_catalog_user_data(cid)

    def _add_catalog_user_data(self, exclude) -> None:
        lists, progress = self.catalog.user_data(exclude=exclude)
        for name, items in lists.items():
            merged = self.lists.setdefault(name, [])
            merged.extend(i for i in items if i not in merged)
        watch = getattr(self, "watch_progress", None)
        if watch is None:
            self.watch_progress = watch = {}
        for key, entry in progress.items():
            watch.setdefault(key, entry)
        self._lists_changed(rebuild=False)

    def show_catalog_only(self) -> None:
        """Nessun disco aperto (o scollegato): la collezione dal catalogo, per guardarla e cercarla."""
        if self.model.movies or self.busy:
            return
        others = self.catalog.load_others(exclude=None, places=self._disk_places())
        if not others:
            return
        root = Path(self.settings.last_folder) if self.settings.last_folder else Path.home()
        self.model.set_movies(others, root)
        organizer.mark_series(self.model.movies)
        self.lists = {}
        self.watch_progress = {}
        self._load_lists()
        self._add_catalog_user_data(None)
        self._update_source_box()
        self._set_view(self._view_mode(), save=False)
        self._update_stats()
        disks = {m.elsewhere for m in others}
        self.progress_label.setText(f"Catalogo: {len(others)} file da {len(disks)} "
                                    f"{'disco' if len(disks) == 1 else 'dischi'} (nessun disco aperto). "
                                    "Collega un disco e premi Analizza per aggiornarlo.")

    def open_welcome(self) -> bool:
        """Primo avvio: benvenuto, chiave TMDb, cartella e prima analisi."""
        dlg = WelcomeWizard(self.settings, self)
        accepted = bool(dlg.exec())
        if self.settings.api_key:  # la chiave verificata resta anche se ci si ferma prima
            self.client = TMDbClient(self.settings.api_key)
            self.loader.client = self.client
        if accepted and dlg.folder is not None:
            self.path_edit.setText(str(dlg.folder))
            self.analyze()
        return accepted

    def open_updates(self, release=None) -> None:
        """Impostazioni → Controlla aggiornamenti (o il messaggio all'avvio)."""
        dlg = UpdateDialog(updater.update_repo(self.settings.extra), self.restart_with_update, self,
                           check=release is None)
        if release is not None:
            dlg.show_release(release)
        dlg.exec()

    def _auto_check_updates(self) -> None:
        """All'avvio, al massimo una volta al giorno: se c'è una versione nuova lo dice."""
        repo = updater.update_repo(self.settings.extra)
        if repo is None or not self.settings.extra.get("aggiornamenti_auto", True):
            return
        if time.time() - float(self.settings.extra.get("aggiornamenti_ultimo", 0)) < 24 * 3600:
            return
        self.settings.extra["aggiornamenti_ultimo"] = time.time()
        self.settings.save()

        def found(release) -> None:
            if updater.is_newer(release.version):
                self.update_available = release
                self.progress_label.setText(f"È disponibile la versione {release.version}: "
                                            "Impostazioni → Controlla aggiornamenti")

        self._update_worker = CallWorker(lambda: updater.fetch_latest(repo))
        self._update_worker.result.connect(found)
        self._update_worker.error.connect(lambda _msg: None)  # offline: nessun disturbo
        start_thread(self._update_worker)

    def restart_with_update(self, new_exe: Path) -> None:
        """Chiude l'app salvando tutto; alla chiusura l'exe nuovo prende il posto del vecchio."""
        self._pending_update = new_exe
        self.close()

    def open_about(self) -> None:
        AboutDialog(self).exec()

    def analyze(self) -> None:
        if isinstance(self.worker, AnalyzeWorker) and self.worker.isRunning():
            self._stop_queue()
            self.worker.stop()
            self.progress_label.setText("Interruzione…")
            return
        if self.busy:
            return
        folder = Path(self.path_edit.text().strip().strip('"'))
        if not self.path_edit.text().strip() or not folder.is_dir():
            QMessageBox.warning(self, APP_NAME, "La cartella indicata non esiste. Controlla il percorso.")
            return
        if not self.client and not self.open_settings(first_run=True):
            return
        folder = self._collection_root(folder)
        if folder is None:
            return
        self.root = folder
        self._episodes = 0
        self.settings.last_folder = str(folder)
        self.settings.save()
        self.model.set_movies([], folder)
        self.empty.set_text("Si va in scena…", "Sto cercando i film nella cartella")
        self.stack.setCurrentWidget(self.empty)
        self._show_detail(None)
        if self.library is None or self.library.root != folder:
            if self.library is not None:
                self.library.close()
            self.library = Library(folder)
        self._start_analysis(AnalyzeWorker(self.client, folder, self.settings.include_subfolders,
                                           library=self.library))

    def _start_analysis(self, worker: AnalyzeWorker) -> None:
        self.worker = worker
        worker.scanned.connect(self._on_scanned)
        worker.movie_updated.connect(self.model.movie_changed)
        worker.progress.connect(self._on_progress)
        worker.failed.connect(self._on_analysis_failed)
        worker.offline.connect(self._on_offline)
        worker.write_blocked.connect(self._on_write_blocked)
        worker.backup_available.connect(self._on_backup_available)
        worker.episodes_found.connect(self._on_episodes_found)
        worker.done.connect(self._on_analysis_done)
        self._set_busy(True, "Scansione della cartella…")
        self._stats_timer.start()
        start_thread(worker)

    def _on_scanned(self, movies: list[MovieFile]) -> None:
        self.model.set_movies(movies, self.root)
        self._update_source_box()
        if movies:
            self._set_view(self._view_mode(), save=False)
        else:
            if getattr(self, "_episodes", 0):
                self.empty.set_text("Solo serie TV", f"Ho trovato {self._episodes} episodi di serie TV e nessun film: "
                                    "per ora le serie vengono lasciate intatte")
            else:
                self.empty.set_text("Sala vuota", "Non ho trovato file video in questa cartella")
        self._update_stats()

    def _on_analysis_failed(self, message: str) -> None:
        self._stop_queue()
        QMessageBox.critical(self, APP_NAME, f"Problema con TMDb:\n\n{message}")
        if "chiave" in message.lower():
            self.open_settings()

    def _on_episodes_found(self, count: int) -> None:
        self._episodes = count

    def _on_backup_available(self, info) -> None:
        self._pending_backup = info  # si chiede alla fine dell'analisi

    def _offer_backup(self) -> bool:
        """True se si ripristina una copia (e quindi l'analisi riparte)."""
        info = getattr(self, "_pending_backup", None)
        self._pending_backup = None
        if info is None or self.library is None:
            return False
        when = time.strftime("%d/%m/%Y alle %H:%M", time.localtime(info.created))
        answer = QMessageBox.question(
            self, "Copia di sicurezza trovata",
            f"L'archivio di questa collezione mancava o era rovinato, ma sul PC c'è una copia di sicurezza "
            f"del {when} con {info.films} film (comprese le scelte fatte a mano).\n\n"
            "Vuoi ripristinarla? Trame e locandine verranno riscaricate da TMDb.",
        )
        if answer == QMessageBox.StandardButton.Yes:
            self._restore_backup(info)
            return True
        return False

    def _restore_backup(self, info) -> None:
        n = self.library.restore(info)
        self.progress_label.setText(f"Copia di sicurezza ripristinata: {n} film.")
        QTimer.singleShot(0, self.analyze)

    def manage_backups(self) -> None:
        """Elenco delle copie di sicurezza della collezione aperta, per ripristinarne una."""
        if self.busy:
            return
        if self.library is None or not self.library.available:
            QMessageBox.information(self, APP_NAME, "Apri prima una collezione con «Analizza».")
            return
        backups = self.library.backups()
        if not backups:
            QMessageBox.information(self, APP_NAME, "Per questa collezione non ci sono ancora copie di sicurezza.\n"
                                    "Ne viene salvata una a ogni analisi.")
            return
        labels = [f"{time.strftime('%d/%m/%Y  %H:%M', time.localtime(b.created))}   ·   {b.films} film" for b in backups]
        choice, ok = QInputDialog.getItem(
            self, "Copie di sicurezza",
            "Scegli la copia da ripristinare (le scelte attuali vengono salvate prima, quindi si può tornare indietro):",
            labels, 0, False)
        if ok and choice:
            self._restore_backup(backups[labels.index(choice)])

    def _on_write_blocked(self, reason: str) -> None:
        """La cartella dei film non è modificabile: lo si dice subito, non dopo gli errori."""
        key = str(self.root).lower()
        if self._queue_running:         # con «Analizza tutti» si dice alla fine, senza fermarsi
            self._queue_problems.append(f"in {self.root} i file non si possono modificare")
            return
        if key in self._warned_blocked:
            return
        self._warned_blocked.add(key)
        if reason == "readonly":
            QMessageBox.warning(
                self, APP_NAME,
                "Questo disco è in sola lettura: potrai sfogliare la collezione, ma i film non si potranno "
                "rinominare né spostare.\n\nSe è una scheda SD o una chiavetta, controlla l'interruttore di "
                "protezione; se è un disco formattato per Mac (HFS+/APFS), Windows può solo leggerlo.",
            )
            return
        exe_dir = Path(sys.executable).parent if getattr(sys, "frozen", False) else Path(sys.argv[0]).resolve().parent
        av = antivirus_name()
        if av:
            how = (f"Sembra che sia {av} a bloccarla. In {av}: Menu → Impostazioni → Generali → Eccezioni → "
                   f"Aggiungi eccezione, e aggiungi la cartella:\n\n{exe_dir}\n\n"
                   f"Se è attiva la «Protezione ransomware», consenti anche ReorderFilm.exe fra le app consentite.")
        else:
            how = ("Di solito è la protezione anti-ransomware dell'antivirus o l'«Accesso alle cartelle controllato» "
                   "di Windows (Sicurezza di Windows → Protezione da virus e minacce → Gestisci protezione "
                   f"ransomware), che protegge Desktop, Documenti, Video…\n\nConsenti ReorderFilm.exe "
                   f"(cartella: {exe_dir}) oppure tieni i film su un disco esterno.")
        QMessageBox.warning(
            self, "L'app non può modificare questa cartella",
            f"Windows o l'antivirus impediscono a Reorder Film di modificare i file in:\n{self.root}\n\n"
            f"Puoi sfogliare la collezione, ma «Ciak, si gira!» non riuscirà a spostare i film.\n\n{how}",
        )

    def _on_offline(self, missing: int) -> None:
        self._offline_missing = missing

    def _on_analysis_done(self) -> None:
        self._update_disk(force=True)
        self._stats_timer.stop()
        for m in self.model.movies:
            if m.status == "Ricerca…":
                m.status = "In attesa"
        orphans = getattr(self.worker, "orphans", None) or []
        if orphans:
            # sottotitoli col nome del download (es. «Shrek.2001.1080p…-it.srt»): al loro film
            organizer.adopt_orphan_subtitles(self.model.movies, orphans)
        self.worker = None
        self._set_busy(False)
        self._apply_series_prefs()
        self._load_lists()
        self._load_progress()
        self._merge_catalog()
        self._update_stats()
        self._refresh_genres()
        self._replan()
        films = [m for m in self.model.movies if m.kind == "film"]
        n = len(films)
        ok = sum(1 for m in films if m.match)
        missing = getattr(self, "_offline_missing", None)
        self._offline_missing = None
        if missing is not None:
            self.progress_label.setText(
                f"Offline: {ok} film dai dati salvati"
                + (f", {missing} da riconoscere quando torni online (non verranno spostati)." if missing else ".")
            )
        else:
            self.progress_label.setText(f"Analisi completata: {ok} film riconosciuti su {n}." if n
                                        else "Analisi completata.")
        episodes = getattr(self, "_episodes", 0)
        if episodes:
            eps = [m for m in self.model.movies if m.kind == "episode"]
            series = len({organizer.series_key(m) for m in eps if m.match})
            unknown = len({organizer.series_key(m) for m in eps if not m.match})
            text = f" · {series} serie TV riconosciute ({episodes} episodi)"
            if unknown:
                text += f", {unknown} da verificare"
            self.progress_label.setText(self.progress_label.text().rstrip(".") + text + ".")
        self._show_detail(self._current_movie())
        QTimer.singleShot(0, self._after_analysis)

    def _after_analysis(self) -> None:
        if not self._offer_backup():    # una copia ripristinata rifà prima l'analisi di questo disco
            self._next_disk()

    def apply(self) -> None:
        self._replan()
        changes = self._changes()
        subs = organizer.pending_subtitles(self.model.movies)
        if not changes and not subs:
            QMessageBox.information(self, APP_NAME, "Niente da fare: i film selezionati sono già in ordine.")
            return
        # prima di girare: file per file cosa succede (e si può togliere qualcosa)
        preview = ApplyPreview(changes, subs, self.root, self)
        answer = preview.exec()
        if answer == ApplyPreview.SEARCH_FIRST:
            self._org_filter("unmatched")   # i non riconosciuti, pronti da cercare a mano
            self.progress_label.setText("Ecco i file da verificare: tasto destro → «Cerca il film o la serie giusta…». "
                                        "Poi di nuovo «Ciak, si gira!».")
            return
        if not answer:
            return
        excluded = preview.excluded_movies()
        if excluded:
            self.model.set_selected(excluded, False)
            self._replan()
            if not self._changes() and not organizer.pending_subtitles(self.model.movies):
                return
        self.worker = ApplyWorker(self.model.movies, self.root)
        self.worker.progress.connect(self._on_progress)
        self.worker.finished_with.connect(self._on_applied)
        self._set_busy(True, "Si gira…")
        start_thread(self.worker)

    def _on_applied(self, log_path, errors: int) -> None:
        self._update_disk(force=True)
        self.worker = None
        self._set_busy(False)
        done = sum(1 for m in self.model.movies if m.status == "Fatto")
        if self.client:
            for m in self.model.movies:
                if m.status == "Fatto" and m.match and m.kind == "film":
                    new = parse_filename(m.path.stem)
                    for old in (m.parsed.title_with_part, m.parsed.title):
                        if old:
                            self.client.remember_alias((old, m.parsed.year), (new.title, new.year))
                            if new.title_with_part:
                                self.client.remember_alias((old, m.parsed.year), (new.title_with_part, new.year))
            self.client.save_cache()
        if self.library is not None:
            self.library.save(self.model.movies)
            self.library.backup()
        self._replan()
        self._refresh_genres()
        if errors:
            failed = [m.error or "" for m in self.model.movies if m.status == "Errore"]
            denied = sum(1 for e in failed if organizer.DENIED_TEXT in e)
            busy = sum(1 for e in failed if organizer.IN_USE_TEXT in e)
            hint = ""
            if denied:
                hint += (
                    f"\n\n{denied} file sono rimasti intatti perché Windows o l'antivirus hanno negato la modifica.\n"
                    "Di solito è la protezione anti-ransomware (Avast: «Protezione ransomware»; Windows: "
                    "«Accesso alle cartelle controllato»), che protegge Desktop, Documenti, Video… "
                    "Aggiungi ReorderFilm.exe alle app consentite, oppure tieni i film in una cartella "
                    "non protetta (per esempio sull'hard disk esterno), poi premi di nuovo «Ciak, si gira!»."
                )
            if busy:
                hint += (
                    f"\n\n{busy} file erano aperti da un altro programma e sono rimasti intatti al loro posto.\n"
                    "Chiudi le finestre di Esplora file aperte sulla cartella dei film (e l'eventuale lettore video), "
                    "poi premi di nuovo «Ciak, si gira!»: verranno sistemati solo quelli rimasti."
                )
            if not hint:
                hint = "\n\nNella vista Elenco la colonna Stato mostra il motivo di ogni errore."
            QMessageBox.warning(
                self, APP_NAME, f"{done} film sistemati, {errors} non spostati.{hint}",
            )
        else:
            QMessageBox.information(self, "Che finale!", f"Fatto! {done} film rinominati e organizzati.")
        self.progress_label.setText(f"{done} film sistemati.")

    def undo(self) -> None:
        last = organizer.latest_undo()
        if not last:
            return
        if QMessageBox.question(
            self, "Riavvolgi il nastro",
            "Vuoi riportare tutti i file ai nomi e alle cartelle precedenti l'ultima operazione?",
        ) != QMessageBox.StandardButton.Yes:
            return
        self.worker = UndoWorker(last)
        self.worker.progress.connect(self._on_progress)
        self.worker.finished_with.connect(self._on_undone)
        self._set_busy(True, "Riavvolgo il nastro…")
        start_thread(self.worker)

    def _on_undone(self, restored: int, errors: list) -> None:
        self._update_disk(force=True)
        self.worker = None
        self._set_busy(False)
        msg = f"Ripristinati {restored} file."
        if errors:
            msg += f"\n\n{len(errors)} problemi:\n" + "\n".join(errors[:8])
        QMessageBox.information(self, APP_NAME, msg)
        if self.root and self.client:
            self.path_edit.setText(str(self.root))
            self.analyze()


    def _collection_root(self, folder: Path) -> Path | None:
        """La collezione è la cartella che contiene «Film» e «Serie TV». Se si sceglie
        proprio «Film» (per esempio E:\\Film) si propone il disco (E:\\), altrimenti si
        creerebbe E:\\Film\\Film."""
        name = folder.name.strip().lower()
        parent = folder.parent
        if name not in (organizer.FILM_DIR.lower(), organizer.SERIES_DIR.lower()) or parent == folder:
            return folder
        answer = QMessageBox.question(
            self, "Cartella della collezione",
            f"Reorder Film ora organizza film e serie TV insieme, in due cartelle:\n\n"
            f"   {parent / organizer.FILM_DIR}\n   {parent / organizer.SERIES_DIR}\n\n"
            f"La collezione quindi è «{parent}». Lì l'app guarda solo le cartelle «Film» e «Serie TV» "
            "e i file video sciolti: le altre cartelle non vengono toccate.\n\nUsare «"
            f"{parent}» come collezione?",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.Cancel,
        )
        if answer != QMessageBox.StandardButton.Yes:
            return None
        self.path_edit.setText(str(parent))
        return parent
