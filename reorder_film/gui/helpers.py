"""Funzioni di supporto della finestra principale (testi, HTML, immagini)."""

from __future__ import annotations

from ..parser import season_name

import os
import shutil
import urllib.parse
from pathlib import Path

from PySide6.QtCore import Qt
from PySide6.QtGui import QPixmap

from .. import organizer
from ..organizer import MovieFile
from . import theme

BACKDROP_SIZE = "w780"  # immagini di scena di TMDb: nitide anche a schermo intero


def trailer_url(movie: MovieFile) -> str | None:
    if movie.match and movie.match.trailer:
        return f"https://www.youtube.com/watch?v={movie.match.trailer}"
    title = movie.display_title()
    if not title:
        return None
    year = movie.display_year()
    query = f"{title} {year} trailer ita" if year else f"{title} trailer ita"
    return "https://www.youtube.com/results?search_query=" + urllib.parse.quote_plus(query)


def trailer_label(movie: MovieFile) -> str:
    if movie.match and movie.match.trailer:
        lang = {"it": "ITA", "en": "ENG"}.get(movie.match.trailer_lang or "", "")
        return f"🎬  Guarda il trailer{f'  ({lang})' if lang else ''}"
    return "🔎  Cerca il trailer su YouTube"


def similar_link(item: dict, media: str = "movie") -> str:
    year = f" ({item['year']})" if item.get("year") else ""
    return (f"<a style='color:{theme.TEXT}; text-decoration:none' "
            f"href='https://www.themoviedb.org/{media}/{item['id']}'>{item['title']}{year}</a>")


def series_html(movie: MovieFile, cards: bool) -> str:
    """Serie: episodio scelto, stagioni presenti ed episodi mancanti (secondo TMDb)."""
    if movie.kind != "episode":
        return ""
    lines = []
    ep = movie.episode
    if not cards or not movie.series_rep:
        title = f" · {movie.episode_title}" if movie.episode_title else ""
        lines.append(f"<b>Episodio {ep.code if ep and ep.code else '?'}</b>{title}")
    group = movie.series_group or [movie]
    summary = organizer.season_summary(group)
    if summary:
        lines.append(f"<span style='color:{theme.MUTED}'>📺 SERIE TV · {len(group)} episodi sul disco</span>")
    for row in summary:
        name = season_name(row["season"])
        have, total, missing = len(row["present"]), row["total"], row["missing"]
        if not have:
            lines.append(f"<span style='color:{theme.MUTED}'>{name}: nessun episodio (ne esistono {total})</span>")
        elif not missing:
            lines.append(f"{name}: {have}/{total} <span style='color:{theme.GREEN}'>✓ completa</span>")
        else:
            shown = ", ".join(str(n) for n in missing[:12]) + ("…" if len(missing) > 12 else "")
            lines.append(f"{name}: {have}/{total} <span style='color:{theme.ORANGE}'>· mancano {shown}</span>")
    return "<br>".join(lines)


def video_html(movie: MovieFile) -> str:
    v = movie.video
    if v is None:
        return ""
    parts = []
    if v.quality:
        parts.append(f"<b style='color:{theme.GOLD}'>{v.quality}{' HDR' if v.hdr else ''}</b>")
    if v.duration_text:
        parts.append(f"⏱ {v.duration_text}")
    if v.audio:
        parts.append(f"🔊 {v.audio_text()}")
    subs = [s for s in dict.fromkeys(v.subs) if s]
    if subs:
        parts.append(f"💬 {', '.join(subs)}")
    html = "   ·   ".join(parts)
    if v.italian_audio is False:
        html += f"<br><span style='color:{theme.RED}; font-weight:600'>⚠ Nessuna traccia audio in italiano</span>"
    return html


def antivirus_name() -> str | None:
    """Antivirus noti per bloccare gli exe non firmati (per istruzioni su misura)."""
    roots = [Path(os.environ.get(v, "")) for v in ("ProgramFiles", "ProgramFiles(x86)") if os.environ.get(v)]
    for folder, name in (("Avast Software", "Avast"), ("AVG", "AVG"), ("Avira", "Avira"),
                         ("Bitdefender", "Bitdefender"), ("Norton", "Norton"), ("McAfee", "McAfee"),
                         ("Kaspersky Lab", "Kaspersky"), ("ESET", "ESET")):
        if any((r / folder).exists() for r in roots):
            return name
    return None


def human_size(size: int) -> str:
    for unit in ("B", "KB", "MB", "GB"):
        if size < 1024 or unit == "GB":
            if unit in ("GB", "MB"):
                return f"{size:.1f} {unit}"
            return f"{size:.0f} {unit}"  # (prima i KB uscivano come «771.484375 KB»)
        size /= 1024
    return f"{size:.1f} GB"


def big_size(size: float) -> str:
    """Dimensioni dei dischi: «850 GB», «1,8 TB» (alla italiana, con la virgola)."""
    gb = size / 1024 ** 3
    if gb >= 1000:
        return f"{gb / 1024:.1f} TB".replace(".", ",")
    return f"{gb:.0f} GB" if gb >= 10 else f"{gb:.1f} GB".replace(".", ",")


def disk_space(root) -> tuple[str, str, str] | None:
    """Spazio libero del disco della collezione: (testo, livello, suggerimento).
    Livello: "ok", "low" (meno del 10% o 50 GB) o "full" (meno del 3% o 10 GB)."""
    try:
        usage = shutil.disk_usage(str(root))
    except OSError:
        return None
    free, total = usage.free, usage.total
    drive = os.path.splitdrive(str(root))[0] or str(root)
    text = f"{drive} liberi {big_size(free)} su {big_size(total)}"
    share = free / total if total else 0
    if share < 0.03 or free < 10 * 1024 ** 3:
        return text, "full", "Disco quasi pieno: libera spazio prima di copiare altri film"
    if share < 0.10 or free < 50 * 1024 ** 3:
        return text, "low", "Lo spazio sul disco sta finendo"
    return text, "ok", f"Occupati {big_size(total - free)} ({(1 - share) * 100:.0f}%)"


def expand_series(movies: list[MovieFile]) -> list[MovieFile]:
    """La scheda di una serie vale per tutti i suoi episodi."""
    result, seen = [], set()
    for m in movies:
        for x in (m.series_group if m.series_rep and m.series_group else [m]):
            if id(x) not in seen:
                seen.add(id(x))
                result.append(x)
    return result


def film_key(movie: MovieFile):
    if movie.kind == "episode":  # una serie conta una volta sola
        return ("serie", movie.match.tmdb_id) if movie.match else ("serie", movie.display_title().lower())
    return ("tmdb", movie.match.tmdb_id) if movie.match else ("file", str(movie.path).lower())


def breakable(text: str) -> str:
    """Permette di andare a capo nei nomi di file lunghi senza spazi."""
    for ch in (".", "_", "\\", "-", "]", ")"):
        text = text.replace(ch, ch + "​")
    return text


def rounded(pm: QPixmap, w: int, h: int, radius: int) -> QPixmap:
    from PySide6.QtGui import QPainter, QPainterPath

    out = QPixmap(w, h)
    out.fill(Qt.GlobalColor.transparent)
    p = QPainter(out)
    p.setRenderHint(QPainter.RenderHint.Antialiasing)
    path = QPainterPath()
    path.addRoundedRect(0, 0, w, h, radius, radius)
    p.setClipPath(path)
    p.drawPixmap((w - pm.width()) // 2, (h - pm.height()) // 2, pm)
    p.end()
    return out
