"""Palette e foglio di stile "sala cinematografica"."""

import json
import os
from types import SimpleNamespace

from PySide6.QtGui import QColor, QFont, QFontDatabase

# la sala buia (sempre usata dal lettore, dalla modalità TV e sopra le immagini)
_DARK = {
    "BG": "#0a0a0e", "SURFACE": "#131319", "SURFACE_2": "#1b1b24", "SURFACE_3": "#252531",
    "BORDER": "#2b2b38", "TEXT": "#f3efe6", "MUTED": "#8e8a9c",
    "GOLD": "#e9b44c", "GOLD_DARK": "#b9862a", "RED": "#d7263d", "RED_DARK": "#9e1a2c",
    "GREEN": "#3ecf8e", "ORANGE": "#f08a4b",
    "BTN": "#1c1c25", "BTN_HOVER": "#252530", "BTN_BORDER": "#2f2f3c", "BTN_BORDER_HOVER": "#454557",
}
# il foyer illuminato: carta calda, inchiostro scuro, lo stesso oro e rosso
_LIGHT = dict(_DARK, **{
    "BG": "#f3f0e9", "SURFACE": "#fbf9f5", "SURFACE_2": "#ece7dd", "SURFACE_3": "#e1dbcf",
    "BORDER": "#d9d2c4", "TEXT": "#1d1b22", "MUTED": "#6c6676",
    "GOLD_DARK": "#a8761c", "GREEN": "#1f9d68", "ORANGE": "#d8692a",
    "BTN": "#fbf9f5", "BTN_HOVER": "#f1ece3", "BTN_BORDER": "#d6cebf", "BTN_BORDER_HOVER": "#b9ae9b",
})


def _wanted_mode() -> str:
    """Il tema scelto nelle Impostazioni (vale dal prossimo avvio)."""
    env = os.environ.get("REORDERFILM_TEMA")
    if env:
        return env
    try:
        from ..config import app_data_dir
        data = json.loads((app_data_dir() / "config.json").read_text(encoding="utf-8"))
        return str((data.get("extra") or {}).get("tema", "scuro"))
    except Exception:  # noqa: BLE001 - nel dubbio, la sala buia
        return "scuro"


MODE = "chiaro" if _wanted_mode() == "chiaro" else "scuro"
_P = _LIGHT if MODE == "chiaro" else _DARK
NIGHT = SimpleNamespace(**_DARK)

BG = _P["BG"]
SURFACE = _P["SURFACE"]
SURFACE_2 = _P["SURFACE_2"]
SURFACE_3 = _P["SURFACE_3"]
BORDER = _P["BORDER"]
TEXT = _P["TEXT"]
MUTED = _P["MUTED"]
GOLD = _P["GOLD"]
GOLD_DARK = _P["GOLD_DARK"]
RED = _P["RED"]
RED_DARK = _P["RED_DARK"]
GREEN = _P["GREEN"]
ORANGE = _P["ORANGE"]
BTN = _P["BTN"]            # pulsanti secondari
BTN_HOVER = _P["BTN_HOVER"]
BTN_BORDER = _P["BTN_BORDER"]
BTN_BORDER_HOVER = _P["BTN_BORDER_HOVER"]
GOLD_TEXT = GOLD_DARK if MODE == "chiaro" else GOLD   # scritte dorate sul fondo (più scure sul chiaro)


def c(hex_color: str, alpha: int = 255) -> QColor:
    col = QColor(hex_color)
    col.setAlpha(alpha)
    return col


CINEMA = "Bebas Neue"       # titoli grandi: il carattere da cinema incluso nell'app (licenza SIL OFL)
CINEMA_FROM = 18            # da questa grandezza in su (sotto resta Bahnschrift, più leggibile)
_fonts_loaded = False


def load_fonts() -> None:
    """Carica i caratteri inclusi nell'app (assets/fonts, anche dentro l'exe)."""
    global _fonts_loaded
    if _fonts_loaded:
        return
    _fonts_loaded = True
    import sys
    from pathlib import Path
    base = Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parents[2]))
    for path in sorted((base / "assets" / "fonts").glob("*.ttf")):
        QFontDatabase.addApplicationFont(str(path))


def text_family() -> str:
    """I testi: Segoe UI Variable (Windows 11), altrimenti Segoe UI."""
    families = QFontDatabase.families()
    return "Segoe UI Variable Text" if "Segoe UI Variable Text" in families else "Segoe UI"


def display_font(size: int, bold: bool = True) -> QFont:
    """Titoli: Bebas Neue (da cinema) dai 18 pixel in su; sotto, il condensato Bahnschrift."""
    load_fonts()
    families = QFontDatabase.families()
    if bold and size >= CINEMA_FROM and CINEMA in families:
        font = QFont(CINEMA)
        font.setPixelSize(round(size * 1.16))  # solo maiuscole: un filo più grande per pareggiare
        font.setLetterSpacing(QFont.SpacingType.AbsoluteSpacing, max(0.5, size / 40))
        return font
    family = "Bahnschrift" if "Bahnschrift" in families else "Segoe UI"
    font = QFont(family)
    font.setPixelSize(size)
    font.setWeight(QFont.Weight.Bold if bold else QFont.Weight.Normal)
    font.setStretch(QFont.Stretch.SemiCondensed)
    return font


def _sheet(pal: dict) -> str:
    BG = pal["BG"]
    SURFACE = pal["SURFACE"]
    SURFACE_2 = pal["SURFACE_2"]
    SURFACE_3 = pal["SURFACE_3"]
    BORDER = pal["BORDER"]
    TEXT = pal["TEXT"]
    MUTED = pal["MUTED"]
    GOLD = pal["GOLD"]
    GOLD_DARK = pal["GOLD_DARK"]
    RED = pal["RED"]
    RED_DARK = pal["RED_DARK"]
    BTN = pal["BTN"]
    BTN_HOVER = pal["BTN_HOVER"]
    BTN_BORDER = pal["BTN_BORDER"]
    BTN_BORDER_HOVER = pal["BTN_BORDER_HOVER"]
    return f"""
* {{
    color: {TEXT};
}}
QMainWindow, QDialog {{ background: {BG}; }}
QWidget#central {{ background: {BG}; }}
QToolTip {{
    background: {SURFACE_3}; color: {TEXT}; border: 1px solid {BORDER};
    padding: 6px 8px; border-radius: 6px;
}}

/* ----- Campi ----- */
QLineEdit, QSpinBox, QComboBox {{
    background: {SURFACE_2};
    border: 1px solid {BORDER};
    border-radius: 10px;
    padding: 9px 12px;
    selection-background-color: {GOLD};
    selection-color: #000;
}}
QLineEdit:focus, QSpinBox:focus, QComboBox:focus {{ border: 1px solid {GOLD}; }}
QLineEdit#pathEdit {{ font-size: 13px; padding: 7px 10px; }}
QComboBox::drop-down {{ border: none; width: 26px; }}
QComboBox::down-arrow {{ image: url(__ARROW__); width: 12px; height: 12px; margin-right: 12px; }}
QComboBox QAbstractItemView {{
    background: {SURFACE_2}; border: 1px solid {BORDER}; border-radius: 8px;
    selection-background-color: {SURFACE_3}; selection-color: {GOLD}; outline: 0; padding: 4px;
}}
QSpinBox::up-button, QSpinBox::down-button {{ width: 0; border: none; }}

/* ----- Pulsanti -----
   piatti, stessa altezza e stesso raggio ovunque; il colore dice l'importanza:
   oro = azione principale, rosso = guarda / applica, grigio = secondarie, trasparente = terziarie */
QPushButton {{
    background: {BTN};
    border: 1px solid {BTN_BORDER};
    border-radius: 8px;
    padding: 8px 16px;
    font-size: 13px;
    font-weight: 600;
    color: {TEXT};
}}
QPushButton:hover {{ background: {BTN_HOVER}; border-color: {BTN_BORDER_HOVER}; }}
QPushButton:pressed {{ background: {SURFACE}; }}
QPushButton:focus {{ outline: none; }}
QPushButton:disabled {{ color: #55525f; border-color: #22222c; background: #121218; }}
QPushButton#goldButton {{ background: {GOLD}; color: #17120a; border: 1px solid {GOLD}; }}
QPushButton#goldButton:hover {{ background: #f2c565; border-color: #f2c565; }}
QPushButton#goldButton:pressed {{ background: #d4a03f; border-color: #d4a03f; }}
QPushButton#goldButton:disabled {{ background: #3a3222; border-color: #3a3222; color: #6d6450; }}
QPushButton#actionButton, QPushButton#playButton {{
    background: {RED}; color: white; border: 1px solid {RED}; border-radius: 8px;
    font-weight: 700;
}}
QPushButton#actionButton {{ padding: 12px 26px; font-size: 15px; }}
QPushButton#playButton {{ padding: 12px 18px; font-size: 15px; }}
QPushButton#actionButton:hover, QPushButton#playButton:hover {{ background: #e5384f; border-color: #e5384f; }}
QPushButton#actionButton:pressed, QPushButton#playButton:pressed {{ background: {RED_DARK}; border-color: {RED_DARK}; }}
QPushButton#actionButton:disabled {{ background: #3a1c22; border-color: #3a1c22; color: #7a5a60; }}
QPushButton#ghostButton {{ background: transparent; border: 1px solid {BTN_BORDER}; }}
QPushButton#ghostButton:hover {{ background: rgba(255, 255, 255, 10); border-color: {BTN_BORDER_HOVER}; }}
QPushButton#iconButton {{ background: transparent; border: none; padding: 6px; border-radius: 8px; font-size: 18px; }}
QPushButton#iconButton:hover {{ background: {SURFACE_3}; }}
QPushButton#segment {{
    background: transparent; border: none; border-radius: 6px; padding: 7px 14px; color: {MUTED};
}}
QPushButton#segment:checked {{ background: {SURFACE_3}; color: {TEXT}; }}
QPushButton#segment:hover:!checked {{ color: {TEXT}; }}
QPushButton#genreChip {{
    background: {BTN}; border: 1px solid {BTN_BORDER}; border-radius: 14px;
    padding: 7px 12px; font-weight: 600; color: {TEXT};
}}
QPushButton#genreChip:hover {{ border-color: {BTN_BORDER_HOVER}; background: {BTN_HOVER}; }}
QPushButton#genreChip:checked {{ background: {GOLD}; color: #17120a; border-color: {GOLD}; }}
QPushButton#headerIcon {{
    background: transparent; border: 1px solid {BTN_BORDER}; border-radius: 8px; padding: 0;
}}
QPushButton#headerIcon:hover {{ background: rgba(255, 255, 255, 12); border-color: {BTN_BORDER_HOVER}; }}
QFrame#segmentBox {{ background: {BTN}; border: 1px solid {BTN_BORDER}; border-radius: 9px; }}

/* ----- Checkbox ----- */
QCheckBox {{ spacing: 9px; color: {TEXT}; }}
QCheckBox::indicator {{
    width: 18px; height: 18px; border-radius: 5px;
    border: 1px solid #4a4858; background: {SURFACE_2};
}}
QCheckBox::indicator:hover {{ border-color: {GOLD}; }}
QCheckBox::indicator:checked {{
    background: {GOLD}; border-color: {GOLD};
    image: url(__CHECK__);
}}

/* ----- Viste ----- */
QListView, QTableView {{
    background: {BG};
    border: none;
    outline: 0;
}}
QTableView {{
    gridline-color: transparent;
    selection-background-color: {SURFACE_3};
    selection-color: {TEXT};
    alternate-background-color: #0e0e13;
}}
QTableView::item {{ padding: 4px 8px; border-bottom: 1px solid #17171f; }}
QTableView::item:selected {{ background: {SURFACE_3}; }}
QTableView::indicator {{
    width: 16px; height: 16px; border-radius: 4px; border: 1px solid #4a4858; background: {SURFACE_2};
}}
QTableView::indicator:checked {{ background: {GOLD}; border-color: {GOLD}; image: url(__CHECK__); }}
QHeaderView::section {{
    background: {SURFACE}; color: {MUTED};
    border: none; border-bottom: 1px solid {BORDER};
    padding: 10px 8px; font-weight: 700; font-size: 11px; text-transform: uppercase;
}}
QTableCornerButton::section {{ background: {SURFACE}; border: none; }}

/* ----- Scrollbar ----- */
QScrollBar:vertical {{ background: transparent; width: 10px; margin: 4px 2px; }}
QScrollBar::handle:vertical {{ background: #33323f; border-radius: 3px; min-height: 40px; }}
QScrollBar::handle:vertical:hover {{ background: {GOLD_DARK}; }}
QScrollBar:horizontal {{ background: transparent; height: 10px; margin: 2px 4px; }}
QScrollBar::handle:horizontal {{ background: #33323f; border-radius: 3px; min-width: 40px; }}
QScrollBar::add-line, QScrollBar::sub-line {{ width: 0; height: 0; }}
QScrollBar::add-page, QScrollBar::sub-page {{ background: transparent; }}

/* ----- Pannelli ----- */
QFrame#card {{ background: {SURFACE}; border: 1px solid {BORDER}; border-radius: 14px; }}
QFrame#detailPanel {{ background: {SURFACE}; border-left: 1px solid {BORDER}; }}
QFrame#actionBar {{ background: {SURFACE}; border-top: 1px solid {BORDER}; }}
QLabel#muted {{ color: {MUTED}; }}
QLabel#sectionTitle {{ color: {MUTED}; font-size: 11px; font-weight: 700; letter-spacing: 1px; }}
QLabel#chip {{
    background: {SURFACE_3}; color: {GOLD}; border-radius: 10px; padding: 3px 10px; font-weight: 600;
}}
QLabel#link {{ color: {GOLD}; }}

/* ----- Scheda ----- */
QLabel#infoChip {{
    color: {TEXT}; background: rgba(255, 255, 255, 8); border: 1px solid {BTN_BORDER};
    border-radius: 6px; padding: 4px 9px; font-size: 12px;
}}
QPushButton#chipLink, QPushButton#chipLinkAccent {{
    background: transparent; color: {TEXT}; border: 1px solid {BTN_BORDER}; border-radius: 6px;
    padding: 5px 11px; font-size: 12px; font-weight: 600;
}}
QPushButton#chipLinkAccent {{ color: {GOLD}; border-color: #5a4720; }}
QPushButton#chipLink:hover, QPushButton#chipLinkAccent:hover {{ background: rgba(255, 255, 255, 12); border-color: {BTN_BORDER_HOVER}; }}
QPushButton#toolButton {{
    background: transparent; border: none; border-radius: 6px; padding: 8px 10px;
    text-align: left; font-size: 13px; font-weight: 500; color: {MUTED};
}}
QPushButton#toolButton:hover {{ background: rgba(255, 255, 255, 10); color: {TEXT}; }}
QPushButton#dangerButton {{
    background: transparent; border: none; border-radius: 6px; padding: 8px 10px;
    text-align: left; font-size: 13px; font-weight: 500; color: #e05a6b;
}}
QPushButton#dangerButton:hover {{ background: rgba(215, 38, 61, 30); color: #ff7586; }}
QPushButton#squareButton {{
    background: {BTN}; border: 1px solid {BTN_BORDER}; border-radius: 8px; padding: 10px;
}}
QPushButton#squareButton:hover {{ background: {BTN_HOVER}; border-color: {BTN_BORDER_HOVER}; }}
QToolButton#posterThumb, QToolButton#posterThumbCurrent {{
    background: transparent; border: 1px solid transparent; border-radius: 8px; padding: 3px;
    color: {MUTED}; font-size: 11px;
}}
QToolButton#posterThumb:hover {{ background: rgba(255, 255, 255, 10); color: {TEXT}; }}
QToolButton#posterThumbCurrent {{ border-color: #5a4720; color: {GOLD}; }}
QLabel#detailTitle {{ color: {TEXT}; }}
QFrame#filtersPanel {{ background: transparent; border: 1px solid rgba(255, 255, 255, 34); border-radius: 12px; }}
QPushButton#filterChip {{
    background: rgba(233, 180, 76, 28); color: {GOLD}; border: 1px solid #5a4720; border-radius: 8px;
    padding: 6px 10px; font-size: 12px;
}}
QPushButton#filterChip:hover {{ background: rgba(233, 180, 76, 45); }}
QPushButton#edgeArrow {{
    background: rgba(8, 8, 12, 200); border: 1px solid rgba(255, 255, 255, 30); border-radius: 12px; padding: 0;
}}
QPushButton#edgeArrow:hover {{ background: rgba(30, 30, 40, 230); border-color: rgba(255, 255, 255, 70); }}
QLabel#toast {{
    background: transparent; color: {TEXT}; border: 1px solid rgba(255, 255, 255, 34); border-radius: 10px;
    padding: 12px 16px; font-size: 13px;
}}
QFrame#playerTop {{ background: qlineargradient(x1:0, y1:0, x2:0, y2:1, stop:0 #121219, stop:1 #08080c);
    border-bottom: 1px solid #1c1c26; }}
QFrame#playerBar {{ background: qlineargradient(x1:0, y1:0, x2:0, y2:1, stop:0 #08080c, stop:1 #121219);
    border-top: 1px solid #1c1c26; }}
QTreeWidget#previewTree {{ background: {SURFACE}; alternate-background-color: {SURFACE_2}; color: {TEXT};
    border: 1px solid {BTN_BORDER}; border-radius: 10px; outline: none; }}
QTreeWidget#previewTree::item {{ padding: 6px 4px; border: none; }}
QTreeWidget#previewTree::indicator {{ width: 16px; height: 16px; border-radius: 4px;
    border: 1px solid #6b6778; background: {SURFACE_2}; }}
QTreeWidget#previewTree::indicator:hover {{ border-color: {GOLD}; }}
QTreeWidget#previewTree::indicator:checked {{ background: {GOLD}; border-color: {GOLD}; image: url(__CHECK__); }}
QTreeWidget#previewTree::item:selected {{ background: rgba(233, 180, 76, 40); color: {TEXT}; }}
QPushButton#orgChip, QPushButton#optChip {{
    background: {SURFACE_2}; border: 1px solid {BTN_BORDER}; border-radius: 15px; padding: 6px 14px;
    color: {MUTED}; font-weight: 600; }}
QPushButton#orgChip:hover, QPushButton#optChip:hover {{ border-color: {GOLD}; color: {TEXT}; }}
QPushButton#orgChip:checked {{ background: rgba(233, 180, 76, 38); border-color: {GOLD}; color: {GOLD}; }}
QPushButton#optChip:checked {{ background: rgba(233, 180, 76, 30); border-color: rgba(233, 180, 76, 140); color: {TEXT}; }}
QPushButton#diskChip {{ background: {SURFACE_2}; border: 1px solid {BTN_BORDER}; border-radius: 10px;
    padding: 7px 14px; text-align: left; color: {TEXT}; font-weight: 600; }}
QPushButton#diskChip:hover {{ border-color: {GOLD}; }}
QPushButton#diskChip:checked {{ background: rgba(233, 180, 76, 38); border-color: {GOLD}; }}
QPushButton#diskChip[offline="true"] {{ color: {MUTED}; background: transparent; }}
QPushButton#optChip:disabled {{ color: #4d4a58; border-color: #24242e; background: transparent; }}
QFrame#reviewBanner {{ background: rgba(233, 180, 76, 22); border: 1px solid rgba(233, 180, 76, 120);
    border-radius: 10px; }}
QPushButton#healthButton {{ background: transparent; border: none; padding: 4px 6px; font-weight: 600; }}
QPushButton#healthButton:hover {{ text-decoration: underline; }}
QFrame#settingsSide {{ background: {SURFACE}; border-right: 1px solid {BORDER}; }}
QListWidget#settingsNav {{ background: transparent; border: none; outline: none; }}
QListWidget#settingsNav::item {{ padding: 9px 10px; margin: 1px 0; border-radius: 8px; color: {MUTED}; }}
QListWidget#settingsNav::item:hover {{ background: {BTN_HOVER}; color: {TEXT}; }}
QListWidget#settingsNav::item:selected {{ background: rgba(233, 180, 76, 30); color: {TEXT}; }}
QFrame#settingsCard {{ background: {SURFACE}; border: 1px solid {BORDER}; border-radius: 12px; }}
QPushButton#themeCard {{ background: {SURFACE_2}; border: 2px solid {BORDER}; border-radius: 12px;
    padding: 10px 12px 8px 12px; text-align: center; }}
QPushButton#themeCard:hover {{ border-color: {BTN_BORDER_HOVER}; }}
QPushButton#themeCard:checked {{ border-color: {GOLD}; background: rgba(233, 180, 76, 22); }}
QFrame#copyPanel {{ background: {SURFACE}; border: 1px solid {BTN_BORDER}; border-radius: 12px; }}
QListWidget#copyList {{ background: transparent; border: none; outline: none; }}
QListWidget#copyList::item {{ padding: 6px 4px; border-radius: 8px; color: {TEXT}; }}
QListWidget#copyList::item:hover {{ background: rgba(255, 255, 255, 10); }}
QListWidget#copyList::item:selected {{ background: rgba(233, 180, 76, 34); color: {TEXT}; }}
QListWidget#copyList::indicator {{ width: 16px; height: 16px; border-radius: 4px;
    border: 1px solid #6b6778; background: {SURFACE_2}; }}
QListWidget#copyList::indicator:checked {{ background: {GOLD}; border-color: {GOLD}; image: url(__CHECK__); }}
QFrame#wizardStep {{ background: {SURFACE_2}; border: 1px solid {BTN_BORDER}; border-radius: 12px; }}
QLabel#wizardNumber {{ background: {GOLD}; color: #17120a; border-radius: 15px; font-weight: 700; font-size: 15px; }}
QLabel#playerEnds {{ color: {GOLD}; font-size: 12px; padding-left: 6px; }}
QPushButton#playerPlay {{ background: #f3efe6; border: none; border-radius: 22px; padding: 10px; margin-right: 4px; }}
QPushButton#playerPlay:hover {{ background: #ffffff; }}
QPushButton#playerPlay[navFocus="true"] {{ border: 3px solid {GOLD}; }}
QFrame#playerBanner {{ background: #16161e; border-top: 1px solid {BTN_BORDER}; }}
QLabel#playerTime {{ color: {MUTED}; font-size: 12px; min-width: 52px; }}
QPushButton#playerIcon {{ background: transparent; border: none; border-radius: 8px; padding: 8px; }}
QPushButton#playerIcon:hover {{ background: rgba(255, 255, 255, 14); }}
QPushButton#playerText {{ background: transparent; border: none; border-radius: 8px; padding: 8px 12px;
    font-weight: 500; }}
QPushButton#playerText:hover {{ background: rgba(255, 255, 255, 14); }}
QSlider#playerSlider::groove:horizontal {{ height: 5px; background: #2d2d3a; border-radius: 2px; }}
QSlider#playerSlider::groove:horizontal:hover {{ height: 8px; border-radius: 4px; }}
QSlider#playerSlider::sub-page:horizontal {{ background: qlineargradient(x1:0, y1:0, x2:1, y2:0, stop:0 #b3122a, stop:1 {RED});
    border-radius: 2px; }}
QSlider#playerSlider::handle:horizontal {{ background: #ffffff; width: 14px; height: 14px; margin: -5px 0;
    border-radius: 7px; }}
QPushButton#playerIcon[navFocus="true"], QPushButton#playerText[navFocus="true"] {{
    background: rgba(233, 180, 76, 40); border: 2px solid {GOLD};
}}
QPushButton#seasonChip {{
    background: transparent; border: 1px solid {BTN_BORDER}; border-radius: 8px; padding: 6px 12px;
    font-size: 12px; color: {MUTED};
}}
QPushButton#seasonChip:hover {{ border-color: {BTN_BORDER_HOVER}; color: {TEXT}; }}
QPushButton#seasonChip:checked {{ background: rgba(233, 180, 76, 30); border-color: {GOLD}; color: {GOLD}; }}
QListWidget#episodeList {{
    background: rgba(255, 255, 255, 4); border: 1px solid {BTN_BORDER}; border-radius: 10px; padding: 6px;
}}
QListWidget#episodeList::item {{ padding: 0 12px; border-radius: 8px; }}
QListWidget#episodeList::item:selected {{ background: {SURFACE_3}; color: {GOLD}; }}
QListWidget#episodeList::item:hover {{ background: rgba(255, 255, 255, 8); }}
QMenu {{
    background: rgba(28, 28, 38, 236); border: 1px solid rgba(255, 255, 255, 30); border-radius: 10px; padding: 6px;
}}
QMenu::item {{ padding: 7px 18px; border-radius: 6px; }}
QMenu::item:selected {{ background: {SURFACE_3}; color: {GOLD}; }}
QMenu::separator {{ height: 1px; background: rgba(255, 255, 255, 25); margin: 5px 8px; }}
QFrame#factsBox {{ background: rgba(255, 255, 255, 6); border: 1px solid {BTN_BORDER}; border-radius: 12px; }}
QLabel#factKey {{ color: {MUTED}; font-size: 12px; }}
QLabel#factValue {{ color: {TEXT}; font-size: 13px; }}
QFrame#detailPanelPopup {{ background: transparent; border: none; }}
QFrame#detailPanelPopup QScrollArea {{ background: transparent; border: none; border-radius: 18px; }}
QPushButton#popupClose {{
    background: rgba(10, 10, 14, 170); color: {TEXT}; border: 1px solid {BORDER}; border-radius: 19px;
    padding: 0;
}}
QPushButton#popupClose:hover {{ background: {BTN_HOVER}; border-color: {BTN_BORDER_HOVER}; }}
QPushButton#popupNav {{
    background: rgba(19, 19, 25, 200); color: {TEXT}; border: 1px solid {BORDER}; border-radius: 14px;
    padding: 0;
}}
QPushButton#popupNav:hover {{ background: {BTN_HOVER}; border-color: {BTN_BORDER_HOVER}; }}

QProgressBar {{
    background: {SURFACE_2}; border: none; border-radius: 2px; max-height: 4px; min-height: 4px;
}}
QProgressBar::chunk {{
    background: qlineargradient(x1:0, y1:0, x2:1, y2:0, stop:0 {RED}, stop:1 {GOLD});
    border-radius: 2px;
}}
QScrollArea {{ background: transparent; border: none; }}
QScrollArea > QWidget > QWidget {{ background: transparent; }}
QMessageBox {{ background: {SURFACE}; }}
QMessageBox QLabel {{ color: {TEXT}; }}
QStatusBar {{ background: {SURFACE}; color: {MUTED}; border-top: 1px solid {BORDER}; }}
"""


# nel tema chiaro i dettagli pensati per lo scuro si rovesciano: veli neri al posto di
# quelli bianchi, bordi e maniglie chiari
_LIGHT_SWAPS = {
    "rgba(255, 255, 255, ": "rgba(0, 0, 0, ", "#33323f": "#c8c0b1", "#4a4858": "#b8af9f", "#6b6778": "#a39a89",
    "#3a3222": "#e6dac0", "#6d6450": "#a3967a", "#3a1c22": "#efd3d7", "#7a5a60": "#a47c83",
    "#5a4720": "#d6b670", "#16161e": "#e9e3d8", "#2d2d3a": "#d3cbbd",
    "#0e0e13": "#f6f3ed", "#17171f": "#e7e1d6", "#121218": "#ece7de", "#22222c": "#ddd5c7", "#55525f": "#a69e90",
    "#24242e": "#e0d9cc", "#4d4a58": "#b3aa9a",
}


def _light(sheet: str) -> str:
    for a, b in _LIGHT_SWAPS.items():
        sheet = sheet.replace(a, b)
    return sheet


STYLESHEET = _light(_sheet(_LIGHT)) if MODE == "chiaro" else _sheet(_DARK)
NIGHT_STYLESHEET = _sheet(_DARK)        # il lettore e la TV restano sempre al buio


def night_stylesheet() -> str:
    """Il foglio scuro per le finestre che restano al buio anche col tema chiaro."""
    from ..config import app_data_dir
    return (NIGHT_STYLESHEET.replace("__CHECK__", (app_data_dir() / "check.svg").as_posix())
            .replace("__ARROW__", (app_data_dir() / "arrow.svg").as_posix()))

