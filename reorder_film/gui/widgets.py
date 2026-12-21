"""Widget grafici a tema cinema: logo ciak, intestazione a pellicola, card e locandine."""

from __future__ import annotations

from PySide6.QtCore import QPointF, QRect, QRectF, QSize, Qt, Signal
from PySide6.QtGui import (
    QColor, QFont, QIcon, QLinearGradient, QPainter, QPainterPath, QPen,
    QPixmap, QPolygonF, QRadialGradient, QTransform,
)
from PySide6.QtWidgets import (
    QFrame, QHBoxLayout, QLabel, QStyle, QStyledItemDelegate, QStyleOptionViewItem, QVBoxLayout, QWidget,
)

from ..organizer import split_part
from . import theme
from .ambient import paint_header_glow
from .icons import pixmap as icon_pixmap
from .theme import c

MOVIE_ROLE = Qt.ItemDataRole.UserRole + 1
POSTER_ROLE = Qt.ItemDataRole.UserRole + 2


# ------------------------------------------------------------------ Logo ciak
def paint_clapper(p: QPainter, rect: QRectF) -> None:
    """Disegna un ciak stilizzato dentro rect."""
    p.save()
    p.setRenderHint(QPainter.RenderHint.Antialiasing)
    w, h = rect.width(), rect.height()
    x, y = rect.x(), rect.y()
    radius = w * 0.08

    # corpo
    body = QRectF(x + w * 0.06, y + h * 0.40, w * 0.88, h * 0.52)
    grad = QLinearGradient(body.topLeft(), body.bottomLeft())
    grad.setColorAt(0, c("#2a2a35"))
    grad.setColorAt(1, c("#15151b"))
    p.setPen(Qt.PenStyle.NoPen)
    p.setBrush(grad)
    p.drawRoundedRect(body, radius, radius)

    # linee del corpo
    p.setPen(QPen(c(theme.GOLD, 160), max(1.0, w * 0.025)))
    for i in range(1, 3):
        yy = body.y() + body.height() * i / 3
        p.drawLine(QPointF(body.x() + w * 0.08, yy), QPointF(body.right() - w * 0.08, yy))

    # asta superiore inclinata (bianco/rosso a strisce)
    p.translate(x + w * 0.06, y + h * 0.36)
    p.rotate(-16)
    bar = QRectF(0, -h * 0.17, w * 0.88, h * 0.17)
    path = QPainterPath()
    path.addRoundedRect(bar, radius * 0.7, radius * 0.7)
    p.setClipPath(path)
    p.fillRect(bar, c(theme.NIGHT.TEXT))
    p.setPen(Qt.PenStyle.NoPen)
    p.setBrush(c(theme.RED))
    stripe = bar.width() / 5
    for i in range(6):
        sx = bar.x() + i * stripe * 1.0 - stripe * 0.3
        poly = QPolygonF([
            QPointF(sx, bar.bottom()), QPointF(sx + stripe * 0.5, bar.top()),
            QPointF(sx + stripe * 1.0, bar.top()), QPointF(sx + stripe * 0.5, bar.bottom()),
        ])
        if i % 2 == 0:
            p.drawPolygon(poly)
    p.restore()

    # cerniera
    p.save()
    p.setRenderHint(QPainter.RenderHint.Antialiasing)
    p.setPen(Qt.PenStyle.NoPen)
    p.setBrush(c(theme.GOLD))
    p.drawEllipse(QPointF(x + w * 0.12, y + h * 0.385), w * 0.045, w * 0.045)
    p.restore()


def logo_pixmap(size: int = 256) -> QPixmap:
    pm = QPixmap(size, size)
    pm.fill(Qt.GlobalColor.transparent)
    p = QPainter(pm)
    p.setRenderHint(QPainter.RenderHint.Antialiasing)
    # fondo arrotondato
    bg = QRadialGradient(QPointF(size * 0.5, size * 0.3), size * 0.8)
    bg.setColorAt(0, c("#3a1018"))
    bg.setColorAt(1, c("#0d0d12"))
    p.setBrush(bg)
    p.setPen(QPen(c(theme.GOLD, 200), size * 0.02))
    p.drawRoundedRect(QRectF(size * 0.03, size * 0.03, size * 0.94, size * 0.94), size * 0.2, size * 0.2)
    paint_clapper(p, QRectF(size * 0.17, size * 0.16, size * 0.66, size * 0.66))
    p.end()
    return pm


def app_icon() -> QIcon:
    icon = QIcon()
    for s in (16, 24, 32, 48, 64, 128, 256):
        icon.addPixmap(logo_pixmap(s))
    return icon


# -------------------------------------------------------- Intestazione pellicola
class FilmStripHeader(QWidget):
    """Barra superiore piatta: logo e titolo a sinistra, una luce calda appena accennata
    e una linea sottile in basso."""

    HEIGHT = 64

    def __init__(self, parent: QWidget | None = None):
        super().__init__(parent)
        self.setFixedHeight(self.HEIGHT)
        self._logo = logo_pixmap(128)
        self.ambient = None  # i colori dal film (ambient.Ambient), se la finestra li usa

    def set_ambient(self, ambient) -> None:
        self.ambient = ambient
        ambient.changed.connect(self.update)

    def paintEvent(self, _event) -> None:  # noqa: N802
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        r = self.rect()
        p.fillRect(r, c("#0c0c11") if theme.MODE != "chiaro" else c(theme.SURFACE))
        # la luce calda di sempre lascia il posto, piano, a quella del film in vetrina
        strength = self.ambient.strength if self.ambient is not None else 0.0
        glow = QRadialGradient(QPointF(r.width() * 0.08, r.height() * 0.5), r.width() * 0.32)
        glow.setColorAt(0, c(theme.RED, int(34 * (1.0 - strength))))
        glow.setColorAt(1, c(theme.RED, 0))
        p.fillRect(r, glow)
        paint_header_glow(p, self.ambient, r.width(), r.height())
        p.setPen(QPen(c(theme.BORDER), 1))
        p.drawLine(0, r.height() - 1, r.width(), r.height() - 1)

        # logo e titolo
        p.drawPixmap(QRect(24, 15, 34, 34), self._logo)
        p.setPen(c(theme.TEXT))
        p.setFont(theme.display_font(22))
        p.drawText(QRect(70, 11, 600, 26), Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter, "REORDER")
        fm = p.fontMetrics()
        x2 = 70 + fm.horizontalAdvance("REORDER ")
        p.setPen(c(theme.GOLD))
        p.drawText(QRect(x2, 11, 400, 26), Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter, "FILM")
        p.setPen(c(theme.MUTED))
        sub = QFont("Segoe UI")
        sub.setPixelSize(10)
        sub.setLetterSpacing(QFont.SpacingType.AbsoluteSpacing, 2.0)
        p.setFont(sub)
        p.drawText(QRect(71, 36, 600, 16), Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter,
                   "IL TUO ARCHIVIO, DA OSCAR")
        p.end()


# ------------------------------------------------------------------ Stat card
class StatCard(QFrame):
    def __init__(self, caption: str, accent: str = theme.GOLD, parent: QWidget | None = None):
        super().__init__(parent)
        self.setObjectName("card")
        self.setMinimumHeight(78)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(18, 12, 18, 12)
        lay.setSpacing(0)
        self.value = QLabel("—")
        self.value.setFont(theme.display_font(28))
        self.value.setStyleSheet(f"color: {accent};")
        self.caption = QLabel(caption.upper())
        self.caption.setObjectName("sectionTitle")
        lay.addWidget(self.value)
        lay.addWidget(self.caption)

    def set_value(self, value: int | str) -> None:
        self.value.setText(f"{value:,}".replace(",", ".") if isinstance(value, int) else str(value))


# -------------------------------------------------------------- Stato vuoto
class EmptyState(QWidget):
    def __init__(self, parent: QWidget | None = None):
        super().__init__(parent)
        self.title = "Si spengono le luci…"
        self.subtitle = "Scegli la cartella dei tuoi film e premi «Analizza»"

    def set_text(self, title: str, subtitle: str) -> None:
        self.title, self.subtitle = title, subtitle
        self.update()

    def paintEvent(self, _event) -> None:  # noqa: N802
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        r = self.rect()
        # cono di luce del proiettore
        beam = QLinearGradient(QPointF(r.center().x(), 0), QPointF(r.center().x(), r.height()))
        beam.setColorAt(0, c(theme.GOLD, 28))
        beam.setColorAt(1, c(theme.GOLD, 0))
        poly = QPolygonF([
            QPointF(r.center().x() - 30, 0), QPointF(r.center().x() + 30, 0),
            QPointF(r.center().x() + r.width() * 0.32, r.height()),
            QPointF(r.center().x() - r.width() * 0.32, r.height()),
        ])
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(beam)
        p.drawPolygon(poly)

        size = 120
        paint_clapper(p, QRectF(r.center().x() - size / 2, r.center().y() - size - 10, size, size))
        p.setPen(c(theme.TEXT))
        p.setFont(theme.display_font(26))
        p.drawText(QRect(0, r.center().y() + 14, r.width(), 36), Qt.AlignmentFlag.AlignCenter, self.title)
        p.setPen(c(theme.MUTED))
        f = QFont("Segoe UI")
        f.setPixelSize(14)
        p.setFont(f)
        p.drawText(QRect(0, r.center().y() + 54, r.width(), 24), Qt.AlignmentFlag.AlignCenter, self.subtitle)
        p.end()


# ----------------------------------------------------------- Delegate locandine
class PosterDelegate(QStyledItemDelegate):
    """Card con locandina per la vista a griglia."""

    CARD_W = 168
    POSTER_H = 240
    CARD_H = POSTER_H + 62

    open_requested = Signal(object)  # MovieFile: clic sulla locandina, apre la scheda
    favorite_requested = Signal(object)  # MovieFile: clic sul cuore (Cineportale, al passaggio del mouse)
    # Cineportale (False): locandine pulite, i dettagli compaiono al passaggio del mouse.
    # Riorganizza (True): spunta, qualità, generi e stato sempre visibili.
    organize = False
    # locandine in arrivo: le chiavi che il caricatore sta scaricando, e la fase del luccichio
    pending: set = set()
    poster_size = "w342"
    shimmer_phase = 0.0
    progress_of = None  # film -> quanto è stato visto (0-1), dal lettore integrato
    favorite_of = None  # film -> è nei Preferiti? (il cuore pieno resta sempre visibile)

    def sizeHint(self, _option, _index) -> QSize:  # noqa: N802
        return QSize(self.CARD_W + 16, self.CARD_H + 16)

    @staticmethod
    def heart_rect(item_rect: QRect) -> QRectF:
        """Il cuore dei Preferiti, in alto a destra (nel Cineportale)."""
        rect = QRectF(item_rect).adjusted(8, 8, -8, -8)
        return QRectF(rect.right() - 36, rect.y() + 2, 32, 32)

    @staticmethod
    def check_rect(item_rect: QRect) -> QRectF:
        rect = QRectF(item_rect).adjusted(8, 8, -8, -8)
        return QRectF(rect.right() - 34, rect.y() + 4, 30, 30)

    def editorEvent(self, event, model, option, index) -> bool:  # noqa: N802
        from PySide6.QtCore import QEvent

        if event.type() == QEvent.Type.MouseButtonRelease and event.button() == Qt.MouseButton.LeftButton:
            if PosterDelegate.organize and self.check_rect(option.rect).contains(event.position()):
                state = index.data(Qt.ItemDataRole.CheckStateRole)
                new = Qt.CheckState.Unchecked if state == Qt.CheckState.Checked else Qt.CheckState.Checked
                movie = index.data(MOVIE_ROLE)
                source = model
                while hasattr(source, "sourceModel"):
                    source = source.sourceModel()
                if movie is not None and movie.series_rep and hasattr(source, "set_selected"):
                    # la scheda di una serie vale per tutti i suoi episodi
                    source.set_selected(movie.series_group, new == Qt.CheckState.Checked)
                else:
                    model.setData(index, new, Qt.ItemDataRole.CheckStateRole)
                return True
            if not PosterDelegate.organize and self.heart_rect(option.rect).contains(event.position()):
                movie = index.data(MOVIE_ROLE)
                if movie is not None:
                    self.favorite_requested.emit(movie)  # ♥ senza aprire la scheda
                return True
            # clic semplice sulla locandina: la scheda (Ctrl/Maiusc servono a selezionarne più d'una)
            mods = event.modifiers() & (Qt.KeyboardModifier.ControlModifier | Qt.KeyboardModifier.ShiftModifier)
            movie = index.data(MOVIE_ROLE)
            if not mods and movie is not None and option.rect.contains(event.position().toPoint()):
                self.open_requested.emit(movie)
        # Niente gestione predefinita: la spunta la disegniamo (e gestiamo) noi
        return False

    def paint(self, p: QPainter, option: QStyleOptionViewItem, index) -> None:
        movie = index.data(MOVIE_ROLE)
        if movie is None:
            return
        pixmap: QPixmap | None = index.data(POSTER_ROLE)
        p.save()
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)

        rect = QRectF(option.rect).adjusted(8, 8, -8, -8)
        selected = bool(option.state & QStyle.StateFlag.State_Selected)
        hover = bool(option.state & QStyle.StateFlag.State_MouseOver)
        organize = PosterDelegate.organize
        details = organize or hover  # nel Cineportale i dettagli solo al passaggio del mouse
        poster_rect = QRectF(rect.x(), rect.y(), rect.width(), self.POSTER_H)
        if hover:
            poster_rect.translate(0, -4)  # la locandina si solleva un poco

        # ombra/alone
        if hover:
            for i, alpha in enumerate((60, 40, 22)):
                grow = 2 + i * 3
                p.setPen(Qt.PenStyle.NoPen)
                p.setBrush(c("#000000", alpha))
                p.drawRoundedRect(poster_rect.adjusted(-grow, -grow + 6, grow, grow + 6), 12 + grow, 12 + grow)
        if selected or hover:
            # come la locandina scelta in modalità TV: cornice oro (piena al passaggio del mouse)
            glow = c(theme.GOLD, 230) if hover and not organize else (c(theme.GOLD, 110) if selected
                                                                         else c("#ffffff", 55))
            p.setPen(QPen(glow, 3 if (selected or not organize) else 1.5))
            p.setBrush(Qt.BrushStyle.NoBrush)
            p.drawRoundedRect(poster_rect.adjusted(-2, -2, 2, 2), 12, 12)

        clip = QPainterPath()
        clip.addRoundedRect(poster_rect, 10, 10)
        p.setClipPath(clip)
        if pixmap and not pixmap.isNull():
            scaled = pixmap.scaled(poster_rect.size().toSize(), Qt.AspectRatioMode.KeepAspectRatioByExpanding,
                                   Qt.TransformationMode.SmoothTransformation)
            p.drawPixmap(poster_rect.topLeft(), scaled)
        elif self.is_loading(movie):
            self._shimmer(p, poster_rect)
        else:
            self._placeholder(p, poster_rect, movie)

        if organize and not movie.selected:
            p.fillRect(poster_rect, c("#000000", 170))
        # quanto è stato visto: barretta rossa in fondo (verde se finito)
        seen = PosterDelegate.progress_of(movie) if PosterDelegate.progress_of else None
        if seen:
            track = QRectF(poster_rect.x(), poster_rect.bottom() - 5, poster_rect.width(), 5)
            p.fillRect(track, c("#000000", 160))
            p.fillRect(QRectF(track.x(), track.y(), track.width() * seen, track.height()),
                       c(theme.GREEN if seen >= 1.0 else theme.RED))

        # sfumatura inferiore + badge genere
        if not details:
            p.setClipping(False)
        if details:
            fade = QLinearGradient(poster_rect.bottomLeft() - QPointF(0, 90), poster_rect.bottomLeft())
            fade.setColorAt(0, c("#000000", 0))
            fade.setColorAt(1, c("#000000", 200))
            p.fillRect(QRectF(poster_rect.x(), poster_rect.bottom() - 90, poster_rect.width(), 90), fade)
        p.setClipping(False)

        genre = movie.genre() if details else ""
        badge_font = QFont("Segoe UI")
        badge_font.setPixelSize(11)
        badge_font.setBold(True)
        p.setFont(badge_font)
        if genre:
            # Due etichette: prima il genere principale (oro, decide la cartella), poi il
            # secondario. Affiancate se c'è spazio, altrimenti una sopra l'altra.
            fm = p.fontMetrics()
            max_w = poster_rect.width() - 16
            texts = [("✎ " if movie.manual_genre else "") + genre.upper()]
            texts += [g.upper() for g in movie.genres()[1:2]]
            widths = [min(fm.horizontalAdvance(t) + 16, max_w) for t in texts]
            side_by_side = len(texts) == 1 or widths[0] + 6 + widths[1] <= max_w
            x, y = poster_rect.x() + 8, poster_rect.bottom() - 30
            if not side_by_side:
                y -= 26  # il principale sopra, il secondario sotto
            for i, (text, tw) in enumerate(zip(texts, widths)):
                badge = QRectF(x, y, tw, 22)
                if i == 0:
                    p.setPen(Qt.PenStyle.NoPen)
                    p.setBrush(c(theme.GOLD, 235))
                else:
                    p.setPen(QPen(c(theme.GOLD, 230), 1.2))
                    p.setBrush(c("#0d0d12", 215))
                p.drawRoundedRect(badge, 11, 11)
                p.setPen(c("#1a1204") if i == 0 else c(theme.GOLD))
                p.drawText(badge, Qt.AlignmentFlag.AlignCenter,
                           fm.elidedText(text, Qt.TextElideMode.ElideRight, int(badge.width()) - 10))
                if side_by_side:
                    x += tw + 6
                else:
                    y += 26
        elif movie.needs_review and organize:
            text = "DA VERIFICARE"
            tw = p.fontMetrics().horizontalAdvance(text) + 16
            badge = QRectF(poster_rect.x() + 8, poster_rect.bottom() - 30, tw, 22)
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(c(theme.RED, 235))
            p.drawRoundedRect(badge, 11, 11)
            p.setPen(c("#ffffff"))
            p.drawText(badge, Qt.AlignmentFlag.AlignCenter, text)

        # spunta selezione (in alto a destra): solo in Riorganizza
        cb = QRectF(poster_rect.right() - 30, poster_rect.y() + 8, 22, 22)
        if not organize:
            # nel Cineportale al posto della spunta c'è il cuore dei Preferiti (al passaggio
            # del mouse; pieno e sempre visibile se il titolo è già nei Preferiti)
            fav = bool(PosterDelegate.favorite_of and PosterDelegate.favorite_of(movie))
            cb = QRectF(poster_rect.right() - 34, poster_rect.y() + 6, 28, 28)
            if hover or fav:
                p.setPen(QPen(c("#ffffff", 50), 1))
                p.setBrush(c("#0b0b10", 190))
                p.drawEllipse(cb)
                p.drawPixmap(cb.adjusted(6, 7, -6, -5).toRect(),
                             icon_pixmap("heart-fill" if fav else "heart", "#ff4d63" if fav else "#ffffff", 16))
        else:
            p.setPen(QPen(c("#ffffff", 200), 1.5))
            p.setBrush(c(theme.GOLD) if movie.selected else c("#000000", 120))
            if movie.selected:
                p.setPen(Qt.PenStyle.NoPen)
            p.drawEllipse(cb)
        if organize and movie.selected:
            p.setPen(QPen(c("#1a1204"), 2.2, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin))
            p.drawPolyline(QPolygonF([
                QPointF(cb.x() + 6, cb.y() + 11.5), QPointF(cb.x() + 9.5, cb.y() + 15), QPointF(cb.x() + 16, cb.y() + 7.5),
            ]))

        # qualità del file (in alto a destra, accanto alla spunta) e avviso audio
        v = movie.video
        if v is not None and v.quality and details:
            q_font = QFont("Segoe UI")
            q_font.setPixelSize(11)
            q_font.setBold(True)
            p.setFont(q_font)
            text = v.quality + (" HDR" if v.hdr else "")
            tw = p.fontMetrics().horizontalAdvance(text) + 14
            tag = QRectF(cb.x() - 6 - tw, cb.y(), tw, 22)
            top = v.quality == "4K"
            p.setPen(QPen(c(theme.GOLD if top else "#ffffff", 200), 1.2))
            p.setBrush(c(theme.GOLD, 235) if top else c("#0d0d12", 205))
            p.drawRoundedRect(tag, 6, 6)
            p.setPen(c("#1a1204") if top else c("#ffffff"))
            p.drawText(tag, Qt.AlignmentFlag.AlignCenter, text)
            if v.italian_audio is False:
                text = "NO ITA"
                tw = p.fontMetrics().horizontalAdvance(text) + 14
                warn = QRectF(cb.right() - tw, cb.y() + 28, tw, 22)
                p.setPen(Qt.PenStyle.NoPen)
                p.setBrush(c(theme.ORANGE, 240))
                p.drawRoundedRect(warn, 6, 6)
                p.setPen(c("#1a1204"))
                p.drawText(warn, Qt.AlignmentFlag.AlignCenter, text)

        # stato: completato / in ricerca
        if movie.status == "Fatto" and organize:
            dot = QRectF(poster_rect.x() + 8, poster_rect.y() + 8, 22, 22)
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(c(theme.GREEN))
            p.drawEllipse(dot)
            p.setPen(QPen(c("#05261a"), 2.2, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
            p.drawPolyline(QPolygonF([
                QPointF(dot.x() + 6, dot.y() + 11.5), QPointF(dot.x() + 9.5, dot.y() + 15), QPointF(dot.x() + 16, dot.y() + 7.5),
            ]))

        # su un altro disco (dal catalogo): un velo e il nome del disco in basso
        if getattr(movie, "elsewhere", None):
            if not movie.disk_online:
                p.fillRect(poster_rect, c("#0b0b10", 95))  # disco scollegato: un velo
            disk_font = QFont("Segoe UI")
            disk_font.setPixelSize(11)
            disk_font.setBold(True)
            p.setFont(disk_font)
            text = movie.elsewhere.upper()
            tw = min(p.fontMetrics().horizontalAdvance(text) + 30, poster_rect.width() - 16)
            tag = QRectF(poster_rect.x() + 8, poster_rect.bottom() - 30, tw, 22)
            p.setPen(QPen(c("#ffffff", 50), 1))
            p.setBrush(c("#0b0b10", 215))
            p.drawRoundedRect(tag, 11, 11)
            p.drawPixmap(QRectF(tag.x() + 7, tag.y() + 4, 14, 14).toRect(), icon_pixmap("folder", theme.NIGHT.MUTED, 14))
            p.setPen(c(theme.NIGHT.MUTED))
            p.drawText(tag.adjusted(24, 0, -6, 0), Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignLeft,
                       p.fontMetrics().elidedText(text, Qt.TextElideMode.ElideRight, int(tag.width() - 30)))

        # film diviso in più file: etichetta CD1 / CD2 (in alto a sinistra)
        part = split_part(movie)
        if part:
            cd_font = QFont("Segoe UI")
            cd_font.setPixelSize(12)
            cd_font.setBold(True)
            p.setFont(cd_font)
            text = f"CD {part}"
            x = poster_rect.x() + (38 if movie.status == "Fatto" and organize else 8)
            tag = QRectF(x, poster_rect.y() + 8, p.fontMetrics().horizontalAdvance(text) + 18, 24)
            p.setPen(QPen(c(theme.GOLD), 1.5))
            p.setBrush(c("#0d0d12", 225))
            p.drawRoundedRect(tag, 6, 6)
            p.setPen(c(theme.GOLD))
            p.drawText(tag, Qt.AlignmentFlag.AlignCenter, text)

        # serie TV: etichetta con il numero di episodi (in alto a sinistra)
        if movie.series_rep:
            tv_font = QFont("Segoe UI")
            tv_font.setPixelSize(11)
            tv_font.setBold(True)
            p.setFont(tv_font)
            seasons = len({m.episode.season for m in movie.series_group if m.episode and m.episode.season is not None})
            n = len(movie.series_group)
            # etichetta scura con il televisore: elegante, nei colori dell'app
            text = f"{n} EP" + (f" · {seasons} ST" if seasons > 1 else "")
            x = poster_rect.x() + (38 if movie.status == "Fatto" and organize else 8)
            tw = p.fontMetrics().horizontalAdvance(text)
            tag = QRectF(x, poster_rect.y() + 8, tw + 36, 22)
            p.setPen(QPen(c("#ffffff", 45), 1))
            p.setBrush(c("#0b0b10", 205))
            p.drawRoundedRect(tag, 11, 11)
            p.drawPixmap(QRectF(tag.x() + 8, tag.y() + 4, 14, 14).toRect(), icon_pixmap("tv", theme.GOLD, 14))
            p.setPen(c(theme.NIGHT.TEXT))
            p.drawText(QRectF(tag.x() + 26, tag.y(), tw + 4, tag.height()),
                       Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter, text)

        # doppione: etichetta rossa sotto l'eventuale CD
        if movie.copies > 1 and details:
            dup_font = QFont("Segoe UI")
            dup_font.setPixelSize(11)
            dup_font.setBold(True)
            p.setFont(dup_font)
            text = f"DOPPIONE ×{movie.copies}"
            if part or movie.series_rep:  # sotto l'etichetta CD o SERIE
                dx, dy = 8, 38
            elif movie.status == "Fatto" and organize:  # accanto alla spunta verde
                dx, dy = 38, 8
            else:
                dx, dy = 8, 8
            x, y = poster_rect.x() + dx, poster_rect.y() + dy
            tag = QRectF(x, y, p.fontMetrics().horizontalAdvance(text) + 16, 22)
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(c(theme.RED, 235))
            p.drawRoundedRect(tag, 6, 6)
            p.setPen(c("#ffffff"))
            p.drawText(tag, Qt.AlignmentFlag.AlignCenter, text)

        # titolo e anno
        title_font = QFont("Segoe UI")
        title_font.setPixelSize(13)
        title_font.setWeight(QFont.Weight.DemiBold)
        p.setFont(title_font)
        p.setPen(c(theme.GOLD) if selected else c(theme.TEXT))
        title_rect = QRectF(rect.x() + 2, poster_rect.bottom() + 7, rect.width() - 4, 36)
        lines = _two_lines(p.fontMetrics(), movie.display_title(), int(title_rect.width()))
        line_h = p.fontMetrics().height()
        for i, line in enumerate(lines):
            p.drawText(QRectF(title_rect.x(), title_rect.y() + i * line_h, title_rect.width(), line_h),
                       Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter, line)
        meta_font = QFont("Segoe UI")
        meta_font.setPixelSize(11)
        p.setFont(meta_font)
        p.setPen(c(theme.MUTED))
        year = movie.display_year()
        meta = str(year) if year else "Anno sconosciuto"
        if movie.match and movie.match.vote:
            meta += f"   ★ {movie.match.vote:.1f}"
        # subito sotto il titolo (una o due righe), non in fondo alla cella: anno e voto restano attaccati al film
        meta_y = min(title_rect.y() + len(lines) * line_h + 1, rect.bottom() - 16)
        p.drawText(QRectF(rect.x() + 2, meta_y, rect.width(), 16),
                   Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter, meta)
        p.restore()

    @classmethod
    def is_loading(cls, movie) -> bool:
        path = movie.match.poster_path if movie.match else None
        return bool(path) and f"{cls.poster_size}{path}" in cls.pending

    @classmethod
    def _shimmer(cls, p: QPainter, r: QRectF) -> None:
        """Locandina in arrivo: una sagoma grigia attraversata da un riflesso che scorre."""
        p.fillRect(r, c("#1a1a23"))
        span = r.width() * 2.2
        x = r.x() - r.width() + span * cls.shimmer_phase
        band = QLinearGradient(QPointF(x, r.y()), QPointF(x + r.width() * 0.9, r.y() + r.height() * 0.35))
        band.setColorAt(0.0, c("#ffffff", 0))
        band.setColorAt(0.5, c("#ffffff", 22))
        band.setColorAt(1.0, c("#ffffff", 0))
        p.fillRect(r, band)
        # due righe finte al posto del titolo
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(c("#ffffff", 14))
        p.drawRoundedRect(QRectF(r.x() + 14, r.bottom() - 46, r.width() * 0.62, 10), 5, 5)
        p.drawRoundedRect(QRectF(r.x() + 14, r.bottom() - 28, r.width() * 0.4, 10), 5, 5)

    def _placeholder(self, p: QPainter, r: QRectF, movie) -> None:
        grad = QLinearGradient(r.topLeft(), r.bottomRight())
        grad.setColorAt(0, c("#1f1f29"))
        grad.setColorAt(1, c("#121218"))
        p.fillRect(r, grad)
        # perforazioni laterali
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(c("#0a0a0e"))
        yy = r.y() + 8
        while yy < r.bottom() - 8:
            p.drawRoundedRect(QRectF(r.x() + 5, yy, 9, 6), 1.5, 1.5)
            p.drawRoundedRect(QRectF(r.right() - 14, yy, 9, 6), 1.5, 1.5)
            yy += 14
        searching = movie.status == "Ricerca…"
        paint_clapper(p, QRectF(r.center().x() - 28, r.y() + 60, 56, 56))
        f = QFont("Segoe UI")
        f.setPixelSize(12)
        f.setBold(True)
        p.setFont(f)
        p.setPen(c(theme.NIGHT.TEXT, 200))
        p.drawText(QRectF(r.x() + 22, r.y() + 128, r.width() - 44, 60),
                   Qt.AlignmentFlag.AlignHCenter | Qt.AlignmentFlag.AlignTop | Qt.TextFlag.TextWordWrap,
                   movie.display_title())
        if searching:
            p.setPen(c(theme.GOLD))
            f.setBold(False)
            f.setPixelSize(11)
            p.setFont(f)
            p.drawText(QRectF(r.x(), r.y() + 30, r.width(), 20), Qt.AlignmentFlag.AlignCenter, "Ricerca in corso…")


def rank_path(text: str, font: QFont, right: float, baseline: float, room: float) -> QPainterPath:
    """Il numero della classifica allineato a destra in `room` pixel: se non ci sta («10»),
    si stringe in larghezza (stessa altezza) invece di finire sopra la locandina accanto."""
    path = QPainterPath()
    path.addText(QPointF(0, 0), font, text)
    width = path.boundingRect().right()
    sx = min(1.0, room / width) if width > 0 else 1.0
    t = QTransform()
    t.translate(right - width * sx, baseline)
    t.scale(sx, 1.0)
    return t.map(path)


class RankDelegate(PosterDelegate):
    """Riga «I più votati»: accanto a ogni locandina un grande numero di classifica."""

    RANK_W = 70

    def sizeHint(self, option, index) -> QSize:  # noqa: N802
        size = super().sizeHint(option, index)
        return QSize(size.width() + self.RANK_W, size.height())

    def _shifted(self, option: QStyleOptionViewItem) -> QStyleOptionViewItem:
        opt = QStyleOptionViewItem(option)
        opt.rect = option.rect.adjusted(self.RANK_W, 0, 0, 0)
        return opt

    def editorEvent(self, event, model, option, index) -> bool:  # noqa: N802
        return super().editorEvent(event, model, self._shifted(option), index)

    def paint(self, p: QPainter, option: QStyleOptionViewItem, index) -> None:
        rank = index.row() + 1
        r = QRectF(option.rect)
        font = theme.display_font(150)
        text = str(rank)
        right = r.x() + self.RANK_W + 26                  # il numero finisce un po' sotto la locandina
        path = rank_path(text, font, right, r.y() + 8 + self.POSTER_H - 6, self.RANK_W + 22)
        p.save()
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.setPen(QPen(c(theme.GOLD, 210), 2.4))
        p.setBrush(c("#0a0a0e", 235))
        p.drawPath(path)
        p.restore()
        super().paint(p, self._shifted(option), index)


def _two_lines(fm, text: str, width: int) -> list[str]:
    """Spezza il testo su massimo due righe, con puntini sulla seconda."""
    words = text.split()
    first = ""
    while words:
        candidate = f"{first} {words[0]}".strip()
        if fm.horizontalAdvance(candidate) > width:
            break
        first = candidate
        words.pop(0)
    if not first:  # parola singola troppo lunga
        return [fm.elidedText(text, Qt.TextElideMode.ElideRight, width)]
    if not words:
        return [first]
    return [first, fm.elidedText(" ".join(words), Qt.TextElideMode.ElideRight, width)]


class ClickableLabel(QLabel):
    clicked = Signal()

    def mousePressEvent(self, event) -> None:  # noqa: N802
        self.clicked.emit()
        super().mousePressEvent(event)


# ------------------------------------------------------------ Sfondo di scena
def paint_cover(p: QPainter, rect: QRect, pixmap: QPixmap, anchor_y: float = 0.3) -> None:
    """Disegna l'immagine a riempire rect (ritagliata, senza deformarla)."""
    if pixmap.isNull() or rect.isEmpty():
        return
    scaled = pixmap.scaled(rect.size(), Qt.AspectRatioMode.KeepAspectRatioByExpanding,
                           Qt.TransformationMode.SmoothTransformation)
    sx = (scaled.width() - rect.width()) // 2
    sy = int((scaled.height() - rect.height()) * anchor_y)
    p.drawPixmap(rect, scaled, QRect(sx, sy, rect.width(), rect.height()))


class BackdropHeader(QWidget):
    """Testa della scheda: l'immagine di scena del film sfumata nello sfondo; in basso
    la locandina con accanto titolo e dati principali."""

    def __init__(self, poster_size: QSize, height: int, parent: QWidget | None = None):
        super().__init__(parent)
        self.setMinimumHeight(height)
        self._backdrop = QPixmap()
        self._scaled: QPixmap | None = None
        lay = QVBoxLayout(self)
        lay.setContentsMargins(32, 28, 32, 8)
        lay.addStretch(1)
        row = QHBoxLayout()
        row.setSpacing(26)
        self.poster = QLabel()
        self.poster.setFixedSize(poster_size)
        self.poster.setAlignment(Qt.AlignmentFlag.AlignCenter)
        row.addWidget(self.poster, 0, Qt.AlignmentFlag.AlignBottom)
        info = QVBoxLayout()
        info.setSpacing(6)
        info.addStretch(1)
        self.kicker = QLabel("", objectName="sectionTitle")  # FILM · SERIE TV · SAGA
        self.kicker.setStyleSheet(f"color: {theme.GOLD};")
        info.addWidget(self.kicker)
        self.title = QLabel("", objectName="detailTitle")
        self.title.setFont(theme.display_font(34))
        self.title.setWordWrap(True)
        info.addWidget(self.title)
        self.meta = QLabel("", objectName="muted")
        self.meta.setWordWrap(True)
        self.meta.setStyleSheet("font-size: 14px;")
        info.addWidget(self.meta)
        self.vote = QLabel("")
        self.vote.setTextFormat(Qt.TextFormat.RichText)
        info.addWidget(self.vote)
        info.addSpacing(8)
        self.actions = QHBoxLayout()  # i pulsanti principali, accanto alla locandina
        self.actions.setSpacing(8)
        info.addLayout(self.actions)
        row.addLayout(info, 1)
        lay.addLayout(row)

    def set_backdrop(self, pixmap: QPixmap | None) -> None:
        self._backdrop = pixmap if pixmap is not None else QPixmap()
        self._scaled = None
        self.update()

    def set_tint(self, color: QColor | None) -> None:
        """Senza immagine di scena lo sfondo prende il colore principale della locandina."""
        self._tint = color
        self.update()

    def has_backdrop(self) -> bool:
        return not self._backdrop.isNull()

    def resizeEvent(self, event) -> None:  # noqa: N802
        self._scaled = None
        super().resizeEvent(event)

    def paintEvent(self, _event) -> None:  # noqa: N802
        if self._backdrop.isNull():
            tint = getattr(self, "_tint", None)
            if tint is not None:
                p = QPainter(self)
                glow = QRadialGradient(QPointF(self.width() * 0.25, self.height() * 0.2), self.width() * 0.9)
                top = QColor(tint)
                top.setAlpha(150)
                glow.setColorAt(0.0, top)
                glow.setColorAt(1.0, c(theme.SURFACE, 0))
                p.fillRect(self.rect(), c(theme.SURFACE))
                p.fillRect(self.rect(), glow)
                fade = QLinearGradient(0, self.height() * 0.5, 0, self.height())
                fade.setColorAt(0.0, c(theme.SURFACE, 0))
                fade.setColorAt(1.0, c(theme.SURFACE, 255))
                p.fillRect(self.rect(), fade)
            return
        if self._scaled is None or self._scaled.size() != self.size():
            self._scaled = QPixmap(self.size())
            self._scaled.fill(Qt.GlobalColor.transparent)
            sp = QPainter(self._scaled)
            paint_cover(sp, self.rect(), self._backdrop)
            # sfumato: l'immagine si vede in alto e si scioglie nel colore del pannello
            grad = QLinearGradient(0, 0, 0, self.height())
            grad.setColorAt(0.0, c(theme.SURFACE, 40))
            grad.setColorAt(0.45, c(theme.SURFACE, 120))
            grad.setColorAt(0.8, c(theme.SURFACE, 235))
            grad.setColorAt(1.0, c(theme.SURFACE, 255))
            sp.fillRect(self.rect(), grad)
            sp.end()
        p = QPainter(self)
        p.drawPixmap(0, 0, self._scaled)
