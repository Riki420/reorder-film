"""Modello dati condiviso da griglia e tabella, più il filtro di ricerca."""

from __future__ import annotations

from collections import OrderedDict
from pathlib import Path

from PySide6.QtCore import QAbstractTableModel, QModelIndex, QSortFilterProxyModel, Qt
from PySide6.QtGui import QColor, QImage, QPixmap

from ..organizer import MovieFile, split_part
from . import theme
from .widgets import MOVIE_ROLE, POSTER_ROLE
from .workers import PosterLoader

COLUMNS = ["Film", "Genere", "Nome attuale", "Nuovo percorso", "Stato", "Qualità"]
SIZE = "w342"
# Locandine grandi tenute in memoria (~0,7 MB l'una): con 10.000 film non possono stare
# tutte in RAM. Le altre restano nella cache su disco e si ricaricano in un attimo.
MAX_PIXMAPS = 400


class MovieModel(QAbstractTableModel):
    def __init__(self, loader: PosterLoader, parent=None):
        super().__init__(parent)
        self.movies: list[MovieFile] = []
        self.root: Path | None = None
        self.loader = loader
        self._pixmaps: OrderedDict[str, QPixmap] = OrderedDict()
        self._thumbs: dict[str, QPixmap] = {}
        self._rows_by_poster: dict[str, list[int]] = {}
        loader.loaded.connect(self._poster_loaded)

    # ------------------------------------------------------------------ dati
    def set_movies(self, movies: list[MovieFile], root: Path) -> None:
        self.beginResetModel()
        self.movies = movies
        self.root = root
        self.reindex_posters()
        self.endResetModel()

    def set_selected(self, movies: list[MovieFile], value: bool) -> None:
        """Spunta o toglie la spunta a più file insieme (tutti gli episodi di una serie)."""
        ids = {id(m) for m in movies}
        for row, m in enumerate(self.movies):
            if id(m) in ids:
                m.selected = value
                self.dataChanged.emit(self.index(row, 0), self.index(row, len(COLUMNS) - 1),
                                      [Qt.ItemDataRole.CheckStateRole])

    def remove_movie(self, movie: MovieFile) -> None:
        """Toglie un film dall'elenco (file eliminato)."""
        try:
            row = next(i for i, m in enumerate(self.movies) if m is movie)
        except StopIteration:
            return
        self.beginRemoveRows(QModelIndex(), row, row)
        del self.movies[row]
        self.endRemoveRows()
        self.reindex_posters()

    def reindex_posters(self) -> None:
        """Locandina -> righe che la usano (da richiamare quando cambia un abbinamento)."""
        index: dict[str, list[int]] = {}
        for row, m in enumerate(self.movies):
            if m.match and m.match.poster_path:
                index.setdefault(m.match.poster_path, []).append(row)
        self._rows_by_poster = index

    def note_match_changed(self, row: int) -> None:
        m = self.movies[row]
        if m.match and m.match.poster_path:
            rows = self._rows_by_poster.setdefault(m.match.poster_path, [])
            if row not in rows:
                rows.append(row)

    def movie_changed(self, row: int) -> None:
        """Il film della riga ha un nuovo abbinamento o nuovi dati: aggiorna indice e vista."""
        if 0 <= row < len(self.movies):
            self.note_match_changed(row)
            self.refresh_row(row)

    def refresh_row(self, row: int, roles: list | None = None) -> None:
        self.dataChanged.emit(self.index(row, 0), self.index(row, len(COLUMNS) - 1), roles or [])

    def refresh_all(self, roles: list | None = None) -> None:
        if self.movies:
            self.dataChanged.emit(self.index(0, 0), self.index(len(self.movies) - 1, len(COLUMNS) - 1), roles or [])

    def rowCount(self, parent=QModelIndex()) -> int:  # noqa: N802
        return 0 if parent.isValid() else len(self.movies)

    def columnCount(self, parent=QModelIndex()) -> int:  # noqa: N802
        return 0 if parent.isValid() else len(COLUMNS)

    def headerData(self, section, orientation, role=Qt.ItemDataRole.DisplayRole):  # noqa: N802
        if orientation == Qt.Orientation.Horizontal and role == Qt.ItemDataRole.DisplayRole:
            return COLUMNS[section]
        return None

    def flags(self, index):
        base = Qt.ItemFlag.ItemIsEnabled | Qt.ItemFlag.ItemIsSelectable
        if index.column() == 0:
            base |= Qt.ItemFlag.ItemIsUserCheckable
        return base

    def poster_pixmap(self, movie: MovieFile) -> QPixmap | None:
        if not movie.match or not movie.match.poster_path:
            return None
        key = f"{SIZE}{movie.match.poster_path}"
        pm = self._pixmaps.get(key)
        if pm is None:
            self.loader.request(movie.match.poster_path, SIZE)
        else:
            self._pixmaps.move_to_end(key)
        return pm

    def _thumb(self, movie: MovieFile) -> QPixmap | None:
        pm = self.poster_pixmap(movie)
        if pm is None:
            return None
        key = movie.match.poster_path
        th = self._thumbs.get(key)
        if th is None:
            th = pm.scaled(30, 45, Qt.AspectRatioMode.KeepAspectRatio, Qt.TransformationMode.SmoothTransformation)
            self._thumbs[key] = th
        return th

    def target_text(self, movie: MovieFile) -> str:
        if not movie.selected:
            return "— escluso —"
        if not movie.target:
            return ""
        if str(movie.target) == str(movie.path):
            return "✓ già in ordine"
        try:
            return str(movie.target.relative_to(self.root)) if self.root else str(movie.target)
        except ValueError:
            return str(movie.target)

    def data(self, index, role=Qt.ItemDataRole.DisplayRole):
        if not index.isValid():
            return None
        movie = self.movies[index.row()]
        col = index.column()
        if role == MOVIE_ROLE:
            return movie
        if role == POSTER_ROLE:
            return self.poster_pixmap(movie)
        if role == Qt.ItemDataRole.DisplayRole:
            if col == 0 and movie.kind == "episode":
                code = movie.episode.code if movie.episode and movie.episode.code else "episodio"
                text = f"📺 {movie.display_title()}  ·  {code}"
                return text + (f"  ·  {movie.episode_title}" if movie.episode_title else "")
            if col == 0:
                year = movie.display_year()
                text = f"{movie.display_title()} ({year})" if year else movie.display_title()
                part = split_part(movie)
                return f"{text}   ·   CD {part}" if part else text
            if col == 1:
                if movie.manual_genre:
                    return f"✎ {movie.manual_genre}"
                return movie.genre() or ("—" if movie.match else "")
            if col == 2:
                return movie.path.name
            if col == 3:
                return self.target_text(movie)
            if col == 5:
                return quality_label(movie)
            if col == 4:
                if movie.status == "Errore" and movie.error:
                    return movie.error
                if movie.is_manual and movie.status not in ("Fatto", "Ricerca…"):
                    return "Manuale"
                return movie.status
        if role == Qt.ItemDataRole.CheckStateRole and col == 0:
            return Qt.CheckState.Checked if movie.selected else Qt.CheckState.Unchecked
        if role == Qt.ItemDataRole.DecorationRole and col == 0:
            return self._thumb(movie)
        if role == Qt.ItemDataRole.ForegroundRole:
            if col == 4:
                if movie.is_manual and movie.status not in ("Fatto", "Ricerca…", "Errore"):
                    return QColor(theme.GOLD_TEXT)
                return QColor({
                    "Riconosciuto": theme.GREEN, "Fatto": theme.GREEN, "Non trovato": theme.ORANGE,
                    "Errore": theme.RED, "Ricerca…": theme.GOLD_TEXT, "Offline": theme.MUTED,
                }.get(movie.status, theme.MUTED))
            if col == 1:
                return QColor(theme.GOLD_TEXT)
            if col == 3 and movie.selected and movie.target and str(movie.target) == str(movie.path):
                return QColor(theme.GREEN)  # già in ordine
            if col in (2, 3) or not movie.selected:
                return QColor(theme.MUTED)
        if role == Qt.ItemDataRole.ToolTipRole and col in (2, 3):
            return str(movie.path) if col == 2 else (str(movie.target) if movie.target else None)
        return None

    def setData(self, index, value, role=Qt.ItemDataRole.EditRole):  # noqa: N802
        if role == Qt.ItemDataRole.CheckStateRole and index.column() == 0:
            if isinstance(value, int):
                value = Qt.CheckState(value)
            self.movies[index.row()].selected = value == Qt.CheckState.Checked
            self.refresh_row(index.row(), [Qt.ItemDataRole.CheckStateRole])
            return True
        return False

    # ------------------------------------------------------------- locandine
    def _poster_loaded(self, key: str, image: QImage) -> None:
        if not key.startswith(SIZE):
            return
        self._pixmaps[key] = QPixmap() if image.isNull() else QPixmap.fromImage(image)
        self._pixmaps.move_to_end(key)
        while len(self._pixmaps) > MAX_PIXMAPS:
            self._pixmaps.popitem(last=False)
        poster = key[len(SIZE):]
        for row in self._rows_by_poster.get(poster, ()):
            if row < len(self.movies):
                m = self.movies[row]
                if m.match and m.match.poster_path == poster:
                    self.refresh_row(row)

    def cached_pixmap(self, poster_path: str) -> QPixmap | None:
        return self._pixmaps.get(f"{SIZE}{poster_path}")


def quality_label(movie: MovieFile) -> str:
    v = movie.video
    if v is None or not v.quality:
        return ""
    text = v.quality + (" HDR" if v.hdr else "")
    if v.italian_audio is False:
        text += "  ·  ⚠ no audio ITA"
    return text


_QUALITY_RANK = {"4K": 4, "1080p": 3, "720p": 2, "SD": 1}

# Ordinamenti: chiave crescente; per "recenti", voto, qualità si inverte nel proxy
SORTS = {
    "title": lambda m: m.display_title().lower(),
    "added": lambda m: -max([m.added or 0] + [e.added or 0 for e in m.series_group]),
    "year_desc": lambda m: -(m.display_year() or 0),
    "year_asc": lambda m: m.display_year() or 9999,
    "vote": lambda m: -(m.match.vote if m.match else 0),
    "duration": lambda m: -(m.video.duration_ms if m.video else 0),
    "quality": lambda m: -_QUALITY_RANK.get(m.video.quality if m.video else None, 0),
    # Riorganizza: prima i «da verificare», poi quelli da sistemare, in fondo quelli già in ordine
    "organize": lambda m: 0 if m.needs_review else (1 if is_pending(m) else 2),
}


def is_pending(m: MovieFile) -> bool:
    """Il file cambierà nome o cartella con il prossimo «Ciak, si gira!»."""
    return bool(m.selected and m.target and str(m.target) != str(m.path))


def is_in_order(m: MovieFile) -> bool:
    return not m.needs_review and not (m.target and str(m.target) != str(m.path))


class MovieFilter(QSortFilterProxyModel):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.hide_elsewhere = False  # Riorganizza: niente film degli altri dischi
        self.text = ""
        self.genre = ""
        self.director = ""
        self.quality = ""  # "" | 4K | 1080p | 720p | SD | noita | unknown
        self.content = ""  # "" tutto | "film" | "tv"
        # Locandine e Home: una scheda per serie (il primo episodio); l'Elenco mostra ogni file
        self.cards = True
        self.sort_mode = "column"  # "column" = clic sull'intestazione dell'elenco
        self.saga_ids: set[int] = set()  # saghe con almeno 2 film (filtro «Saghe»)
        self.period = ""  # "" tutti | "d1990" decennio | "y1994" anno | "none" anno sconosciuto
        self.status = "all"  # all | matched | unmatched | manual | dup | saga | list:<nome>
        self._lists: dict[str, set[str]] = {}
        self._list_key = None  # MovieFile -> chiave della lista (dall'archivio)
        self.watched_of = None  # MovieFile -> visto? (dal lettore integrato)
        self.setSortCaseSensitivity(Qt.CaseSensitivity.CaseInsensitive)

    def set_filters(self, text: str | None = None, genre: str | None = None, status: str | None = None,
                    director: str | None = None, period: str | None = None, quality: str | None = None,
                    content: str | None = None) -> None:
        if content is not None:
            self.content = content
        if quality is not None:
            self.quality = quality
        if period is not None:
            self.period = period
        if director is not None:
            self.director = director
        if text is not None:
            self.text = text.lower().strip()
        if genre is not None:
            self.genre = genre
        if status is not None:
            self.status = status
        self.invalidateFilter()

    def set_lists(self, lists: dict[str, list[str]], key) -> None:
        self._lists = {name: set(items) for name, items in lists.items()}
        self._list_key = key
        if self.status.startswith("list:"):
            self.invalidateFilter()

    def filterAcceptsRow(self, row, parent) -> bool:  # noqa: N802
        movie: MovieFile = self.sourceModel().movies[row]
        if self.hide_elsewhere and movie.elsewhere:
            return False  # in Riorganizza solo il disco aperto
        if self.cards and movie.kind == "episode" and movie.series_group and not movie.series_rep:
            return False
        if self.content == "film" and movie.kind != "film":
            return False
        if self.content == "tv" and movie.kind != "episode":
            return False
        if self.status == "matched" and (movie.needs_review or movie.status == "Ricerca…"):
            return False
        if self.status == "unmatched" and not movie.needs_review:
            return False
        if self.status == "manual" and not movie.is_manual:
            return False
        if self.status == "pending" and not (movie.target and str(movie.target) != str(movie.path)):
            return False
        if self.status == "inorder" and not is_in_order(movie):
            return False
        if self.status == "dup" and movie.copies < 2:
            return False
        if self.status == "saga" and not (movie.match and movie.match.collection_id in self.saga_ids):
            return False
        if self.status.startswith("list:"):
            items = self._lists.get(self.status[5:], ())
            if self._list_key is None or self._list_key(movie) not in items:
                return False
        if self.status in ("watched", "unwatched") and self.watched_of is not None:
            if self.watched_of(movie) != (self.status == "watched"):
                return False
        if self.genre and self.genre not in movie.genres():
            return False
        if self.quality:
            v = movie.video
            if self.quality == "noita":
                if v is None or v.italian_audio is not False:
                    return False
            elif self.quality == "unknown":
                if v is not None and v.quality:
                    return False
            elif v is None or v.quality != self.quality:
                return False
        if self.period:
            year = movie.display_year()
            if self.period == "none":
                if year:
                    return False
            elif not year:
                return False
            elif self.period[0] == "d" and year // 10 * 10 != int(self.period[1:]):
                return False
            elif self.period[0] == "y" and year != int(self.period[1:]):
                return False
        if self.director and not (movie.match and self.director in (movie.match.directors or [])):
            return False
        if self.text:
            extra = f"{movie.match.original_title} {' '.join(movie.match.directors or [])}" if movie.match else ""
            hay = f"{movie.display_title()} {movie.path.name} {extra}".lower()
            if self.text not in hay:
                return False
        return True

    def set_sort(self, mode: str) -> None:
        """Ordina le locandine (titolo, aggiunti di recente, anno, voto, durata, qualità)."""
        self.sort_mode = mode
        self.invalidate()
        self.sort(0, Qt.SortOrder.AscendingOrder)

    def lessThan(self, left, right) -> bool:  # noqa: N802
        key = SORTS.get(self.sort_mode)
        if key is None:
            return super().lessThan(left, right)
        movies = self.sourceModel().movies
        a, b = movies[left.row()], movies[right.row()]
        ka, kb = key(a), key(b)
        if ka != kb:
            return ka < kb
        return a.display_title().lower() < b.display_title().lower()

