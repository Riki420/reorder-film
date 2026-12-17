"""Qualità, durata e lingue lette dal file video vero (MediaInfo), non dal nome."""

from __future__ import annotations

import logging
from dataclasses import asdict, dataclass, field
from pathlib import Path

_log = logging.getLogger(__name__)

# Codici lingua di MediaInfo/Matroska -> sigla mostrata
_LANG = {
    "it": "ITA", "ita": "ITA", "italian": "ITA", "en": "ENG", "eng": "ENG", "english": "ENG",
    "es": "SPA", "spa": "SPA", "fr": "FRA", "fre": "FRA", "fra": "FRA", "de": "GER", "ger": "GER",
    "deu": "GER", "ja": "JPN", "jpn": "JPN", "pt": "POR", "por": "POR", "ru": "RUS", "rus": "RUS",
    "zh": "CHI", "chi": "CHI", "zho": "CHI", "ko": "KOR", "kor": "KOR",
}
QUALITIES = ["4K", "1080p", "720p", "SD"]


def _lang(code: str | None) -> str | None:
    if not code:
        return None
    code = code.strip().lower().split("-")[0]
    if code in ("", "und", "zxx", "mul"):
        return None
    return _LANG.get(code, code.upper()[:3])


@dataclass
class VideoInfo:
    width: int = 0
    height: int = 0
    hdr: bool = False
    duration_ms: int = 0
    audio: list[str | None] = field(default_factory=list)  # una voce per traccia (None = non indicata)
    subs: list[str | None] = field(default_factory=list)

    @property
    def quality(self) -> str | None:
        if not self.width and not self.height:
            return None
        w, h = self.width, self.height
        if w >= 3200 or h >= 1800:
            return "4K"
        if w >= 1800 or h >= 1000:
            return "1080p"
        if w >= 1200 or h >= 700:
            return "720p"
        return "SD"

    @property
    def italian_audio(self) -> bool | None:
        """True/False se le tracce audio dichiarano la lingua; None se non si sa."""
        known = [a for a in self.audio if a]
        if not self.audio or len(known) < len(self.audio):
            return True if "ITA" in known else None
        return "ITA" in known

    @property
    def duration_text(self) -> str:
        minutes = round(self.duration_ms / 60000)
        if minutes <= 0:
            return ""
        return f"{minutes // 60}h {minutes % 60:02d}m" if minutes >= 60 else f"{minutes} min"

    def audio_text(self) -> str:
        names = list(dict.fromkeys(a or "?" for a in self.audio))
        return ", ".join(names)

    def to_dict(self) -> dict:
        return asdict(self)

    @classmethod
    def from_dict(cls, data: dict) -> "VideoInfo":
        return cls(**{k: v for k, v in data.items() if k in cls.__dataclass_fields__})


def media_key(size: int, mtime: float) -> str:
    """Identifica il contenuto del file senza leggerlo: rinomine e spostamenti sullo
    stesso disco non cambiano dimensione e data di modifica."""
    return f"{size}:{int(mtime)}"


def read_video_info(path: Path) -> VideoInfo | None:
    """Legge le intestazioni del file (non tutto il video). None se non si riesce."""
    try:
        from pymediainfo import MediaInfo

        info = MediaInfo.parse(str(path), parse_speed=0.1)
    except Exception as exc:  # noqa: BLE001 - un file illeggibile non deve fermare niente
        _log.warning("MediaInfo non riesce a leggere %s: %s", path.name, exc)
        return None
    result = VideoInfo()
    for track in info.tracks:
        kind = track.track_type
        if kind == "Video" and not result.width:
            result.width = int(track.width or 0)
            result.height = int(track.height or 0)
            hdr = " ".join(str(x) for x in (track.hdr_format, track.hdr_format_compatibility,
                                            track.transfer_characteristics) if x)
            result.hdr = any(tag in hdr for tag in ("HDR", "Dolby Vision", "PQ", "HLG", "2084"))
            if track.duration:
                result.duration_ms = int(float(track.duration))
        elif kind == "Audio":
            result.audio.append(_lang(track.language))
        elif kind == "Text":
            result.subs.append(_lang(track.language))
        elif kind == "General" and not result.duration_ms and track.duration:
            result.duration_ms = int(float(track.duration))
    return result
