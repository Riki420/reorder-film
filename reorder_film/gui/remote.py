"""Il telefono come telecomando: un piccolo server sulla rete di casa che mostra una
pagina con frecce, OK, Indietro, pausa e volume. Si apre inquadrando un codice QR.

Solo rete locale: l'indirizzo contiene un codice segreto (senza, il server risponde 404);
niente internet, niente dati che escono di casa."""

from __future__ import annotations

import io
import secrets
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

from PySide6.QtCore import QObject, Signal
from PySide6.QtGui import QPixmap
from PySide6.QtNetwork import QAbstractSocket, QNetworkInterface

PORT = 8765
COMMANDS = ("up", "down", "left", "right", "ok", "back", "play", "volup", "voldown", "tv")

PAGE = """<!DOCTYPE html>
<html lang="it"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1, maximum-scale=1, user-scalable=no">
<meta name="theme-color" content="#0a0a0e"><title>Reorder Film · Telecomando</title>
<style>
*{box-sizing:border-box;-webkit-tap-highlight-color:transparent;user-select:none;touch-action:manipulation}
body{margin:0;background:#0a0a0e;color:#f3efe6;font-family:system-ui,-apple-system,Segoe UI,Roboto,sans-serif;
display:flex;flex-direction:column;align-items:center;min-height:100vh;padding:22px 18px}
h1{font-size:18px;letter-spacing:1px;margin:4px 0 2px}h1 b{color:#e9b44c}
p{color:#8e8a9c;font-size:13px;margin:0 0 22px}
.pad{display:grid;grid-template-columns:repeat(3,86px);grid-template-rows:repeat(3,86px);gap:10px}
button{background:#1c1c25;border:1px solid #2f2f3c;color:#f3efe6;border-radius:18px;font-size:30px;
display:flex;align-items:center;justify-content:center}
button:active{background:#2c2c38;transform:scale(.96)}
.ok{background:#e9b44c;color:#17120a;border:none;font-size:20px;font-weight:700;border-radius:50%}
.row{display:flex;gap:10px;margin-top:16px;width:278px}.row button{flex:1;height:64px;font-size:16px;font-weight:600}
.red{background:#d7263d;border-color:#d7263d}
#st{margin-top:18px;font-size:12px;color:#8e8a9c;min-height:16px}
form{display:flex;gap:8px;width:278px;margin:0 0 20px}
input{flex:1;min-width:0;background:#15151d;border:1px solid #2f2f3c;border-radius:14px;color:#f3efe6;
font-size:17px;padding:14px 14px;user-select:text;outline:none}
input:focus{border-color:#e9b44c}
form button{font-size:16px;font-weight:600;padding:0 16px;border-radius:14px}
</style></head><body>
<h1>REORDER <b>FILM</b></h1><p>Telecomando</p>
<form id="f"><input id="q" type="search" placeholder="Cerca un film o una serie…" autocomplete="off"
 enterkeyhint="search" maxlength="80"><button>Cerca</button></form>
<div class="pad">
<span></span><button data-k="up">&#9650;</button><span></span>
<button data-k="left">&#9664;</button><button class="ok" data-k="ok">OK</button><button data-k="right">&#9654;</button>
<span></span><button data-k="down">&#9660;</button><span></span>
</div>
<div class="row"><button data-k="back">&#8617; Indietro</button><button class="red" data-k="play">&#9199; Pausa</button></div>
<div class="row"><button data-k="voldown">&#128265; &minus;</button><button data-k="volup">&#128266; +</button></div>
<div class="row"><button data-k="tv">&#128250; Modalit&agrave; TV</button></div>
<div id="st"></div>
<script>
const st=document.getElementById('st');
// il comando parte appena il dito tocca il tasto (non al rilascio): meno ritardo
document.querySelectorAll('button[data-k]').forEach(b=>b.addEventListener('pointerdown',e=>{
  e.preventDefault();
  if(navigator.vibrate)navigator.vibrate(12);
  fetch(location.pathname.replace(/\\/$/,'')+'/k/'+b.dataset.k,{method:'POST',keepalive:true})
   .then(r=>{st.textContent=r.ok?'':'Telecomando scaduto: inquadra di nuovo il QR';})
   .catch(()=>{st.textContent='App non raggiungibile: il PC è acceso e sulla stessa rete?';});
}));
// la ricerca scritta sul telefono arriva alla collezione o alla modalità TV
document.getElementById('f').addEventListener('submit',e=>{
  e.preventDefault();
  const q=document.getElementById('q');
  fetch(location.pathname.replace(/\\/$/,'')+'/s',{method:'POST',body:q.value,
        headers:{'Content-Type':'text/plain;charset=utf-8'}})
   .then(r=>{st.textContent=r.ok?(q.value?'Cerco «'+q.value+'»':'Ricerca cancellata'):'Telecomando scaduto';q.blur();})
   .catch(()=>{st.textContent='App non raggiungibile: il PC è acceso e sulla stessa rete?';});
});
</script></body></html>"""


def clean_query(text: str) -> str:
    """Il testo scritto sul telefono: niente caratteri di controllo, al massimo 80 lettere."""
    return " ".join("".join(ch for ch in text if ch.isprintable()).split())[:80]


def new_token() -> str:
    return secrets.token_urlsafe(6)


def local_ip() -> str | None:
    """L'indirizzo del PC sulla rete di casa (192.168…, 10…, 172.16-31…)."""
    found = []
    for iface in QNetworkInterface.allInterfaces():
        flags = iface.flags()
        if not (flags & QNetworkInterface.InterfaceFlag.IsUp) or flags & QNetworkInterface.InterfaceFlag.IsLoopBack:
            continue
        for entry in iface.addressEntries():
            ip = entry.ip()
            if ip.protocol() != QAbstractSocket.NetworkLayerProtocol.IPv4Protocol:
                continue
            text = ip.toString()
            first, second = (int(x) for x in text.split(".")[:2])
            private = first == 10 or (first == 192 and second == 168) or (first == 172 and 16 <= second <= 31)
            if private:
                found.append((0 if first == 192 else 1, text))
    return sorted(found)[0][1] if found else None


def qr_pixmap(text: str, scale: int = 8) -> QPixmap:
    import segno
    buf = io.BytesIO()
    segno.make(text, error="m").save(buf, kind="png", scale=scale, border=2, dark="#000000", light="#ffffff")
    pm = QPixmap()
    pm.loadFromData(buf.getvalue(), "PNG")
    return pm


class RemoteServer(QObject):
    command = Signal(str)  # uno di COMMANDS, arriva nel thread dell'interfaccia
    search = Signal(str)   # testo da cercare, scritto sul telefono

    def __init__(self, token: str, parent: QObject | None = None):
        super().__init__(parent)
        self.token = token
        self.port: int | None = None
        self._server: ThreadingHTTPServer | None = None
        self._thread: threading.Thread | None = None

    @property
    def running(self) -> bool:
        return self._server is not None

    def url(self, host: str | None = None) -> str | None:
        host = host or local_ip()
        if not host or self.port is None:
            return None
        return f"http://{host}:{self.port}/r/{self.token}"

    def start(self, port: int = PORT, host: str = "0.0.0.0") -> int:
        if self._server is not None:
            return self.port
        handler = self._handler()
        try:
            server = ThreadingHTTPServer((host, port), handler)
        except OSError:
            server = ThreadingHTTPServer((host, 0), handler)  # porta occupata: un'altra
        server.daemon_threads = True
        self._server = server
        self.port = server.server_address[1]
        self._thread = threading.Thread(target=server.serve_forever, name="telecomando", daemon=True)
        self._thread.start()
        return self.port

    def stop(self) -> None:
        server, self._server = self._server, None
        if server is not None:
            server.shutdown()
            server.server_close()
        self.port = None

    def _handler(self):
        remote = self
        prefix = f"/r/{self.token}"

        class Handler(BaseHTTPRequestHandler):
            # connessione che resta aperta fra un tasto e l'altro: risposta più veloce
            protocol_version = "HTTP/1.1"

            def log_message(self, *_args) -> None:  # niente righe sul terminale
                pass

            def _send(self, code: int, body: bytes = b"", kind: str = "text/plain; charset=utf-8") -> None:
                self.send_response(code)
                self.send_header("Content-Type", kind)
                self.send_header("Cache-Control", "no-store")
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                if body:
                    self.wfile.write(body)

            def do_GET(self) -> None:  # noqa: N802
                if self.path.rstrip("/") == prefix:
                    self._send(200, PAGE.encode("utf-8"), "text/html; charset=utf-8")
                else:
                    self._send(404)

            def do_POST(self) -> None:  # noqa: N802
                if self.path == prefix + "/s":
                    length = min(int(self.headers.get("Content-Length") or 0), 400)
                    raw = self.rfile.read(length).decode("utf-8", errors="replace") if length else ""
                    remote.search.emit(clean_query(raw))
                    self._send(204)
                    return
                head, _, name = self.path.rpartition("/k/")
                if head != prefix or name not in COMMANDS:
                    self._send(404)
                    return
                remote.command.emit(name)
                self._send(204)

        return Handler
