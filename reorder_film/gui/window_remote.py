"""Il telefono come telecomando: la finestra con il QR e i comandi che arrivano dal telefono."""

from __future__ import annotations

from PySide6.QtCore import QEvent, Qt
from PySide6.QtGui import QKeyEvent
from PySide6.QtWidgets import QApplication, QDialog, QHBoxLayout, QLabel, QPushButton, QVBoxLayout

from . import theme
from .icons import set_icon
from .remote import RemoteServer, local_ip, new_token, qr_pixmap

_KEYS = {"up": Qt.Key.Key_Up, "down": Qt.Key.Key_Down, "left": Qt.Key.Key_Left, "right": Qt.Key.Key_Right,
         "ok": Qt.Key.Key_Return, "back": Qt.Key.Key_Escape, "play": Qt.Key.Key_Space}


class RemoteDialog(QDialog):
    def __init__(self, url: str | None, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Telefono come telecomando")
        self.stopped = False
        lay = QVBoxLayout(self)
        lay.setSizeConstraint(QVBoxLayout.SizeConstraint.SetMinimumSize)
        lay.setContentsMargins(30, 24, 30, 24)
        lay.setSpacing(14)
        title = QLabel("Il telefono come telecomando")
        title.setFont(theme.display_font(24))
        lay.addWidget(title)
        if url is None:
            msg = QLabel("Non trovo la rete di casa: il PC è collegato al Wi-Fi o al cavo di rete?")
            msg.setWordWrap(True)
            lay.addWidget(msg)
        else:
            sub = QLabel("Inquadra il codice con la fotocamera del telefono e apri il link. Il telefono deve "
                         "essere collegato alla stessa rete Wi-Fi del PC.", objectName="muted")
            sub.setWordWrap(True)
            lay.addWidget(sub)
            qr = QLabel()
            pm = qr_pixmap(url, scale=7)
            qr.setPixmap(pm)
            qr.setFixedSize(pm.width() + 20, pm.height() + 20)  # mai schiacciato: deve restare leggibile
            qr.setAlignment(Qt.AlignmentFlag.AlignCenter)
            qr.setStyleSheet("background: #ffffff; border-radius: 12px; padding: 10px;")
            lay.addWidget(qr, 0, Qt.AlignmentFlag.AlignHCenter)
            link = QLabel(url)
            link.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
            link.setAlignment(Qt.AlignmentFlag.AlignCenter)
            link.setStyleSheet(f"color: {theme.GOLD};")
            lay.addWidget(link)
            notes = QLabel(
                "<p style='line-height:150%; color:#8e8a9c'>Frecce, OK e Indietro comandano la collezione, la "
                "modalità TV e il lettore; c'è anche pausa e volume. Puoi salvare la pagina tra i preferiti del "
                "telefono: l'indirizzo resta lo stesso.<br>La prima volta Windows può chiedere il permesso del "
                "firewall: scegli <b>Reti private</b>.</p>")
            notes.setTextFormat(Qt.TextFormat.RichText)
            notes.setWordWrap(True)
            lay.addWidget(notes)
        buttons = QHBoxLayout()
        stop = QPushButton("Spegni il telecomando", objectName="ghostButton")
        set_icon(stop, "x", theme.TEXT)
        stop.clicked.connect(self._stop)
        done = QPushButton("Fatto", objectName="goldButton")
        done.clicked.connect(self.accept)
        buttons.addWidget(stop)
        buttons.addStretch(1)
        buttons.addWidget(done)
        lay.addLayout(buttons)
        self.setMinimumWidth(480)
        self.adjustSize()

    def _stop(self) -> None:
        self.stopped = True
        self.reject()


class RemoteMixin:
    remote: RemoteServer | None = None

    def open_remote(self) -> None:
        token = self.settings.extra.get("telecomando_token")
        if not token:
            token = self.settings.extra["telecomando_token"] = new_token()
            self.settings.save()
        if self.remote is None:
            self.remote = RemoteServer(token, self)
            self.remote.command.connect(self._remote_command)
            self.remote.search.connect(self._remote_search)
        try:
            self.remote.start()
        except OSError as exc:
            self.progress_label.setText(f"Telecomando non disponibile: {exc}")
            return
        dlg = RemoteDialog(self.remote.url(local_ip()), self)
        dlg.exec()
        if dlg.stopped:
            self.stop_remote()
            self.progress_label.setText("Telecomando spento")

    def stop_remote(self) -> None:
        if self.remote is not None:
            self.remote.stop()

    def _remote_target(self):
        """Dove va il tasto: un menu aperto, il lettore, la modalità TV, la scheda, la finestra."""
        popup = QApplication.activePopupWidget()
        if popup is not None:
            return popup
        player = getattr(self, "_player", None)
        if player is not None and player.isVisible():
            return player
        if getattr(self, "tv_view", None) is not None:
            return self.tv_view
        if self.detail_open():
            return self.detail_popup
        modal = QApplication.activeModalWidget()
        if modal is not None:
            return modal.focusWidget() or modal
        return QApplication.focusWidget() or self._current_view()

    def _remote_search(self, text: str) -> None:
        """Ricerca scritta sul telefono: in modalità TV filtra lì, altrimenti nella collezione."""
        player = getattr(self, "_player", None)
        if player is not None and player.isVisible():
            return  # mentre si guarda un film non si cambia niente sotto
        tv = getattr(self, "tv_view", None)
        if tv is not None:
            tv.close_detail()
            tv.picker = None
            tv.set_filter(text=text)
            tv.in_bar = not tv.rows   # risultati: si va sui titoli; nessuno: resta la barra
            tv.update()
            return
        if self.detail_open():
            self.close_detail()
        self.search_edit.setText(text)
        self._apply_search()
        if not self._in_home() and self.proxy.rowCount():
            view = self._current_view()           # le frecce del telefono scorrono i risultati
            view.setFocus()
            view.setCurrentIndex(self.proxy.index(0, 0))

    def _remote_command(self, name: str) -> None:
        player = getattr(self, "_player", None)
        if name in ("volup", "voldown"):
            if player is not None:
                player.volume.setValue(player.volume.value() + (10 if name == "volup" else -10))
            return
        if name == "tv":
            if player is not None:
                return
            if getattr(self, "tv_view", None) is None:
                self.enter_tv()
            else:
                self.exit_tv()
            return
        modal = QApplication.activeModalWidget()
        if modal is not None and hasattr(modal, "remote_key"):
            modal.remote_key(name)  # finestra degli episodi (modalità TV): comandi su misura
            return
        key = _KEYS.get(name)
        if key is None:
            return
        target = self._remote_target()
        for etype in (QEvent.Type.KeyPress, QEvent.Type.KeyRelease):
            QApplication.sendEvent(target, QKeyEvent(etype, key, Qt.KeyboardModifier.NoModifier))
