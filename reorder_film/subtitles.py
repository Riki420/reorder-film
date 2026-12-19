"""Sottotitoli in file .srt separati: trovarli accanto al video, capirne la lingua dal nome
e leggerli (anche con codifiche vecchie, frequenti nei file italiani)."""

from __future__ import annotations

import bisect
import re
from dataclasses import dataclass, field
from pathlib import Path

# parole nel nome del file → lingua
_LANGS = {
    "it": ("ita", "it", "italian", "italiano"),
    "en": ("eng", "en", "english", "inglese"),
    "fr": ("fre", "fra", "fr", "french", "francese"),
    "de": ("ger", "deu", "de", "german", "tedesco"),
    "es": ("spa", "es", "spanish", "spagnolo"),
}
LANG_NAMES = {"it": "Italiano", "en": "Inglese", "fr": "Francese", "de": "Tedesco", "es": "Spagnolo"}
SUB_FOLDERS = ("subs", "sub", "subtitles", "sottotitoli")
_TIME = re.compile(r"(\d{1,2}):(\d{2}):(\d{2})[,.](\d{1,3})\s*-->\s*(\d{1,2}):(\d{2}):(\d{2})[,.](\d{1,3})")
_TAG = re.compile(r"<[^>]+>|\{\\[^}]*\}")


@dataclass
class SubtitleFile:
    path: Path
    lang: str          # "it", "en"… o "" se il nome non lo dice
    forced: bool = False

    @property
    def label(self) -> str:
        name = LANG_NAMES.get(self.lang, "Sottotitoli")
        return f"{name}{' · solo parti in lingua straniera' if self.forced else ''} · file .srt"


@dataclass
class SubtitleTrack:
    starts: list[int] = field(default_factory=list)
    ends: list[int] = field(default_factory=list)
    texts: list[str] = field(default_factory=list)

    def text_at(self, ms: int) -> str:
        """Il testo da mostrare a quel punto del film (vuoto fra una battuta e l'altra)."""
        i = bisect.bisect_right(self.starts, ms) - 1
        # di solito una battuta sola; se due si sovrappongono si mostrano insieme
        lines = [self.texts[j] for j in range(max(0, i - 2), i + 1) if self.starts[j] <= ms < self.ends[j]]
        return "\n".join(lines)

    def __len__(self) -> int:
        return len(self.texts)


def _lang_of(name: str) -> tuple[str, bool]:
    words = re.split(r"[.\s_\-\[\]()]+", name.lower())
    forced = "forced" in words or "forzati" in words
    for code, keys in _LANGS.items():
        if any(k in words for k in keys):
            return code, forced
    return "", forced


def find_subtitles(video: Path) -> list[SubtitleFile]:
    """I .srt accanto al video («Film.srt», «Film.ita.srt»…) o in una sottocartella Subs.
    Prima gli italiani, poi gli altri."""
    stem = video.stem.lower()
    found: list[SubtitleFile] = []
    folders = [video.parent] + [video.parent / f for f in SUB_FOLDERS]
    for folder in folders:
        try:
            entries = list(folder.iterdir()) if folder.is_dir() else []
        except OSError:
            continue
        for f in entries:
            if f.suffix.lower() != ".srt" or not f.is_file():
                continue
            name = f.stem.lower()
            # nella cartella del video: deve iniziare col nome del video; in Subs basta il .srt
            if folder == video.parent and not name.startswith(stem):
                continue
            lang, forced = _lang_of(name[len(stem):] if name.startswith(stem) else name)
            found.append(SubtitleFile(f, lang, forced))
    found.sort(key=lambda s: (s.lang != "it", s.forced, s.lang or "zz", s.path.name.lower()))
    return found


def _decode(raw: bytes) -> str:
    for enc in ("utf-8-sig", "cp1252", "latin-1"):
        try:
            return raw.decode(enc)
        except UnicodeDecodeError:
            continue
    return raw.decode("utf-8", errors="replace")


def parse_srt(text: str) -> SubtitleTrack:
    track = SubtitleTrack()
    items = []
    for block in re.split(r"\r?\n\s*\r?\n", text.replace("\ufeff", "")):
        m = _TIME.search(block)
        if not m:
            continue
        g = [int(x) for x in m.groups()]
        start = ((g[0] * 60 + g[1]) * 60 + g[2]) * 1000 + int(str(m.group(4)).ljust(3, "0"))
        end = ((g[4] * 60 + g[5]) * 60 + g[6]) * 1000 + int(str(m.group(8)).ljust(3, "0"))
        body = block[m.end():].strip()
        body = _TAG.sub("", body).strip()
        if body and end > start:
            items.append((start, end, body))
    items.sort()
    for start, end, body in items:
        track.starts.append(start)
        track.ends.append(end)
        track.texts.append(body)
    return track


def read_srt(path: Path) -> SubtitleTrack:
    try:
        raw = path.read_bytes()
    except OSError:
        return SubtitleTrack()
    if len(raw) > 5 * 1024 * 1024:   # un .srt vero non è mai così grande
        return SubtitleTrack()
    return parse_srt(_decode(raw))
