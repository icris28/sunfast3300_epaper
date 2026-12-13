"""Optional local JSON endpoint; same snapshot can feed future E1001 firmware."""

from __future__ import annotations

import json
import socket
from collections.abc import Callable
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from threading import Lock, Thread
from urllib.parse import urlsplit

STATIC = Path(__file__).parent / "static"
ASSETS = {"index.html": "text/html", "style.css": "text/css", "core.js": "text/javascript",
          "epaper.js": "text/javascript", "renderer.js": "text/javascript", "app.js": "text/javascript"}

from .watchlist import Watchlist
from .crew import Crew


class LocalHTTPServer(ThreadingHTTPServer):
    allow_reuse_address = False

    def server_bind(self):
        if hasattr(socket, "SO_EXCLUSIVEADDRUSE"):
            self.socket.setsockopt(socket.SOL_SOCKET, socket.SO_EXCLUSIVEADDRUSE, 1)
        super().server_bind()


class SnapshotServer:
    def __init__(self, host: str = "127.0.0.1", port: int = 8765,
                 watchlist: Watchlist | None = None, crew: Crew | None = None,
                 mode_get: Callable[[], bool] | None = None,
                 mode_set: Callable[[bool], bool] | None = None) -> None:
        self.lock = Lock()
        self.snapshot: dict = {}
        self.detected: list[dict] = []
        self.watchlist = watchlist
        self.crew = crew
        self.mode_get = mode_get
        self.mode_set = mode_set
        owner = self

        class Handler(BaseHTTPRequestHandler):
            def do_GET(self):
                path = urlsplit(self.path).path
                if path in ("/", "/Terminus-Bold.woff2"):
                    body = (Path(__file__).parent / ("display.html" if path == "/" else "Terminus-Bold.woff2")).read_bytes()
                    self.send_response(200)
                    self.send_header("Content-Type", "text/html; charset=utf-8" if path == "/" else "font/woff2")
                    self.send_header("Content-Length", str(len(body)))
                    self.end_headers()
                    self.wfile.write(body)
                    return
                asset = "index.html" if path == "/lab/" else path.removeprefix("/lab/") if path.startswith("/lab/") else ""
                if asset in ASSETS:
                    body = (STATIC / asset).read_bytes()
                    if asset == "index.html":
                        body = body.replace(b'data-source="demo"', b'data-source="server"')
                    self.send_response(200)
                    self.send_header("Content-Type", ASSETS[asset] + "; charset=utf-8")
                    self.send_header("Content-Length", str(len(body)))
                    self.end_headers()
                    self.wfile.write(body)
                    return
                if path == "/watchlist" and owner.watchlist:
                    with owner.lock:
                        detected = owner.detected.copy()
                    self.send_json({"mmsi": owner.watchlist.get(), "detected": detected})
                    return
                if path == "/crew" and owner.crew:
                    self.send_json(owner.crew.get())
                    return
                if path == "/mode" and owner.mode_get:
                    self.send_json({"test": owner.mode_get()})
                    return
                if path != "/snapshot":
                    self.send_error(404)
                    return
                with owner.lock:
                    snapshot = owner.snapshot.copy()
                self.send_json(snapshot)

            def send_json(self, value, status=200):
                body = json.dumps(value).encode("utf-8")
                self.send_response(status)
                self.send_header("Content-Type", "application/json; charset=utf-8")
                self.send_header("Cache-Control", "no-store")
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)

            def do_POST(self):
                path = urlsplit(self.path).path
                if path not in ("/watchlist", "/crew", "/mode") or (path == "/watchlist" and not owner.watchlist) or (path == "/crew" and not owner.crew) or (path == "/mode" and not owner.mode_set):
                    self.send_error(404)
                    return
                if self.headers.get("Content-Type", "").split(";")[0].strip() != "application/json":
                    self.send_json({"error": "Le contenu doit être du JSON."}, 415)
                    return
                try:
                    length = int(self.headers.get("Content-Length", "0"))
                    if not 0 < length <= (131072 if path == "/crew" else 4096):
                        raise ValueError("Requête trop longue ou vide.")
                    payload = json.loads(self.rfile.read(length))
                    if not isinstance(payload, dict):
                        raise ValueError("Format de la liste invalide.")
                    if path == "/mode":
                        if type(payload.get("test")) is not bool:
                            raise ValueError("Le mode test doit être vrai ou faux.")
                        result = {"test": owner.mode_set(payload["test"])}
                    elif path == "/crew":
                        result = owner.crew.set(payload)
                    else:
                        selected = owner.watchlist.set(payload["mmsi"])
                except (ValueError, KeyError, json.JSONDecodeError) as error:
                    self.send_json({"error": str(error)}, 400)
                    return
                with owner.lock:
                    if path == "/crew":
                        owner.snapshot = {**owner.snapshot, "crew": result}
                    elif path == "/watchlist" and not (owner.mode_get and owner.mode_get()):
                        owner.snapshot = {
                            **owner.snapshot,
                            "targets": [t for t in owner.snapshot.get("targets", [])
                                        if f'{t["mmsi"]:09d}' in selected],
                        }
                self.send_json(result if path in ("/crew", "/mode") else {"mmsi": selected})

            def log_message(self, format, *args):
                pass

        self.httpd = LocalHTTPServer((host, port), Handler)

    def update(self, snapshot: dict, detected: list[dict] | None = None) -> None:
        with self.lock:
            self.snapshot = snapshot
            if detected is not None:
                self.detected = detected

    def start(self) -> None:
        Thread(target=self.httpd.serve_forever, daemon=True).start()

    def close(self) -> None:
        self.httpd.shutdown()
        self.httpd.server_close()
