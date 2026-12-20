"""Controlla aggiornamenti: versioni, risposta di GitHub (simulata), download sicuro, sostituzione."""

import hashlib
import os

import pytest

from reorder_film import APP_VERSION, updater

EXE = b"MZ" + b"nuovo exe " * 1000


class _Resp:
    def __init__(self, status=200, data=None, body=b""):
        self.status_code, self._data, self._body = status, data, body
        self.headers = {"Content-Length": str(len(body))}

    def json(self):
        return self._data

    def iter_content(self, size):
        for i in range(0, len(self._body), size):
            yield self._body[i:i + size]

    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False


class _Session:
    def __init__(self, responses):
        self.responses, self.calls = responses, []

    def get(self, url, **kwargs):
        self.calls.append((url, kwargs.get("headers", {})))
        return self.responses.pop(0)


def _release_json(tag="v99.0.0", body=EXE, digest=True):
    asset = {"name": "ReorderFilm.exe", "browser_download_url": "https://example.invalid/ReorderFilm.exe",
             "size": len(body)}
    if digest:
        asset["digest"] = "sha256:" + hashlib.sha256(body).hexdigest()
    return {"tag_name": tag, "body": "## Novità\n- tante cose", "html_url": "https://example.invalid/r",
            "assets": [asset, {"name": "LICENZE.txt", "browser_download_url": "x", "size": 1}]}


def test_confronto_delle_versioni():
    assert updater.parse_version("v4.10.0") == (4, 10, 0)
    assert updater.is_newer("4.10.0", "4.9.0")       # 10 > 9, non in ordine alfabetico
    assert not updater.is_newer("4.9.0", "4.10.0")
    assert not updater.is_newer(APP_VERSION)
    assert updater.is_newer("v99.0.0")


def test_repository_da_controllare(monkeypatch):
    monkeypatch.setattr(updater, "UPDATE_REPO", None)
    assert updater.update_repo({}) is None           # finché non c'è un indirizzo pubblico: spento
    assert updater.update_repo({"aggiornamenti_repo": "utente/download"}) == "utente/download"
    assert updater.update_repo({"aggiornamenti_repo": "../../etc"}) is None
    monkeypatch.setattr(updater, "UPDATE_REPO", "Riki420/reorder-film-download")
    assert updater.update_repo({}) == "Riki420/reorder-film-download"


def test_ultima_versione_da_github():
    session = _Session([_Resp(data=_release_json())])
    rel = updater.fetch_latest("utente/download", session)
    assert rel.version == "99.0.0" and rel.size == len(EXE) and rel.sha256 and "Novità" in rel.notes
    url, headers = session.calls[0]
    assert url == "https://api.github.com/repos/utente/download/releases/latest"
    assert headers["User-Agent"].startswith("ReorderFilm/")   # nessun dato personale
    with pytest.raises(updater.UpdateError, match="Non trovo"):
        updater.fetch_latest("x/y", _Session([_Resp(status=404)]))
    data = _release_json()
    data["assets"] = []
    with pytest.raises(updater.UpdateError, match="non contiene"):
        updater.fetch_latest("x/y", _Session([_Resp(data=data)]))


def test_download_controllato(tmp_path):
    rel = updater.fetch_latest("x/y", _Session([_Resp(data=_release_json())]))
    seen = []
    dest = updater.download(rel, tmp_path / "ReorderFilm.new.exe", lambda d, t: seen.append(d),
                            _Session([_Resp(body=EXE)]))
    assert dest.read_bytes() == EXE and seen[-1] == len(EXE)
    # file alterato: impronta diversa, non si installa
    with pytest.raises(updater.UpdateError, match="non corrisponde"):
        updater.download(rel, tmp_path / "b.exe", None, _Session([_Resp(body=EXE[:-1] + b"X")]))
    assert not (tmp_path / "b.exe").exists() and not (tmp_path / "b.exe.part").exists()
    # file troncato
    with pytest.raises(updater.UpdateError, match="incompleto"):
        updater.download(rel, tmp_path / "c.exe", None, _Session([_Resp(body=EXE[:100])]))


def test_sostituzione_e_pulizia(tmp_path):
    exe = tmp_path / "ReorderFilm.exe"
    exe.write_bytes(b"vecchio")
    new = tmp_path / "ReorderFilm.new.exe"
    new.write_bytes(b"nuovo")
    updater.install(new, exe, restart=False)
    assert exe.read_bytes() == b"nuovo" and (tmp_path / "ReorderFilm.old.exe").read_bytes() == b"vecchio"
    updater.cleanup_old(exe)                           # al riavvio: via il vecchio
    assert not (tmp_path / "ReorderFilm.old.exe").exists() and exe.exists()


def test_finestra_degli_aggiornamenti():
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    from PySide6.QtWidgets import QApplication, QPushButton
    QApplication.instance() or QApplication([])
    from reorder_film.config import Settings
    from reorder_film.gui.settings_dialog import SettingsDialog
    from reorder_film.gui.update_dialog import UpdateDialog
    off = UpdateDialog(None)
    assert "non è ancora attivo" in off.status.text() and off.action_btn.isHidden()
    dlg = UpdateDialog("utente/download", check=False)
    dlg.show_release(updater.Release("99.0.0", "- novità", "u", 50_000_000, None, "p"))
    assert "99.0.0" in dlg.status.text() and not dlg.action_btn.isHidden()
    assert dlg.action_btn.text().strip() == "Scarica e installa"
    same = UpdateDialog("utente/download", check=False)
    same.show_release(updater.Release(APP_VERSION, "", "u", 1, None, ""))
    assert "più recente" in same.status.text() and same.action_btn.isHidden()
    opened = []
    settings = SettingsDialog(Settings(api_key="x"), on_updates=lambda: opened.append(1))
    btn = next(b for b in settings.findChildren(QPushButton) if "aggiornamenti" in b.text())
    btn.click()
    QApplication.processEvents()
    assert opened == [1]
