"""Durante un film lo schermo non si spegne e il PC non va in sospensione.

Si usa SetThreadExecutionState di Windows: vale finché il lettore lo chiede, e si
annulla da sé se l'app si chiude. Fuori da Windows non fa niente."""

from __future__ import annotations

import sys

ES_CONTINUOUS = 0x80000000
ES_SYSTEM_REQUIRED = 0x00000001
ES_DISPLAY_REQUIRED = 0x00000002

_awake = False


def keep_awake(on: bool) -> bool:
    """True = schermo acceso e niente sospensione; False = di nuovo come sempre.
    Ritorna lo stato chiesto (anche se Windows non c'è)."""
    global _awake
    if on == _awake:
        return _awake
    _awake = on
    if sys.platform == "win32":
        try:
            import ctypes
            flags = ES_CONTINUOUS | (ES_SYSTEM_REQUIRED | ES_DISPLAY_REQUIRED if on else 0)
            ctypes.windll.kernel32.SetThreadExecutionState(flags)
        except (AttributeError, OSError):
            pass
    return _awake


def is_awake() -> bool:
    return _awake
