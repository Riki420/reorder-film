"""Genera assets/icon.ico dal logo disegnato in codice."""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from PySide6.QtGui import QGuiApplication  # noqa: E402

from reorder_film.gui.widgets import logo_pixmap  # noqa: E402

app = QGuiApplication(sys.argv)
out = Path(__file__).resolve().parents[1] / "assets"
out.mkdir(exist_ok=True)
pm = logo_pixmap(256)
if not pm.save(str(out / "icon.ico"), "ICO"):
    raise SystemExit("Impossibile salvare l'icona .ico")
pm.save(str(out / "icon.png"), "PNG")
print("Icona creata:", out / "icon.ico")
