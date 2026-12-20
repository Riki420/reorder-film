"""Crea «docs/Guida chiave TMDb.pdf»: come ottenere la chiave gratuita di TMDb, passo per
passo, con le immagini (preparate da tools/guide_images.py, con i dati personali coperti).

    python tools/make_guide.py

Usa Qt (QPdfWriter), già fra le dipendenze dell'app: niente da installare."""

from __future__ import annotations

import os
import sys
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
os.environ.setdefault("QT_QPA_FONTDIR", "C:/Windows/Fonts")

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from PySide6.QtCore import QMarginsF, QRectF, QSizeF, Qt  # noqa: E402
from PySide6.QtGui import (QColor, QFont, QFontDatabase, QImage, QPageLayout, QPageSize, QPainter,  # noqa: E402
                           QPainterPath, QPdfWriter, QTextDocument)
from PySide6.QtWidgets import QApplication  # noqa: E402

IMAGES = ROOT / "docs" / "guida_chiave"
OUT = ROOT / "docs" / "Guida chiave TMDb.pdf"
DPI = 300
GOLD = QColor("#e9b44c")
INK = QColor("#1d1b24")
MUTED = QColor("#6b6778")
PAPER = QColor("#ffffff")
NOTICE = ("Questo prodotto usa TMDB e le API di TMDB ma non è approvato, certificato o altrimenti "
          "autorizzato da TMDB.")
SUMMARY = ("Personal desktop app to organize my own movie collection: it shows titles, posters and plots "
           "from TMDB for the video files on my hard disk. Non-commercial, personal use only.")

# (titolo, testo HTML, immagine)
STEPS = [
    ("Crea l'account gratuito",
     "Apri <b>www.themoviedb.org/signup</b> (nell'app: pulsante <i>Apri TMDb</i>). Il modo più semplice: "
     "<b>(1) Continue with Google</b>, oppure <b>(2) Email me a sign-in link</b>: ti arriva un'email con un "
     "link e non serve inventare una password. In alternativa compila nome utente, password ed email e "
     "conferma l'email che ricevi.", "01_registrati.png"),
    ("Apri le Impostazioni",
     "Una volta dentro, clicca <b>(1)</b> il cerchio con la tua iniziale in alto a destra, poi "
     "<b>(2) Impostazioni</b>.", "02_menu.png"),
    ("Vai alla sezione API",
     "Nel menu a sinistra, in fondo, clicca <b>(1) API</b>.", "03_impostazioni.png"),
    ("Premi «+ Creare»",
     "In alto, accanto a <i>Panoramica</i>, clicca il pulsante verde <b>(1) + Creare</b>.", "04_api.png"),
    ("Uso personale",
     "Alla domanda <i>«Is the intended use of our API for personal use?»</i> clicca <b>(1) Yes – This is "
     "for my own personal use only</b>.", "05_uso_personale.png"),
    ("Conferma l'uso personale",
     "Spunta la casella <b>(1)</b> («I fully understand and certify…»), poi clicca <b>(2) Yes, this is "
     "for personal use</b>.", "06_conferma.png"),
    ("I dati dell'applicazione",
     "<b>(1) Nome Applicazione</b>: <tt>Reorder Film</tt> &nbsp; <b>(2) URL Applicazione</b>: "
     "<tt>http://localhost</tt> &nbsp; <b>Tipo di Utilizzo</b>: lascia <i>Desktop Application</i>.<br>"
     f"<b>(3) Sommario Applicazione</b>: <tt>{SUMMARY}</tt><br>"
     "<span style='color:#6b6778'>Nell'app ogni testo ha il suo pulsante <i>Copia</i>: basta incollare.</span>",
     "07_modulo_app.png"),
    ("I tuoi dati di contatto",
     "<b>(1)</b> Nome, cognome, telefono, indirizzo, città, provincia (<i>Stato</i>), CAP. Li chiede TMDb "
     "per registrare la chiave: restano a loro, Reorder Film non li vede.", "08_modulo_contatti.png"),
    ("Invia la richiesta",
     "Spunta <b>(1)</b> «I understand and agree to the Terms of Use…» e clicca <b>(2) Subscribe</b>. "
     "La chiave è pronta subito.", "09_modulo_invio.png"),
    ("Copia la chiave",
     "Nella pagina API ora ci sono <b>(1) API Read Access Token</b> (lungo) e <b>(2) Chiave API</b> (corta): "
     "ne basta <b>una</b>. Selezionala tutta e copiala (Ctrl+C): <b>Reorder Film se ne accorge da sola</b> "
     "e la inserisce e verifica. La trovi sempre qui, se un giorno ti serve di nuovo.", "10_chiave.png"),
]


def mm(v: float) -> float:
    return v / 25.4 * DPI


class Guide:
    def __init__(self, path: Path):
        self.writer = QPdfWriter(str(path))
        self.writer.setResolution(DPI)
        self.writer.setPageSize(QPageSize(QPageSize.PageSizeId.A4))
        self.writer.setPageMargins(QMarginsF(0, 0, 0, 0), QPageLayout.Unit.Millimeter)
        self.writer.setTitle("Come ottenere la chiave gratuita di TMDb – Reorder Film")
        self.writer.setCreator("Reorder Film")
        self.p = QPainter(self.writer)
        self.p.setRenderHint(QPainter.RenderHint.Antialiasing)
        self.p.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
        self.w, self.h = mm(210), mm(297)
        self.page = 1

    # ------------------------------------------------------------ strumenti
    def font(self, size: float, bold: bool = False, family: str = "Segoe UI") -> QFont:
        f = QFont(family)
        f.setPointSizeF(size)
        f.setBold(bold)
        return f

    def title_font(self, size: float) -> QFont:
        f = QFont("Bebas Neue")
        f.setPointSizeF(size)
        f.setLetterSpacing(QFont.SpacingType.PercentageSpacing, 104)
        return f

    def html(self, html: str, x: float, y: float, width: float, size: float = 10.5) -> float:
        """Disegna testo HTML a capo; ritorna l'altezza usata."""
        doc = QTextDocument()
        doc.documentLayout().setPaintDevice(self.writer)  # misure del foglio, non dello schermo
        doc.setDefaultFont(self.font(size))
        doc.setDocumentMargin(0)
        doc.setTextWidth(width)
        doc.setDefaultStyleSheet("tt { font-family: Consolas; color: #7a4f00; }")
        doc.setHtml(f"<div style='color:#1d1b24; line-height:135%'>{html}</div>")
        self.p.save()
        self.p.translate(x, y)
        doc.drawContents(self.p)
        self.p.restore()
        return doc.size().height()

    def image(self, name: str, x: float, y: float, width: float) -> float:
        img = QImage(str(IMAGES / name))
        height = width * img.height() / img.width()
        rect = QRectF(x, y, width, height)
        path = QPainterPath()
        path.addRoundedRect(rect, mm(2.5), mm(2.5))
        self.p.save()
        self.p.setClipPath(path)
        self.p.drawImage(rect, img)
        self.p.restore()
        self.p.setPen(QColor("#d9d6e0"))
        self.p.setBrush(Qt.BrushStyle.NoBrush)
        self.p.drawPath(path)
        return height

    def footer(self) -> None:
        self.p.setPen(MUTED)
        self.p.setFont(self.font(7.5))
        self.p.drawText(QRectF(mm(18), self.h - mm(14), self.w - mm(36), mm(6)),
                        Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter,
                        "Reorder Film  ·  La chiave gratuita di TMDb")
        self.p.drawText(QRectF(mm(18), self.h - mm(14), self.w - mm(36), mm(6)),
                        Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter, f"{self.page}")
        self.p.setFont(self.font(6.5))
        self.p.drawText(QRectF(mm(18), self.h - mm(9), self.w - mm(36), mm(5)),
                        Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter, NOTICE)

    def new_page(self) -> None:
        self.footer()
        self.writer.newPage()
        self.page += 1

    def badge(self, number: int, x: float, y: float) -> None:
        r = mm(5.2)
        self.p.setPen(Qt.PenStyle.NoPen)
        self.p.setBrush(GOLD)
        self.p.drawEllipse(QRectF(x, y, 2 * r, 2 * r))
        self.p.setPen(INK)
        self.p.setFont(self.title_font(15))
        self.p.drawText(QRectF(x, y + mm(0.4), 2 * r, 2 * r), Qt.AlignmentFlag.AlignCenter, str(number))

    # --------------------------------------------------------------- pagine
    def cover(self) -> None:
        p = self.p
        p.fillRect(QRectF(0, 0, self.w, mm(98)), QColor("#14121b"))
        p.fillRect(QRectF(0, mm(98), self.w, mm(1.6)), GOLD)
        logo = ROOT / "assets" / "icon.png"
        if logo.exists():
            p.drawImage(QRectF(mm(18), mm(18), mm(22), mm(22)), QImage(str(logo)))
        p.setPen(GOLD)
        p.setFont(self.title_font(15))
        p.drawText(QRectF(mm(44), mm(20), mm(140), mm(10)), Qt.AlignmentFlag.AlignLeft, "REORDER FILM")
        p.setPen(QColor("#f3efe6"))
        p.setFont(self.title_font(44))
        p.drawText(QRectF(mm(18), mm(46), mm(175), mm(22)), Qt.AlignmentFlag.AlignLeft, "LA CHIAVE GRATUITA DI TMDB")
        p.setFont(self.font(13))
        p.setPen(QColor("#cfcadb"))
        p.drawText(QRectF(mm(18), mm(70), mm(175), mm(10)), Qt.AlignmentFlag.AlignLeft,
                   "Guida passo passo, con le immagini  ·  circa 5 minuti, una volta sola")
        y = mm(112)
        y += self.html(
            "<p style='font-size:12pt'><b>A cosa serve.</b> Reorder Film riconosce i tuoi film grazie a "
            "<b>The Movie Database (TMDb)</b>, un archivio di film aperto e gratuito: titoli in italiano, "
            "locandine, trame. Per usarlo serve una <b>chiave</b> personale, gratuita, che si chiede una sola "
            "volta sul loro sito.</p>", mm(18), y, mm(174), 11) + mm(6)
        boxes = [("Serve", "un computer, un indirizzo email (o un account Google / Apple) e 5 minuti."),
                 ("Non serve", "pagare nulla né dare la carta di credito: la chiave per uso personale è gratis."),
                 ("Ricorda", "la chiave è <b>personale</b>: ognuno crea la propria, come spiegato qui.")]
        for head, text in boxes:
            rect = QRectF(mm(18), y, mm(174), mm(17))
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(QColor("#f6f2e8"))
            p.drawRoundedRect(rect, mm(3), mm(3))
            p.setBrush(GOLD)
            p.drawRoundedRect(QRectF(mm(18), y, mm(2.2), mm(17)), mm(1), mm(1))
            self.html(f"<b>{head}:</b> {text}", mm(25), y + mm(4.5), mm(162), 11)
            y += mm(21)
        y += mm(4)
        p.setPen(INK)
        p.setFont(self.title_font(20))
        p.drawText(QRectF(mm(18), y, mm(174), mm(10)), Qt.AlignmentFlag.AlignLeft, "IN BREVE")
        y += mm(11)
        self.html("<ol style='margin-left:12px'>"
                  "<li>crei l'account su TMDb (passo 1);</li>"
                  "<li>apri <i>Impostazioni → API → + Creare</i> e dichiari l'uso personale (passi 2–6);</li>"
                  "<li>compili il modulo con i testi pronti e i tuoi dati (passi 7–9);</li>"
                  "<li>copi la chiave: Reorder Film la trova da sola (passo 10).</li></ol>",
                  mm(18), y, mm(174), 11.5)
        self.new_page()

    def steps(self) -> None:
        y0, half = mm(16), mm(134)
        for i, (title, text, image) in enumerate(STEPS):
            slot = i % 2
            y = y0 + slot * half
            self.badge(i + 1, mm(18), y)
            self.p.setPen(INK)
            self.p.setFont(self.title_font(22))
            self.p.drawText(QRectF(mm(32), y + mm(0.5), mm(160), mm(11)),
                            Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter, title.upper())
            y += mm(14)
            y += self.html(text, mm(18), y, mm(174), 10.5) + mm(4)
            room = y0 + (slot + 1) * half - mm(6) - y
            width = min(mm(174), room * 686 / 469)
            self.image(image, mm(18) + (mm(174) - width) / 2, y, width)
            if slot == 1 or i == len(STEPS) - 1:
                self.new_page()

    def app_page(self) -> None:
        p = self.p
        y = mm(16)
        self.badge(11, mm(18), y)
        p.setPen(INK)
        p.setFont(self.title_font(22))
        p.drawText(QRectF(mm(32), y + mm(0.5), mm(160), mm(11)), Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter,
                   "E NELL'APP?")
        y += mm(14)
        y += self.html("Alla prima apertura Reorder Film mostra questa pagina: i pulsanti portano su TMDb, i testi "
                       "del modulo hanno il pulsante <b>Copia</b> e, appena copi la chiave, compare da sola nella "
                       "casella in fondo. Premi <b>Verifica e continua</b> ed è fatta. Puoi cambiarla quando vuoi "
                       "da <i>Impostazioni</i> (l'ingranaggio in alto).", mm(18), y, mm(174), 10.5) + mm(5)
        y += self.image("11_app.png", mm(40), y, mm(130)) + mm(8)
        p.setPen(INK)
        p.setFont(self.title_font(20))
        p.drawText(QRectF(mm(18), y, mm(174), mm(10)), Qt.AlignmentFlag.AlignLeft, "SE QUALCOSA NON VA")
        y += mm(11)
        self.html("<ul style='margin-left:12px'>"
                  "<li><b>L'email di TMDb non arriva:</b> guarda nella posta indesiderata (spam).</li>"
                  "<li><b>TMDb non accetta l'URL:</b> scrivi <tt>https://www.themoviedb.org</tt>.</li>"
                  "<li><b>«Chiave non valida»:</b> ricopiala intera, senza spazi; va bene sia la Chiave API sia "
                  "l'API Read Access Token.</li>"
                  "<li><b>Hai perso la chiave:</b> è sempre in <i>Impostazioni → API</i> sul sito di TMDb.</li>"
                  "</ul>", mm(18), y, mm(174), 10.5)
        self.footer()

    def finish(self) -> None:
        self.p.end()


def build(path: Path = OUT) -> Path:
    app = QApplication.instance() or QApplication([])
    QFontDatabase.addApplicationFont(str(ROOT / "assets" / "fonts" / "BebasNeue-Regular.ttf"))
    guide = Guide(path)
    guide.cover()
    guide.steps()
    guide.app_page()
    guide.finish()
    del app
    return path


if __name__ == "__main__":
    print(build())
