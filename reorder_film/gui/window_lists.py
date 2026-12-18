"""Preferiti e liste personali: salvati nell'archivio sull'hard disk, diventano righe
della Home e voci del filtro «Stato»."""

from __future__ import annotations

from PySide6.QtWidgets import QInputDialog, QLineEdit, QMenu, QMessageBox

from .. import APP_NAME
from ..organizer import MovieFile

FAVORITES = "Preferiti"


def list_label(name: str) -> str:
    return f"♥  {name}" if name == FAVORITES else f"📋  {name}"


class ListsMixin:
    def _lists_ready(self) -> bool:
        return self.library is not None and self.library.available

    def _load_lists(self, rebuild: bool = False) -> None:
        lists = self.library.lists() if self._lists_ready() else {}
        lists.setdefault(FAVORITES, [])
        # i Preferiti per primi, poi le altre nell'ordine di creazione
        self.lists = {FAVORITES: lists.pop(FAVORITES), **lists}
        self._lists_changed(rebuild=rebuild)

    def _lists_changed(self, rebuild: bool = True) -> None:
        key = self.library.list_key if self._lists_ready() else None
        self.proxy.set_lists(self.lists, key)
        # filtro «Stato»: una voce per lista
        combo = self.status_combo
        current = combo.currentData()
        combo.blockSignals(True)
        for i in reversed(range(combo.count())):
            data = combo.itemData(i)
            if data is None or str(data).startswith("list:"):
                combo.removeItem(i)
        names = [n for n, items in self.lists.items() if items or n == FAVORITES]
        if names:
            combo.insertSeparator(combo.count())
        for name in names:
            combo.addItem(list_label(name), f"list:{name}")
        i = combo.findData(current)
        combo.setCurrentIndex(i if i >= 0 else 0)
        combo.blockSignals(False)
        if i < 0 and str(current).startswith("list:"):
            self.proxy.set_filters(status="all")
        if rebuild:
            self._home_dirty = True
            self._refresh_home()
            self._show_detail(self._current_movie())

    def in_list(self, name: str, movie: MovieFile | None) -> bool:
        if movie is None or not self._lists_ready():
            return False
        return self.library.list_key(movie) in self.lists.get(name, ())

    def set_in_list(self, name: str, movies: list[MovieFile], present: bool) -> None:
        if not self._lists_ready():
            QMessageBox.information(self, APP_NAME, "Le liste si salvano nell'archivio sull'hard disk, che ora "
                                                    "non è disponibile (disco scollegato o in sola lettura).")
            return
        keys = list(dict.fromkeys(k for m in movies if (k := self.library.list_key(m))))
        self.library.set_in_list(name, keys, present)
        self._load_lists(rebuild=True)
        what = "aggiunto a" if present else "tolto da"
        title = movies[0].display_title() if len(movies) == 1 else f"{len(movies)} titoli"
        self.progress_label.setText(f"{title}: {what} «{name}»")

    def toggle_favorite(self, movies: list[MovieFile]) -> None:
        movies = [m for m in movies if m is not None]
        if movies:
            self.set_in_list(FAVORITES, movies, not all(self.in_list(FAVORITES, m) for m in movies))

    def new_list(self, movies: list[MovieFile]) -> None:
        name = self._ask_list_name("Nuova lista", "Nome della lista (es. «Natale», «Con i bambini»):")
        if not name or not self._lists_ready():
            return
        self.library.create_list(name)
        if movies:
            self.set_in_list(name, movies, True)
        else:
            self._load_lists(rebuild=True)

    def _ask_list_name(self, title: str, label: str, text: str = "") -> str | None:
        name, ok = QInputDialog.getText(self, title, label, QLineEdit.EchoMode.Normal, text)
        name = " ".join(name.split()) if ok else ""
        if not name:
            return None
        if name in self.lists and name != text:
            QMessageBox.information(self, APP_NAME, f"Esiste già una lista «{name}».")
            return None
        return name

    def rename_list(self) -> None:
        names = [n for n in self.lists if n != FAVORITES]
        if not names or not self._lists_ready():
            return
        old, ok = QInputDialog.getItem(self, "Rinomina una lista", "Lista:", names, 0, False)
        if not ok:
            return
        new = self._ask_list_name("Rinomina una lista", "Nuovo nome:", old)
        if new and new != old:
            self.library.rename_list(old, new)
            self._load_lists()
            self._lists_changed()

    def delete_list(self) -> None:
        names = [n for n in self.lists if n != FAVORITES]
        if not names or not self._lists_ready():
            return
        name, ok = QInputDialog.getItem(self, "Elimina una lista", "Lista:", names, 0, False)
        if not ok:
            return
        n = len(self.lists.get(name, []))
        if QMessageBox.question(self, APP_NAME, f"Eliminare la lista «{name}» ({n} titoli)?\n"
                                "I film restano dove sono: si toglie solo la lista.") != QMessageBox.StandardButton.Yes:
            return
        self.library.delete_list(name)
        self._load_lists(rebuild=True)

    def _add_list_actions(self, menu: QMenu, movies: list[MovieFile]) -> None:
        """♥ Preferiti e il sottomenu delle liste, per il tasto destro e la scheda."""
        fav = all(self.in_list(FAVORITES, m) for m in movies)
        menu.addAction("💔  Togli dai Preferiti" if fav else "♥  Aggiungi ai Preferiti",
                       lambda: self.toggle_favorite(movies))
        sub = menu.addMenu("📋  Liste")
        for name in self.lists:
            if name == FAVORITES:
                continue
            act = sub.addAction(name)
            act.setCheckable(True)
            inside = all(self.in_list(name, m) for m in movies)
            act.setChecked(inside)
            act.triggered.connect(lambda _c=False, n=name, i=inside: self.set_in_list(n, movies, not i))
        if len(self.lists) > 1:
            sub.addSeparator()
        sub.addAction("➕  Nuova lista…", lambda: self.new_list(movies))
        if len(self.lists) > 1:
            sub.addAction("✏  Rinomina una lista…", self.rename_list)
            sub.addAction("🗑  Elimina una lista…", self.delete_list)
