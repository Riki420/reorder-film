"""La miniatura sopra la barra del tempo del lettore: passando il mouse si vede il
fotogramma di quel punto, come su YouTube.

Un secondo lettore, nascosto e senza audio, salta al punto chiesto (in pausa basta un
attimo) e consegna il fotogramma; si chiede solo l'ultimo punto, non tutti quelli
attraversati dal mouse."""

from __future__ import annotations

from pathlib import Path

from PySide6.QtCore import QObject, QPoint, QRect, QRectF, Qt, QTimer, QUrl, Signal
from PySide6.QtGui import QColor, QFont, QImage, QPainter, QPainterPath
from PySide6.QtMultimedia import QMediaPlayer, QVideoSink
from PySide6.QtWidgets import QWidget

THUMB_W = 240
DEBOUNCE_MS = 90


class FrameGrabber(QObject):
    frame_ready = Signal(int, QImage)   # posizione (ms), fotogramma già rimpicciolito

    def __init__(self, parent: QObject | None = None):
        super().__init__(parent)
        self.player: QMediaPlayer | None = None
        self.sink: QVideoSink | None = None
        self._path: Path | None = None
        self._wanted: int | None = None
        self._timer = QTimer(self, singleShot=True, interval=DEBOUNCE_MS, timeout=self._seek)

    def set_source(self, path: Path) -> None:
        """Il file si apre solo al primo passaggio del mouse (non serve finché non lo si usa)."""
        if self._path == path:
            return
        self._path = path
        if self.player is not None:
            self.player.stop()
            self.player.setSource(QUrl())

    def _ensure(self) -> bool:
        if self._path is None:
            return False
        if self.player is None:
            self.player = QMediaPlayer(self)
            self.sink = QVideoSink(self)
            self.player.setVideoSink(self.sink)
            self.sink.videoFrameChanged.connect(self._on_frame)
        if self.player.source().isEmpty():
            self.player.setSource(QUrl.fromLocalFile(str(self._path)))
            self.player.pause()
        return True

    def request(self, ms: int) -> None:
        self._wanted = ms
        self._timer.start()

    def _seek(self) -> None:
        if self._wanted is not None and self._ensure():
            self.player.setPosition(self._wanted)

    def _on_frame(self, frame) -> None:
        if not frame.isValid() or self._wanted is None:
            return
        image = frame.toImage()
        if image.isNull():
            return
        self.frame_ready.emit(self._wanted, image.scaledToWidth(THUMB_W, Qt.TransformationMode.SmoothTransformation))

    def close(self) -> None:
        self._timer.stop()
        if self.player is not None:
            self.player.stop()
            self.player.setSource(QUrl())


class PreviewPopup(QWidget):
    """La finestrella sopra la barra: il fotogramma (quando arriva) e il minuto."""

    def __init__(self, owner: QWidget):
        flags = (Qt.WindowType.ToolTip | Qt.WindowType.FramelessWindowHint | Qt.WindowType.WindowTransparentForInput
                 | Qt.WindowType.WindowDoesNotAcceptFocus | Qt.WindowType.NoDropShadowWindowHint)
        super().__init__(owner, flags)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating)
        self.image: QImage | None = None
        self.text = ""
        self.resize(THUMB_W + 12, int(THUMB_W * 9 / 16) + 40)
        self.hide()

    def show_at(self, anchor: QPoint, text: str) -> None:
        """`anchor`: il punto della barra (coordinate dello schermo) sopra cui stare."""
        self.text = text
        x = anchor.x() - self.width() // 2
        y = anchor.y() - self.height() - 14
        self.move(x, y)
        if not self.isVisible():
            self.show()
        self.update()

    def set_image(self, image: QImage) -> None:
        self.image = image
        h = image.height() + 40
        if h != self.height():
            self.resize(self.width(), h)
        self.update()

    def paintEvent(self, _event) -> None:  # noqa: N802
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
        r = QRectF(self.rect()).adjusted(1, 1, -1, -1)
        path = QPainterPath()
        path.addRoundedRect(r, 10, 10)
        p.fillPath(path, QColor(10, 10, 16, 235))
        p.setPen(QColor(255, 255, 255, 40))
        p.drawPath(path)
        img_rect = QRect(6, 6, self.width() - 12, self.height() - 40)
        if self.image is not None and not self.image.isNull():
            clip = QPainterPath()
            clip.addRoundedRect(QRectF(img_rect), 6, 6)
            p.save()
            p.setClipPath(clip)
            p.drawImage(img_rect, self.image)
            p.restore()
        else:
            p.fillRect(img_rect, QColor(30, 30, 40))
        font = QFont("Segoe UI")
        font.setPixelSize(15)
        font.setBold(True)
        p.setFont(font)
        p.setPen(QColor("#f3efe6"))
        p.drawText(QRect(0, self.height() - 32, self.width(), 26), Qt.AlignmentFlag.AlignCenter, self.text)
        p.end()
