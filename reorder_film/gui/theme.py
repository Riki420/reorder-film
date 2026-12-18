"""Palette e foglio di stile "sala cinematografica"."""

from PySide6.QtGui import QColor, QFont, QFontDatabase

BG = "#0a0a0e"
SURFACE = "#131319"
SURFACE_2 = "#1b1b24"
SURFACE_3 = "#252531"
BORDER = "#2b2b38"
TEXT = "#f3efe6"
MUTED = "#8e8a9c"
GOLD = "#e9b44c"
GOLD_DARK = "#b9862a"
RED = "#d7263d"
RED_DARK = "#9e1a2c"
GREEN = "#3ecf8e"
ORANGE = "#f08a4b"


def c(hex_color: str, alpha: int = 255) -> QColor:
    col = QColor(hex_color)
    col.setAlpha(alpha)
    return col


def display_font(size: int, bold: bool = True) -> QFont:
    """Font condensato da locandina (Bahnschrift su Windows 10/11)."""
    families = QFontDatabase.families()
    family = "Bahnschrift" if "Bahnschrift" in families else "Segoe UI"
    font = QFont(family)
    font.setPixelSize(size)
    font.setWeight(QFont.Weight.Bold if bold else QFont.Weight.Normal)
    font.setStretch(QFont.Stretch.SemiCondensed)
    return font


STYLESHEET = f"""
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
QLineEdit#pathEdit {{ font-size: 14px; padding: 11px 14px; }}
QComboBox::drop-down {{ border: none; width: 26px; }}
QComboBox::down-arrow {{ image: url(__ARROW__); width: 12px; height: 12px; margin-right: 12px; }}
QComboBox QAbstractItemView {{
    background: {SURFACE_2}; border: 1px solid {BORDER}; border-radius: 8px;
    selection-background-color: {SURFACE_3}; selection-color: {GOLD}; outline: 0; padding: 4px;
}}
QSpinBox::up-button, QSpinBox::down-button {{ width: 0; border: none; }}

/* ----- Pulsanti ----- */
QPushButton {{
    background: {SURFACE_2};
    border: 1px solid {BORDER};
    border-radius: 10px;
    padding: 9px 16px;
    font-weight: 600;
}}
QPushButton:hover {{ background: {SURFACE_3}; border-color: {GOLD_DARK}; }}
QPushButton:pressed {{ background: {SURFACE}; }}
QPushButton:disabled {{ color: #55525f; border-color: #22222c; background: #121218; }}
QPushButton#goldButton {{
    background: qlineargradient(x1:0, y1:0, x2:0, y2:1, stop:0 #f3c766, stop:1 {GOLD_DARK});
    color: #1a1204; border: none;
}}
QPushButton#goldButton:hover {{ background: qlineargradient(x1:0, y1:0, x2:0, y2:1, stop:0 #ffd77d, stop:1 {GOLD}); }}
QPushButton#goldButton:disabled {{ background: #3a3222; color: #6d6450; }}
QPushButton#actionButton {{
    background: qlineargradient(x1:0, y1:0, x2:0, y2:1, stop:0 #ec3a50, stop:1 {RED_DARK});
    color: white; border: none; border-radius: 12px;
    padding: 14px 30px; font-size: 16px; font-weight: 800; letter-spacing: 2px;
}}
QPushButton#actionButton:hover {{ background: qlineargradient(x1:0, y1:0, x2:0, y2:1, stop:0 #ff5064, stop:1 {RED}); }}
QPushButton#actionButton:disabled {{ background: #3a1c22; color: #7a5a60; }}
QPushButton#playButton {{
    background: qlineargradient(x1:0, y1:0, x2:0, y2:1, stop:0 #ec3a50, stop:1 {RED_DARK});
    color: white; border: none; border-radius: 10px; padding: 12px 16px;
    font-size: 14px; font-weight: 800; letter-spacing: 1px;
}}
QPushButton#playButton:hover {{ background: qlineargradient(x1:0, y1:0, x2:0, y2:1, stop:0 #ff5064, stop:1 {RED}); }}
QPushButton#ghostButton {{ background: transparent; border: 1px solid {BORDER}; }}
QPushButton#ghostButton:hover {{ border-color: {GOLD}; color: {GOLD}; }}
QPushButton#iconButton {{ background: transparent; border: none; padding: 6px; border-radius: 8px; font-size: 18px; }}
QPushButton#iconButton:hover {{ background: {SURFACE_3}; }}
QPushButton#segment {{
    background: transparent; border: none; border-radius: 8px; padding: 7px 14px; color: {MUTED};
}}
QPushButton#segment:checked {{ background: {SURFACE_3}; color: {GOLD}; }}
QPushButton#segment:hover:!checked {{ color: {TEXT}; }}
QPushButton#genreChip {{
    background: {SURFACE_2}; border: 1px solid {BORDER}; border-radius: 16px;
    padding: 8px 12px; font-weight: 600; color: {TEXT};
}}
QPushButton#genreChip:hover {{ border-color: {GOLD}; color: {GOLD}; }}
QPushButton#genreChip:checked {{ background: {GOLD}; color: #1a1204; border-color: {GOLD}; }}
QFrame#segmentBox {{ background: {SURFACE_2}; border: 1px solid {BORDER}; border-radius: 10px; }}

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

/* ----- Scheda laterale ----- */
QLabel#infoChip {{
    color: {TEXT}; border: 1px solid {BORDER}; border-radius: 10px; padding: 3px 10px; font-size: 12px;
}}
QPushButton#chipLink, QPushButton#chipLinkAccent {{
    background: {SURFACE_2}; color: {TEXT}; border: 1px solid {BORDER}; border-radius: 10px;
    padding: 4px 12px; font-size: 12px; font-weight: 600; min-height: 0;
}}
QPushButton#chipLinkAccent {{ color: {GOLD}; border-color: {GOLD_DARK}; }}
QPushButton#chipLink:hover, QPushButton#chipLinkAccent:hover {{ border-color: {GOLD}; color: {GOLD}; }}
QPushButton#toolButton {{
    background: transparent; border: 1px solid {BORDER}; border-radius: 8px; padding: 6px 10px;
    text-align: left; font-size: 12px; color: {MUTED};
}}
QPushButton#toolButton:hover {{ border-color: {GOLD}; color: {GOLD}; }}
QPushButton#roundButton {{
    background: {SURFACE_2}; border: 1px solid {BORDER}; border-radius: 10px; padding: 8px 4px; font-size: 15px;
}}
QPushButton#roundButton:hover {{ border-color: {GOLD}; }}
QToolButton#posterThumb, QToolButton#posterThumbCurrent {{
    background: transparent; border: 1px solid transparent; border-radius: 8px; padding: 3px;
    color: {MUTED}; font-size: 10px;
}}
QToolButton#posterThumb:hover {{ border-color: {GOLD}; color: {GOLD}; }}
QToolButton#posterThumbCurrent {{ border-color: {GOLD_DARK}; color: {GOLD}; }}
QLabel#detailTitle {{ color: {TEXT}; }}
QFrame#detailPanelPopup {{ background: transparent; border: none; }}
QFrame#detailPanelPopup QScrollArea {{ background: transparent; border: none; border-radius: 18px; }}
QPushButton#popupClose {{
    background: rgba(10, 10, 14, 170); color: {TEXT}; border: 1px solid {BORDER}; border-radius: 19px;
    font-size: 16px; padding: 0;
}}
QPushButton#popupClose:hover {{ border-color: {GOLD}; color: {GOLD}; }}
QPushButton#popupNav {{
    background: rgba(19, 19, 25, 200); color: {TEXT}; border: 1px solid {BORDER}; border-radius: 14px;
    font-size: 34px; padding: 0 0 6px 0;
}}
QPushButton#popupNav:hover {{ border-color: {GOLD}; color: {GOLD}; }}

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
