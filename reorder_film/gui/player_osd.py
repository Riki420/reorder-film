"""Le scritte del lettore sopra il video: l'indicatore al centro (pausa, ±10 s, volume,
velocità…) e la schermata di pausa con titolo e trama.

Come i sottotitoli, è una finestrella trasparente a parte: il video di Qt sta in una
finestra sua e non ci si può disegnare sopra."""

from __future__ import annotations

import time
from dataclasses import dataclass

from PySide6.QtCore import QPoint, QRect, QRectF, Qt, QTimer
from PySide6.QtGui import QColor, QFont, QLinearGradient, QPainter, QPainterPath
from PySide6.QtWidgets import QWidget

from . import theme

FLASH_S = 0.75      # l'indicatore resta pieno…
FLASH_FADE_S = 0.35  # …poi sfuma


@dataclass
class PauseInfo:
    kicker: str        # «FILM» / «SERIE TV · S01E02»
    title: str
    meta: str          # anno · generi · durata
    overview: str
    position: float    # 0–1
    where: str         # «Arrivato a 45:12 di 1:52:00   ·   finisce alle 22:47»


class PlayerOsd(QWidget):
    def __init__(self, owner: QWidget):
        flags = (Qt.WindowType.Tool | Qt.WindowType.FramelessWindowHint | Qt.WindowType.WindowTransparentForInput
                 | Qt.WindowType.WindowDoesNotAcceptFocus | Qt.WindowType.NoDropShadowWindowHint)
        super().__init__(owner, flags)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating)
        self.flash_symbol = ""
        self.flash_text = ""
        self.flash_gauge: float | None = None
        self._flash_t0 = 0.0
        self.pause: PauseInfo | None = None
        self._pause_t0 = 0.0
        self._tick = QTimer(self, interval=16, timeout=self._step)
        self.hide()

    # ------------------------------------------------------------ comandi
    def follow(self, target: QWidget) -> None:
        if target.isVisible():
            self.setGeometry(QRect(target.mapToGlobal(QPoint(0, 0)), target.size()))

    def flash(self, symbol: str, text: str = "", gauge: float | None = None) -> None:
        """L'indicatore al centro, per un attimo (un nuovo tasto lo rinnova)."""
        self.flash_symbol, self.flash_text, self.flash_gauge = symbol, text, gauge
        self._flash_t0 = time.monotonic()
        self._wake()

    def set_pause(self, info: PauseInfo | None) -> None:
        if info is None:
            if self.pause is not None:  # via la schermata di pausa (senza riaprire nulla)
                self.pause = None
                if not self.flashing:
                    self._tick.stop()
                    self.hide()
                self.update()
            return
        self.pause = info
        self._pause_t0 = time.monotonic()
        self._wake()

    def shutdown(self) -> None:
        """Il lettore si chiude: niente più disegni né timer."""
        self._tick.stop()
        self.pause = None
        self.flash_symbol = ""
        self.hide()

    @property
    def flashing(self) -> bool:
        return bool(self.flash_symbol) and time.monotonic() - self._flash_t0 < FLASH_S + FLASH_FADE_S

    def _wake(self) -> None:
        if not self.isVisible():
            self.show()
        self.raise_()
        self._tick.start()
        self.update()

    def _step(self) -> None:
        busy = self.flashing or (self.pause is not None and time.monotonic() - self._pause_t0 < 0.6)
        if not busy:
            self._tick.stop()
            if self.pause is None:
                self.flash_symbol = ""
                self.hide()
        self.update()

    # ------------------------------------------------------------ disegno
    def paintEvent(self, _event) -> None:  # noqa: N802
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        if self.pause is not None:
            p.setOpacity(min(1.0, (time.monotonic() - self._pause_t0) / 0.5))
            self._paint_pause(p)
            p.setOpacity(1.0)
        if self.flashing:
            t = time.monotonic() - self._flash_t0
            p.setOpacity(1.0 if t < FLASH_S else max(0.0, 1 - (t - FLASH_S) / FLASH_FADE_S))
            self._paint_flash(p)
        p.end()

    def _paint_flash(self, p: QPainter) -> None:
        w, h = self.width(), self.height()
        size = max(150, h // 5)
        box = QRectF((w - size * 1.35) / 2, (h - size) / 2, size * 1.35, size)
        path = QPainterPath()
        path.addRoundedRect(box, size / 7, size / 7)
        p.fillPath(path, QColor(10, 10, 16, 175))
        p.setPen(QColor(255, 255, 255, 34))
        p.drawPath(path)
        sym = QFont("Segoe UI Symbol")
        sym.setPixelSize(int(size * 0.36))
        p.setFont(sym)
        p.setPen(QColor("#ffffff"))
        sym_rect = QRectF(box.left(), box.top() + size * 0.1, box.width(), size * 0.5)
        p.drawText(sym_rect, Qt.AlignmentFlag.AlignCenter, self.flash_symbol)
        if self.flash_gauge is not None:  # volume: la barretta
            track = QRectF(box.left() + box.width() * 0.18, box.top() + size * 0.66, box.width() * 0.64, 6)
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(QColor(255, 255, 255, 50))
            p.drawRoundedRect(track, 3, 3)
            p.setBrush(QColor(theme.GOLD))
            p.drawRoundedRect(QRectF(track.left(), track.top(), track.width() * max(0.0, min(1.0, self.flash_gauge)),
                                     track.height()), 3, 3)
        if self.flash_text:
            font = theme.display_font(max(16, int(size * 0.15)), bold=False)
            p.setFont(font)
            p.setPen(QColor("#f3efe6"))
            text_rect = QRectF(box.left(), box.top() + size * 0.72, box.width(), size * 0.22)
            p.drawText(text_rect, Qt.AlignmentFlag.AlignCenter, self.flash_text)

    def _paint_pause(self, p: QPainter) -> None:
        """Come al cinema di casa: a sinistra, su una sfumatura scura, di cosa si tratta e dove sei."""
        info = self.pause
        w, h = self.width(), self.height()
        shade = QLinearGradient(0, 0, w * 0.75, 0)
        shade.setColorAt(0.0, QColor(0, 0, 0, 225))
        shade.setColorAt(0.55, QColor(0, 0, 0, 150))
        shade.setColorAt(1.0, QColor(0, 0, 0, 0))
        p.fillRect(self.rect(), shade)
        x = int(w * 0.07)
        tw = int(w * 0.45)
        y = int(h * 0.26)
        p.setPen(QColor(theme.GOLD))
        p.setFont(theme.display_font(max(15, h // 48), bold=False))
        p.drawText(QRect(x, y, tw, h // 24), Qt.AlignmentFlag.AlignLeft, f"IN PAUSA   ·   {info.kicker}")
        y += h // 20
        size = max(30, h // 10)
        flags = Qt.TextFlag.TextWordWrap | Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignTop
        while True:  # il titolo si rimpicciolisce finché sta in due righe
            p.setFont(theme.display_font(size))
            bound = p.boundingRect(QRect(x, y, tw, 10_000), flags, info.title)
            if bound.height() <= p.fontMetrics().lineSpacing() * 2 + 4 or size <= 24:
                break
            size = int(size * 0.9)
        p.setPen(QColor("#f6f2ea"))
        p.drawText(QRect(x, y, tw, bound.height()), flags, info.title)
        y += bound.height() + h // 60
        p.setPen(QColor("#c9c4d6"))
        p.setFont(theme.display_font(max(15, h // 44), bold=False))
        p.drawText(QRect(x, y, tw, h // 22), Qt.AlignmentFlag.AlignLeft, info.meta)
        y += h // 18
        if info.overview:
            body = QFont("Segoe UI")
            body.setPixelSize(max(15, h // 50))
            p.setFont(body)
            p.setPen(QColor("#e8e4ee"))
            lines = 5
            rect = QRect(x, y, tw, p.fontMetrics().lineSpacing() * lines + 4)
            text = info.overview
            while text and p.boundingRect(QRect(x, y, tw, 10_000), Qt.TextFlag.TextWordWrap, text).height() > rect.height():
                text = text.rsplit(" ", 1)[0].rstrip(",.;:") + "…" if " " in text else ""
            p.drawText(rect, Qt.TextFlag.TextWordWrap, text)
            y += rect.height() + h // 30
        # dove sei arrivato
        bar = QRectF(x, y, tw * 0.55, 5)
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QColor(255, 255, 255, 55))
        p.drawRoundedRect(bar, 2.5, 2.5)
        p.setBrush(QColor(theme.RED))
        p.drawRoundedRect(QRectF(bar.left(), bar.top(), bar.width() * max(0.0, min(1.0, info.position)), bar.height()),
                          2.5, 2.5)
        p.setPen(QColor("#c9c4d6"))
        font = QFont("Segoe UI")
        font.setPixelSize(max(13, h // 62))
        p.setFont(font)
        p.drawText(QRect(x, int(y + 14), tw, h // 24), Qt.AlignmentFlag.AlignLeft, info.where)
        p.setPen(QColor(255, 255, 255, 120))
        p.drawText(QRect(x, h - h // 9, tw, h // 24), Qt.AlignmentFlag.AlignLeft, "Spazio  riprendi")
