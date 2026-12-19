"""Aggiornamenti dell'app dalle Releases di un repository GitHub pubblico.

Come funziona:
  1. si chiede a GitHub l'ultima Release del repository (UPDATE_REPO) e la si confronta
     con APP_VERSION;
  2. se è più nuova si scarica ReorderFilm.exe accanto all'exe in uso (come .new) e si
     controlla dimensione e impronta SHA-256 dichiarate da GitHub;
  3. l'exe in uso si rinomina in .old (Windows lo permette anche mentre gira), quello
     nuovo prende il suo posto, si riavvia; al prossimo avvio il .old si cancella.

Nessun dato personale: solo una richiesta anonima a api.github.com.
"""

from __future__ import annotations

import hashlib
import os
import re
import subprocess
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Callable

import requests

from . import APP_NAME, APP_VERSION

# Il repository PUBBLICO con le Releases, per esempio "Riki420/reorder-film-download".
# Finché è None il controllo non è attivo (il repository dell'app è privato).
UPDATE_REPO: str | None = None
ASSET_NAME = "ReorderFilm.exe"
USER_AGENT = f"{APP_NAME.replace(' ', '')}/{APP_VERSION} (controllo aggiornamenti)"
TIMEOUT = 15


class UpdateError(Exception):
    """Un problema da mostrare all'utente così com'è."""


@dataclass
class Release:
    version: str
    notes: str
    url: str            # dove scaricare l'exe
    size: int
    sha256: str | None  # impronta dichiarata da GitHub, se c'è
    page: str           # la pagina della Release


def update_repo(settings_extra: dict | None = None) -> str | None:
    """Il repository da controllare: quello scritto qui o, per prove, nelle impostazioni."""
    repo = (settings_extra or {}).get("aggiornamenti_repo") or UPDATE_REPO
    return repo if repo and re.fullmatch(r"[\w.-]+/[\w.-]+", repo) else None


def parse_version(text: str) -> tuple[int, ...]:
    """"v4.10.0" → (4, 10, 0). Le parti non numeriche si ignorano."""
    return tuple(int(n) for n in re.findall(r"\d+", text.split("-")[0])[:4]) or (0,)


def is_newer(candidate: str, current: str = APP_VERSION) -> bool:
    return parse_version(candidate) > parse_version(current)


def fetch_latest(repo: str, session: requests.Session | None = None) -> Release:
    """L'ultima Release pubblicata (non le bozze né le prove)."""
    http = session or requests.Session()
    try:
        resp = http.get(f"https://api.github.com/repos/{repo}/releases/latest", timeout=TIMEOUT,
                        headers={"User-Agent": USER_AGENT, "Accept": "application/vnd.github+json"})
    except requests.RequestException as exc:
        raise UpdateError("Non riesco a contattare GitHub: sei collegato a internet?") from exc
    if resp.status_code == 404:
        raise UpdateError("Non trovo nessuna versione pubblicata.")
    if resp.status_code != 200:
        raise UpdateError(f"GitHub ha risposto con un errore ({resp.status_code}). Riprova più tardi.")
    data = resp.json()
    asset = next((a for a in data.get("assets", []) if a.get("name") == ASSET_NAME), None)
    if asset is None:
        raise UpdateError(f"La versione {data.get('tag_name', '?')} non contiene {ASSET_NAME}.")
    digest = asset.get("digest") or ""
    return Release(
        version=str(data.get("tag_name", "")).lstrip("v"),
        notes=str(data.get("body") or "").strip(),
        url=asset["browser_download_url"],
        size=int(asset.get("size") or 0),
        sha256=digest.split(":", 1)[1].lower() if digest.startswith("sha256:") else None,
        page=str(data.get("html_url") or ""),
    )


def download(release: Release, dest: Path, progress: Callable[[int, int], None] | None = None,
             session: requests.Session | None = None) -> Path:
    """Scarica l'exe in `dest` e controlla che sia arrivato intero (dimensione e impronta)."""
    http = session or requests.Session()
    part = dest.with_name(dest.name + ".part")
    sha = hashlib.sha256()
    done = 0
    try:
        with http.get(release.url, stream=True, timeout=TIMEOUT, headers={"User-Agent": USER_AGENT}) as resp:
            if resp.status_code != 200:
                raise UpdateError(f"Download non riuscito ({resp.status_code}).")
            total = int(resp.headers.get("Content-Length") or release.size or 0)
            with open(part, "wb") as out:
                for chunk in resp.iter_content(1 << 16):
                    out.write(chunk)
                    sha.update(chunk)
                    done += len(chunk)
                    if progress:
                        progress(done, total)
    except requests.RequestException as exc:
        part.unlink(missing_ok=True)
        raise UpdateError("Il download si è interrotto: riprova.") from exc
    if release.size and done != release.size:
        part.unlink(missing_ok=True)
        raise UpdateError("Il file scaricato è incompleto: riprova.")
    if release.sha256 and sha.hexdigest() != release.sha256:
        part.unlink(missing_ok=True)
        raise UpdateError("Il file scaricato non corrisponde a quello pubblicato: non lo installo.")
    os.replace(part, dest)
    return dest


def current_exe() -> Path | None:
    """L'exe in uso, se l'app gira come exe (non dal codice sorgente)."""
    return Path(sys.executable) if getattr(sys, "frozen", False) else None


def install(new_exe: Path, exe: Path, restart: bool = True) -> None:
    """L'exe nuovo prende il posto di quello in uso; poi (se richiesto) lo si avvia."""
    old = exe.with_name(exe.stem + ".old" + exe.suffix)
    old.unlink(missing_ok=True)
    os.replace(exe, old)          # l'exe in uso si può rinominare anche mentre gira
    try:
        os.replace(new_exe, exe)
    except OSError:
        os.replace(old, exe)      # qualcosa è andato storto: si rimette com'era
        raise
    if restart:
        subprocess.Popen([str(exe)], close_fds=True)  # noqa: S603 - l'app appena aggiornata


def cleanup_old(exe: Path | None = None) -> None:
    """Al primo avvio dopo l'aggiornamento: via l'exe vecchio rimasto (.old)."""
    exe = exe or current_exe()
    if exe is None:
        return
    for leftover in (exe.with_name(exe.stem + ".old" + exe.suffix), exe.with_name(exe.stem + ".new" + exe.suffix)):
        try:
            leftover.unlink(missing_ok=True)
        except OSError:
            pass
