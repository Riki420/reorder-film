"""Impostazioni e cartelle dati dell'applicazione (in %APPDATA%\\ReorderFilm)."""

from __future__ import annotations

import json
import os
from dataclasses import asdict, dataclass, field
from pathlib import Path


def app_data_dir() -> Path:
    base = os.environ.get("APPDATA") or str(Path.home())
    path = Path(base) / "ReorderFilm"
    path.mkdir(parents=True, exist_ok=True)
    return path


def cache_dir() -> Path:
    path = app_data_dir() / "cache"
    (path / "posters").mkdir(parents=True, exist_ok=True)
    return path


def undo_dir() -> Path:
    path = app_data_dir() / "undo"
    path.mkdir(parents=True, exist_ok=True)
    return path


@dataclass
class Settings:
    api_key: str = ""
    last_folder: str = ""
    rename: bool = True
    organize: bool = True
    unmatched_folder: bool = True
    group_sagas: bool = True
    include_subfolders: bool = True
    view_mode: str = "home"
    extra: dict = field(default_factory=dict)

    @classmethod
    def load(cls) -> "Settings":
        path = app_data_dir() / "config.json"
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return cls()
        known = {k: v for k, v in data.items() if k in cls.__dataclass_fields__}
        return cls(**known)

    def save(self) -> None:
        path = app_data_dir() / "config.json"
        path.write_text(json.dumps(asdict(self), indent=2, ensure_ascii=False), encoding="utf-8")
