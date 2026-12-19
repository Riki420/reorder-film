"""Preferiti e liste personali: salvati nell'archivio sull'hard disk, diventano righe
della Home e voci del filtro «Stato»."""

from __future__ import annotations

from PySide6.QtWidgets import QInputDialog, QLineEdit, QMenu, QMessageBox

from .. import APP_NAME
from ..organizer import MovieFile
from . import theme
from .icons import icon
from .my_lists import FAVORITES, ListEntry, MyListsDialog, list_entries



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

    def toggle_favorite_from_poster(self, movie: MovieFile) -> None:
        """Il cuore sulla locandina: aggiunge o toglie dai Preferiti senza aprire la scheda."""
        self.toggle_favorite([movie])
        for view in (self.grid, *self.home._carousels):
            view.viewport().update()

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

    def _pick_list(self, title: str, name: str | None) -> str | None:
        names = [n for n in self.lists if n != FAVORITES]
        if not names or not self._lists_ready():
            return None
        if name is not None:
            return name if name in names else None
        name, ok = QInputDialog.getItem(self, title, "Lista:", names, 0, False)
        return name if ok else None

    def rename_list(self, old: str | None = None) -> None:
        old = self._pick_list("Rinomina una lista", old)
        if old is None:
            return
        new = self._ask_list_name("Rinomina una lista", "Nuovo nome:", old)
        if new and new != old:
            self.library.rename_list(old, new)
            self._load_lists()
            self._lists_changed()

    def delete_list(self, name: str | None = None) -> None:
        name = self._pick_list("Elimina una lista", name)
        if name is None:
            return
        n = len(self.lists.get(name, []))
        if QMessageBox.question(self, APP_NAME, f"Eliminare la lista «{name}» ({n} titoli)?\n"
                                "I film restano dove sono: si toglie solo la lista.") != QMessageBox.StandardButton.Yes:
            return
        self.library.delete_list(name)
        self._load_lists(rebuild=True)

    def list_entries(self) -> list[ListEntry]:
        key = self.library.list_key if self._lists_ready() else None
        return list_entries(self.model.movies, self.lists, key)

    def show_my_lists(self) -> None:
        """«Le mie liste»: tutte le liste, ognuna con le sue locandine."""
        if not self._lists_ready():
            QMessageBox.information(self, APP_NAME, "Le liste si salvano nell'archivio sull'hard disk: "
                                                    "scegli la cartella dei film e premi «Analizza».")
            return
        MyListsDialog(self.list_entries, self.model.poster_pixmap, self.loader, self.open_list,
                      lambda: self.new_list([]), self.rename_list, self.delete_list, self).exec()

    def open_list(self, name: str) -> None:
        """Le locandine di una lista, con tutti gli altri filtri azzerati."""
        if not any(e.name == name and e.movies for e in self.list_entries()):
            QMessageBox.information(self, APP_NAME, f"La lista «{name}» è vuota: aggiungi titoli col tasto destro "
                                                    "su una locandina.")
            return
        if self.proxy.content:
            self._set_content("")
        self._see_all({"status": f"list:{name}"})
        self.progress_label.setText(f"Lista «{name}»: torna a tutti i titoli con «Azzera filtri» o dalla Home")

    def _add_list_actions(self, menu: QMenu, movies: list[MovieFile]) -> None:
        """♥ Preferiti e il sottomenu delle liste, per il tasto destro e la scheda."""
        fav = all(self.in_list(FAVORITES, m) for m in movies)
        menu.addAction(icon("heart-fill" if fav else "heart", "#ff4d63" if fav else theme.TEXT),
                       "Togli dai Preferiti" if fav else "Aggiungi ai Preferiti",
                       lambda: self.toggle_favorite(movies))
        sub = menu.addMenu(icon("list", theme.TEXT), "Liste")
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
        sub.addAction(icon("plus", theme.TEXT), "Nuova lista…", lambda: self.new_list(movies))
        sub.addAction(icon("list", theme.TEXT), "Le mie liste…", self.show_my_lists)
        if len(self.lists) > 1:
            sub.addAction(icon("edit", theme.TEXT), "Rinomina una lista…", self.rename_list)
            sub.addAction(icon("trash", theme.TEXT), "Elimina una lista…", self.delete_list)
