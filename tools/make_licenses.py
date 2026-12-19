"""Crea LICENZE.txt: i componenti di terze parti inclusi in ReorderFilm.exe, con versione,
licenza, dove trovare il codice sorgente e il testo delle licenze installato con ogni pacchetto.

Uso:  python tools/make_licenses.py   (dalla cartella del progetto, prima di compilare)
"""

from __future__ import annotations

import os
import sys
from importlib.metadata import PackageNotFoundError, distribution
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "LICENZE.txt"

# (pacchetto, nome mostrato, licenza, dove sta il codice sorgente)
COMPONENTS = [
    ("PySide6", "Qt for Python (PySide6, shiboken6) e Qt 6",
     "LGPL-3.0 (oppure GPL-2.0 / GPL-3.0)", "https://code.qt.io/  ·  https://download.qt.io/official_releases/"),
    (None, "FFmpeg (libavcodec, libavformat, libavutil, libswresample, libswscale), dentro PySide6",
     "LGPL-2.1 o successiva (compilato senza le parti GPL)", "https://ffmpeg.org/download.html"),
    ("requests", "Requests", "Apache-2.0", "https://github.com/psf/requests"),
    ("urllib3", "urllib3", "MIT", "https://github.com/urllib3/urllib3"),
    ("certifi", "certifi", "MPL-2.0", "https://github.com/certifi/python-certifi"),
    ("charset-normalizer", "charset-normalizer", "MIT", "https://github.com/jawah/charset_normalizer"),
    ("idna", "idna", "BSD-3-Clause", "https://github.com/kjd/idna"),
    ("pymediainfo", "pymediainfo", "MIT", "https://github.com/sbraz/pymediainfo"),
    (None, "MediaInfo (MediaInfo.dll, dentro pymediainfo)", "BSD-2-Clause", "https://mediaarea.net/MediaInfo"),
    ("segno", "Segno (codici QR)", "BSD-3-Clause", "https://github.com/heuer/segno"),
    (None, "Bebas Neue 2.000 (carattere dei titoli), Copyright 2010 Dharma Type",
     "SIL Open Font License 1.1 (scritta anche dentro il file del carattere)",
     "https://github.com/dharmatype/Bebas-Neue  ·  testo: https://openfontlicense.org"),
    (None, "Python", "PSF License", "https://www.python.org/"),
    ("pyinstaller", "PyInstaller (solo il programma di avvio dell'exe)",
     "GPL-2.0 con eccezione per i programmi creati", "https://github.com/pyinstaller/pyinstaller"),
]

HEADER = """REORDER FILM — COMPONENTI DI TERZE PARTI E LICENZE
====================================================

Reorder Film usa questi componenti, ognuno con la propria licenza. Sono inclusi così come
sono distribuiti, senza modifiche.

Dati e locandine: The Movie Database (TMDB). Questo prodotto usa le API di TMDB ma non è
approvato né certificato da TMDB. https://www.themoviedb.org/

"""

LGPL_NOTE = """
LIBRERIE LGPL (Qt / PySide6 e FFmpeg)
-------------------------------------
Qt, PySide6 e FFmpeg sono distribuiti con la GNU Lesser General Public License. Le librerie
sono usate senza modifiche e collegate in modo dinamico (file .dll e .pyd separati, che
l'exe estrae all'avvio). Il codice sorgente di queste librerie si trova agli indirizzi
indicati sopra; su richiesta si possono avere anche i file necessari per usare l'app con
versioni modificate di queste librerie.

Testo delle licenze:
  GNU LGPL 3.0   https://www.gnu.org/licenses/lgpl-3.0.html
  GNU GPL 3.0    https://www.gnu.org/licenses/gpl-3.0.html
  GNU LGPL 2.1   https://www.gnu.org/licenses/old-licenses/lgpl-2.1.html
  Python (PSF)   https://docs.python.org/3/license.html
"""


def _version(package: str | None) -> str:
    if package is None:
        return ""
    try:
        return distribution(package).version
    except PackageNotFoundError:
        return "?"


def _license_texts() -> list[tuple[str, str]]:
    """I testi delle licenze installati con i pacchetti (MIT, BSD, Apache, MPL…)."""
    out = []
    for package, name, _lic, _src in COMPONENTS:
        if package is None:
            continue
        try:
            dist = distribution(package)
        except PackageNotFoundError:
            continue
        for f in dist.files or []:
            low = str(f).lower()
            if ("license" in low or "copying" in low) and "commercial" not in low:
                path = Path(dist.locate_file(f))
                try:
                    text = path.read_text(encoding="utf-8", errors="replace").strip()
                except OSError:
                    continue
                if path.suffix.lower() == ".html":
                    continue  # il testo di MediaInfo è in HTML: c'è il link sopra
                out.append((f"{name} {dist.version}", text))
    return out


def build() -> str:
    lines = [HEADER, "COMPONENTI", "----------"]
    for package, name, lic, src in COMPONENTS:
        version = _version(package)
        lines.append(f"- {name}{' ' + version if version else ''}")
        lines.append(f"    Licenza: {lic}")
        lines.append(f"    Sorgente: {src}")
    lines.append(LGPL_NOTE)
    for title, text in _license_texts():
        lines += ["", "=" * 78, title, "=" * 78, text]
    return "\n".join(lines).rstrip() + "\n"


def main() -> int:
    OUT.write_text(build(), encoding="utf-8")
    print(f"Scritto {OUT.relative_to(ROOT)} ({OUT.stat().st_size // 1024} KB)")
    return 0


if __name__ == "__main__":
    os.chdir(ROOT)
    sys.exit(main())
