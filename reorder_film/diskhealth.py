"""La salute del disco della collezione, come la vede Windows (senza permessi da
amministratore): il giudizio generale sempre; temperatura, ore di accensione, usura ed
errori di lettura solo se Windows li fornisce (spesso non con i dischi USB)."""

from __future__ import annotations

import json
import shutil
import subprocess
import sys
from dataclasses import dataclass
from pathlib import Path

HEALTH = {"healthy": ("Buona", "good"), "warning": ("Attenzione", "warn"),
          "unhealthy": ("A rischio: copia i film altrove", "bad")}

_SCRIPT = r"""
$ErrorActionPreference = 'Stop'
$p = Get-Partition -DriveLetter '{letter}'
$d = $p | Get-Disk
$ph = Get-PhysicalDisk | Where-Object {{ $_.DeviceId -eq "$($d.Number)" }} | Select-Object -First 1
$r = $null
try {{ $r = $ph | Get-StorageReliabilityCounter }} catch {{ }}
[pscustomobject]@{{
  Name = $d.FriendlyName; Bus = "$($d.BusType)"; Health = "$($d.HealthStatus)"; Status = "$($d.OperationalStatus)";
  Media = "$($ph.MediaType)"; Size = $d.Size; Temp = $r.Temperature; Hours = $r.PowerOnHours; Wear = $r.Wear;
  ReadErrors = $r.ReadErrorsTotal
}} | ConvertTo-Json -Compress
"""


@dataclass
class DiskHealth:
    name: str
    bus: str
    health: str            # healthy | warning | unhealthy | unknown
    status: str
    media: str
    size: int
    temperature: int | None = None
    hours: int | None = None
    wear: int | None = None
    read_errors: int | None = None
    free: int | None = None
    total: int | None = None

    @property
    def label(self) -> str:
        return HEALTH.get(self.health, ("Non disponibile", "unknown"))[0]

    @property
    def level(self) -> str:
        """good | warn | bad | unknown (anche lo spazio quasi finito è un «attenzione»)."""
        level = HEALTH.get(self.health, ("", "unknown"))[1]
        if level == "good" and self.free is not None and self.total and self.free / self.total < 0.05:
            return "warn"
        return level

    @property
    def kind(self) -> str:
        media = {"SSD": "SSD", "HDD": "disco meccanico (HDD)"}.get(self.media, "")
        bus = {"USB": "USB", "NVMe": "NVMe", "SATA": "SATA", "RAID": "interno"}.get(self.bus, self.bus)
        return " · ".join(x for x in (media, bus) if x) or "disco"


def check(root: Path, timeout: float = 20) -> DiskHealth | None:
    """Il disco su cui sta `root` (None se non si riesce a sapere niente)."""
    if sys.platform != "win32":
        return None
    letter = Path(root).anchor[:1].upper()
    if not letter.isalpha():
        return None
    try:
        out = subprocess.run(
            ["powershell", "-NoProfile", "-NonInteractive", "-Command", _SCRIPT.format(letter=letter)],
            capture_output=True, text=True, timeout=timeout,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0)).stdout
        data = json.loads(out.strip() or "null")
    except (OSError, subprocess.SubprocessError, ValueError):
        return None
    if not isinstance(data, dict):
        return None
    result = from_data(data)
    try:
        usage = shutil.disk_usage(Path(root).anchor)
        result.free, result.total = usage.free, usage.total
    except OSError:
        pass
    return result


def from_data(data: dict) -> DiskHealth:
    def num(key):
        value = data.get(key)
        return int(value) if isinstance(value, (int, float)) else None

    return DiskHealth(
        name=(data.get("Name") or "Disco").strip(), bus=data.get("Bus") or "",
        health=(data.get("Health") or "unknown").lower(), status=data.get("Status") or "",
        media=data.get("Media") or "", size=num("Size") or 0, temperature=num("Temp"), hours=num("Hours"),
        wear=num("Wear"), read_errors=num("ReadErrors"))
