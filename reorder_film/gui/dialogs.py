"""Finestre di dialogo: impostazioni (chiave TMDb) e ricerca manuale di un film."""

from __future__ import annotations

from PySide6.QtCore import QSize, Qt, QTimer, QUrl
from PySide6.QtGui import QDesktopServices, QIcon, QImage, QPixmap
from PySide6.QtWidgets import (
    QButtonGroup, QCheckBox, QDialog, QGridLayout, QHBoxLayout, QLabel, QLineEdit, QListWidget,
    QListWidgetItem, QPushButton, QSpinBox, QVBoxLayout, QWidget,
)

from ..config import Settings
from ..organizer import MovieFile, new_base_name
from ..parser import safe_filename
from ..tmdb import MovieMatch, TMDbClient
from . import theme
from .widgets import logo_pixmap
from .workers import CallWorker, PosterLoader, start_thread

TMDB_API_PAGE = "https://www.themoviedb.org/settings/api"


class SettingsDialog(QDialog):
    def __init__(self, settings: Settings, parent: QWidget | None = None, first_run: bool = False,
                 on_backups=None):
        super().__init__(parent)
        self.settings = settings
        self.setWindowTitle("Impostazioni")
        self.setMinimumWidth(560)
        self._worker: CallWorker | None = None

        lay = QVBoxLayout(self)
        lay.setContentsMargins(28, 24, 28, 24)
        lay.setSpacing(14)

        head = QHBoxLayout()
        logo = QLabel()
        logo.setPixmap(logo_pixmap(56))
        head.addWidget(logo)
        titles = QVBoxLayout()
        t = QLabel("Benvenuto in sala!" if first_run else "Impostazioni")
        t.setFont(theme.display_font(24))
        s = QLabel("Per riconoscere titoli e generi serve una chiave gratuita di The Movie Database.")
        s.setObjectName("muted")
        s.setWordWrap(True)
        titles.addWidget(t)
        titles.addWidget(s)
        head.addLayout(titles, 1)
        lay.addLayout(head)

        steps = QLabel(
            "<ol style='margin-left:-20px; line-height:150%'>"
            "<li>Crea un account gratuito su <b>themoviedb.org</b></li>"
            "<li>Vai su <i>Impostazioni → API</i> e richiedi una chiave (uso personale)</li>"
            "<li>Copia la <b>Chiave API</b> oppure il <b>Token di accesso in lettura</b> e incollalo qui</li>"
            "</ol>"
        )
        steps.setTextFormat(Qt.TextFormat.RichText)
        steps.setWordWrap(True)
        lay.addWidget(steps)

        open_btn = QPushButton("Apri la pagina delle chiavi TMDb  ↗")
        open_btn.setObjectName("ghostButton")
        open_btn.clicked.connect(lambda: QDesktopServices.openUrl(QUrl(TMDB_API_PAGE)))
        lay.addWidget(open_btn, 0, Qt.AlignmentFlag.AlignLeft)

        label = QLabel("CHIAVE API TMDB")
        label.setObjectName("sectionTitle")
        lay.addWidget(label)
        row = QHBoxLayout()
        self.key_edit = QLineEdit(settings.api_key)
        self.key_edit.setPlaceholderText("Incolla qui la chiave…")
        self.key_edit.setEchoMode(QLineEdit.EchoMode.Password)
        row.addWidget(self.key_edit, 1)
        self.show_btn = QPushButton("👁")
        self.show_btn.setObjectName("iconButton")
        self.show_btn.setCheckable(True)
        self.show_btn.setToolTip("Mostra/nascondi")
        self.show_btn.toggled.connect(
            lambda on: self.key_edit.setEchoMode(QLineEdit.EchoMode.Normal if on else QLineEdit.EchoMode.Password)
        )
        row.addWidget(self.show_btn)
        lay.addLayout(row)

        self.subfolders = QCheckBox("Cerca i film anche nelle sottocartelle")
        self.subfolders.setChecked(settings.include_subfolders)
        lay.addWidget(self.subfolders)

        if on_backups is not None:
            label = QLabel("COPIE DI SICUREZZA DELL'ARCHIVIO")
            label.setObjectName("sectionTitle")
            lay.addWidget(label)
            note = QLabel("Ogni analisi salva sul PC una copia dei tuoi dati (quale film è ogni file e le scelte "
                          "fatte a mano), non dei video. Si tengono le ultime 10.")
            note.setObjectName("muted")
            note.setWordWrap(True)
            lay.addWidget(note)
            backups_btn = QPushButton("🗂  Ripristina una copia di sicurezza…")
            backups_btn.setObjectName("ghostButton")

            def open_backups() -> None:
                self.reject()
                QTimer.singleShot(0, on_backups)

            backups_btn.clicked.connect(open_backups)
            lay.addWidget(backups_btn, 0, Qt.AlignmentFlag.AlignLeft)

        self.status = QLabel("")
        self.status.setWordWrap(True)
        lay.addWidget(self.status)

        from .attribution import notice_widget

        lay.addWidget(notice_widget(self))

        buttons = QHBoxLayout()
        buttons.addStretch(1)
        cancel = QPushButton("Annulla")
        cancel.setObjectName("ghostButton")
        cancel.clicked.connect(self.reject)
        self.save_btn = QPushButton("Verifica e salva")
        self.save_btn.setObjectName("goldButton")
        self.save_btn.setDefault(True)
        self.save_btn.clicked.connect(self._verify)
        buttons.addWidget(cancel)
        buttons.addWidget(self.save_btn)
        lay.addLayout(buttons)

    def _set_status(self, text: str, color: str) -> None:
        self.status.setText(text)
        self.status.setStyleSheet(f"color: {color};")

    def _verify(self) -> None:
        key = self.key_edit.text().strip()
        if not key:
            self._set_status("Inserisci la chiave API.", theme.RED)
            return
        self.save_btn.setEnabled(False)
        self._set_status("Verifica in corso…", theme.GOLD)
        self._pending_key = key
        client = TMDbClient(key)
        self._worker = CallWorker(client.validate)
        self._worker.result.connect(self._ok)
        self._worker.error.connect(self._fail)
        start_thread(self._worker)

    def _ok(self, _result=None) -> None:
        self.settings.api_key = self._pending_key
        self.settings.include_subfolders = self.subfolders.isChecked()
        self.settings.save()
        self.accept()

    def _fail(self, message: str) -> None:
        self.save_btn.setEnabled(True)
        self._set_status(f"✖ {message}", theme.RED)


class ManualSearchDialog(QDialog):
    """Permette di correggere a mano il film associato a un file."""

    def __init__(self, movie: MovieFile, client: TMDbClient, loader: PosterLoader, parent: QWidget | None = None,
                 media: str = "movie"):
        super().__init__(parent)
        self.movie = movie
        self.client = client
        self.media = media
        noun = "la serie" if media == "tv" else "il film"
        self.loader = loader
        self.chosen: MovieMatch | None = None
        self.cleared = False
        self._worker: CallWorker | None = None
        self._results: list[MovieMatch] = []
        self.setWindowTitle(f"Cerca {noun}")
        self.resize(760, 600)

        lay = QVBoxLayout(self)
        lay.setContentsMargins(24, 20, 24, 20)
        lay.setSpacing(12)
        t = QLabel(f"Cerca {noun} giust{'a' if media == 'tv' else 'o'}")
        t.setFont(theme.display_font(22))
        lay.addWidget(t)
        f = QLabel(f"File: {movie.path.name}")
        f.setObjectName("muted")
        f.setWordWrap(True)
        lay.addWidget(f)

        row = QHBoxLayout()
        self.query = QLineEdit(movie.parsed.title)
        self.query.setPlaceholderText("Titolo della serie" if media == "tv" else "Titolo del film")
        self.query.returnPressed.connect(self._search)
        self.year = QSpinBox()
        self.year.setRange(0, 2100)
        self.year.setSpecialValueText("Anno")
        self.year.setValue(movie.parsed.year or 0)
        self.year.setFixedWidth(90)
        btn = QPushButton("Cerca")
        btn.setObjectName("goldButton")
        btn.clicked.connect(self._search)
        row.addWidget(self.query, 1)
        row.addWidget(self.year)
        row.addWidget(btn)
        lay.addLayout(row)

        self.results = QListWidget()
        self.results.setIconSize(QSize(46, 69))
        self.results.setSpacing(3)
        self.results.setStyleSheet(
            f"QListWidget {{ background: {theme.SURFACE}; border: 1px solid {theme.BORDER}; border-radius: 12px; padding: 6px; }}"
            f"QListWidget::item {{ padding: 6px; border-radius: 8px; }}"
            f"QListWidget::item:selected {{ background: {theme.SURFACE_3}; color: {theme.GOLD}; }}"
            f"QListWidget::item:hover {{ background: {theme.SURFACE_2}; }}"
        )
        self.results.itemDoubleClicked.connect(lambda _i: self._choose())
        lay.addWidget(self.results, 1)

        self.status = QLabel("")
        self.status.setObjectName("muted")
        lay.addWidget(self.status)

        buttons = QHBoxLayout()
        clear = QPushButton("Segna come non riconosciuto")
        clear.setObjectName("ghostButton")
        clear.clicked.connect(self._clear)
        buttons.addWidget(clear)
        buttons.addStretch(1)
        cancel = QPushButton("Annulla")
        cancel.setObjectName("ghostButton")
        cancel.clicked.connect(self.reject)
        ok = QPushButton("Usa questo film")
        ok.setObjectName("goldButton")
        ok.clicked.connect(self._choose)
        buttons.addWidget(cancel)
        buttons.addWidget(ok)
        lay.addLayout(buttons)

        self.loader.loaded.connect(self._poster_loaded)
        self._search()

    def _search(self) -> None:
        q = self.query.text().strip()
        if not q:
            return
        year = self.year.value() or None
        self.status.setText("Ricerca…")
        self.results.clear()
        client = self.client
        search = client.search_tv if self.media == "tv" else client.search
        self._worker = CallWorker(lambda: search(q, year) or (search(q) if year else []))
        self._worker.result.connect(self._show)
        self._worker.error.connect(self._on_error)
        start_thread(self._worker)

    def _on_error(self, message: str) -> None:
        if self.sender() is self._worker:
            self.status.setText(f"Errore: {message}")

    def _show(self, results: list[MovieMatch]) -> None:
        if self.sender() is not self._worker:
            return  # risultato di una ricerca precedente, ormai superata
        self._results = results
        self.results.clear()
        self.status.setText(f"{len(results)} risultati" if results else "Nessun risultato: prova con il titolo originale.")
        for m in results:
            year = f" ({m.year})" if m.year else ""
            genre = f"   ·   {m.genre}" if m.genre else ""
            orig = f"\n{m.original_title}" if m.original_title and m.original_title != m.title else ""
            item = QListWidgetItem(f"{m.title}{year}{genre}{orig}")
            item.setData(Qt.ItemDataRole.UserRole, m)
            placeholder = QPixmap(46, 69)
            placeholder.fill(Qt.GlobalColor.transparent)
            item.setIcon(QIcon(placeholder))
            self.results.addItem(item)
            if m.poster_path:
                self.loader.request(m.poster_path, "w92")
        if results:
            self.results.setCurrentRow(0)

    def _poster_loaded(self, key: str, image: QImage) -> None:
        if not key.startswith("w92") or image.isNull():
            return
        path = key[3:]
        for i in range(self.results.count()):
            item = self.results.item(i)
            m: MovieMatch = item.data(Qt.ItemDataRole.UserRole)
            if m.poster_path == path:
                item.setIcon(QIcon(QPixmap.fromImage(image)))

    def _choose(self) -> None:
        item = self.results.currentItem()
        if item is None:
            return
        self.chosen = item.data(Qt.ItemDataRole.UserRole)
        self.accept()

    def _clear(self) -> None:
        self.cleared = True
        self.accept()

    def done(self, result: int) -> None:  # noqa: D401
        try:
            self.loader.loaded.disconnect(self._poster_loaded)
        except (RuntimeError, TypeError):
            pass
        super().done(result)


# Generi di TMDb in italiano: usati se la lista non è ancora stata scaricata.
DEFAULT_GENRES = [
    "Azione", "Avventura", "Animazione", "Commedia", "Crime", "Documentario", "Dramma",
    "Famiglia", "Fantasy", "Fantascienza", "Guerra", "Horror", "Musica", "Mistero",
    "Romance", "Sportivo", "Storia", "Televisione film", "Thriller", "Western",
]


class GenreDialog(QDialog):
    """Scelta manuale del genere (e, per i film non riconosciuti, di titolo e anno)."""

    COLUMNS = 4

    def __init__(self, movies: list[MovieFile], genres: list[str], parent: QWidget | None = None):
        super().__init__(parent)
        self.movies = movies
        self.single = movies[0] if len(movies) == 1 else None
        self.editable_identity = self.single is not None and self.single.match is None
        self.reset_genre = False
        self.result_genre: str | None = None
        self.result_title: str | None = None
        self.result_year: int | None = None

        self.setWindowTitle("Scegli il genere")
        self.setMinimumWidth(620)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(26, 22, 26, 22)
        lay.setSpacing(12)

        title = QLabel("Scegli il genere" if not self.editable_identity else "Sistema il film a mano")
        title.setFont(theme.display_font(24))
        lay.addWidget(title)
        if self.single:
            sub = QLabel(f"File: {self.single.path.name}")
        else:
            sub = QLabel(f"{len(movies)} film selezionati: riceveranno tutti lo stesso genere.")
        sub.setObjectName("muted")
        sub.setWordWrap(True)
        lay.addWidget(sub)

        # --- titolo e anno (solo per un film non riconosciuto)
        if self.editable_identity:
            m = self.single
            row = QHBoxLayout()
            col1, col2 = QVBoxLayout(), QVBoxLayout()
            col1.addWidget(QLabel("TITOLO", objectName="sectionTitle"))
            self.title_edit = QLineEdit(m.manual_title or m.parsed.title)
            self.title_edit.setPlaceholderText("Titolo del film")
            col1.addWidget(self.title_edit)
            col2.addWidget(QLabel("ANNO", objectName="sectionTitle"))
            self.year_spin = QSpinBox()
            self.year_spin.setRange(0, 2100)
            self.year_spin.setSpecialValueText("—")
            self.year_spin.setValue(m.manual_year or m.parsed.year or 0)
            self.year_spin.setFixedWidth(110)
            col2.addWidget(self.year_spin)
            row.addLayout(col1, 1)
            row.addLayout(col2)
            lay.addLayout(row)
            self.title_edit.textChanged.connect(self._update_preview)
            self.year_spin.valueChanged.connect(self._update_preview)
        elif self.single and self.single.match:
            m = self.single.match
            info = QLabel(f"Film riconosciuto da TMDb: <b>{m.title}</b>{f' ({m.year})' if m.year else ''}"
                          f"<br><span style='color:{theme.MUTED}'>Genere TMDb: {m.genre or 'nessuno'}</span>")
            info.setTextFormat(Qt.TextFormat.RichText)
            lay.addWidget(info)

        # --- generi a pillola
        lay.addSpacing(4)
        lay.addWidget(QLabel("GENERE", objectName="sectionTitle"))
        current = self._current_genre()
        names = list(dict.fromkeys([*genres, *( [current] if current else [] )]))
        names.sort(key=str.lower)
        grid = QGridLayout()
        grid.setSpacing(8)
        self.group = QButtonGroup(self)
        self.group.setExclusive(True)
        for i, name in enumerate(names):
            btn = QPushButton(name, objectName="genreChip", checkable=True)
            btn.setCursor(Qt.CursorShape.PointingHandCursor)
            btn.setChecked(name == current)
            self.group.addButton(btn)
            grid.addWidget(btn, i // self.COLUMNS, i % self.COLUMNS)
        self.group.buttonClicked.connect(self._chip_clicked)
        lay.addLayout(grid)

        custom_row = QHBoxLayout()
        self.custom = QLineEdit()
        self.custom.setPlaceholderText("…oppure scrivi un genere tuo (es. Saghe, Cinepanettoni)")
        self.custom.textEdited.connect(self._custom_edited)
        custom_row.addWidget(self.custom, 1)
        lay.addLayout(custom_row)

        self.preview = QLabel("")
        self.preview.setWordWrap(True)
        self.preview.setStyleSheet(f"color: {theme.GOLD};")
        lay.addWidget(self.preview)

        # --- pulsanti
        buttons = QHBoxLayout()
        if any(m.manual_genre for m in movies) and any(m.match for m in movies):
            reset = QPushButton("↺  Usa il genere di TMDb", objectName="ghostButton")
            reset.clicked.connect(self._reset)
            buttons.addWidget(reset)
        buttons.addStretch(1)
        cancel = QPushButton("Annulla", objectName="ghostButton")
        cancel.clicked.connect(self.reject)
        self.ok = QPushButton("Salva", objectName="goldButton")
        self.ok.setDefault(True)
        self.ok.clicked.connect(self._accept)
        buttons.addWidget(cancel)
        buttons.addWidget(self.ok)
        lay.addLayout(buttons)
        self._update_preview()

    def _current_genre(self) -> str | None:
        found = {m.genre() for m in self.movies}
        return found.pop() if len(found) == 1 else None

    def _chosen_genre(self) -> str | None:
        text = self.custom.text().strip()
        if text:
            return safe_filename(text[:1].upper() + text[1:])
        btn = self.group.checkedButton()
        return btn.text() if btn else None

    def _chip_clicked(self, _btn) -> None:
        self.custom.clear()
        self._update_preview()

    def _custom_edited(self, text: str) -> None:
        if text.strip():
            # deseleziona le pillole: vale il testo scritto
            self.group.setExclusive(False)
            for b in self.group.buttons():
                b.setChecked(False)
            self.group.setExclusive(True)
        self._update_preview()

    def _update_preview(self) -> None:
        genre = self._chosen_genre()
        if self.single:
            m = self.single
            if self.editable_identity:
                t = self.title_edit.text().strip()
                y = self.year_spin.value() or None
                name = safe_filename(f"{t} ({y})" if y else t) if t else m.path.stem
                if t and m.parsed.part:
                    name += f" - CD{m.parsed.part}"
                ext = m.path.suffix.lower() if t else m.path.suffix
            else:
                name, ext = new_base_name(m), m.path.suffix.lower()
            folder = genre or "?"
            self.preview.setText(f"Diventerà:  {folder}\{name}{ext}")
        else:
            self.preview.setText(f"Cartella:  {genre}\\" if genre else "Scegli un genere.")
        self.ok.setEnabled(bool(genre) or (self.editable_identity and bool(self.title_edit.text().strip())))

    def _reset(self) -> None:
        self.reset_genre = True
        self.accept()

    def _accept(self) -> None:
        self.result_genre = self._chosen_genre()
        if self.editable_identity:
            self.result_title = self.title_edit.text().strip() or None
            self.result_year = self.year_spin.value() or None
        self.accept()
