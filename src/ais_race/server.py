"""Optional local JSON endpoint; same snapshot can feed future E1001 firmware."""

from __future__ import annotations

import json
import socket
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from threading import Lock, Thread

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
                 watchlist: Watchlist | None = None, crew: Crew | None = None) -> None:
        self.lock = Lock()
        self.snapshot: dict = {}
        self.detected: list[dict] = []
        self.watchlist = watchlist
        self.crew = crew
        owner = self

        class Handler(BaseHTTPRequestHandler):
            def do_GET(self):
                if self.path in ("/", "/Terminus-Bold.woff2"):
                    body = (Path(__file__).parent / ("display.html" if self.path == "/" else "Terminus-Bold.woff2")).read_bytes()
                    self.send_response(200)
                    self.send_header("Content-Type", "text/html; charset=utf-8" if self.path == "/" else "font/woff2")
                    self.send_header("Content-Length", str(len(body)))
                    self.end_headers()
                    self.wfile.write(body)
                    return
                if self.path == "/watchlist" and owner.watchlist:
                    with owner.lock:
                        detected = owner.detected.copy()
                    self.send_json({"mmsi": owner.watchlist.get(), "detected": detected})
                    return
                if self.path == "/crew" and owner.crew:
                    self.send_json(owner.crew.get())
                    return
                if self.path != "/snapshot":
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
                if self.path not in ("/watchlist", "/crew") or (self.path == "/watchlist" and not owner.watchlist) or (self.path == "/crew" and not owner.crew):
                    self.send_error(404)
                    return
                if self.headers.get("Content-Type", "").split(";")[0].strip() != "application/json":
                    self.send_json({"error": "Le contenu doit être du JSON."}, 415)
                    return
                try:
                    length = int(self.headers.get("Content-Length", "0"))
                    if not 0 < length <= (131072 if self.path == "/crew" else 4096):
                        raise ValueError("Requête trop longue ou vide.")
                    payload = json.loads(self.rfile.read(length))
                    if not isinstance(payload, dict):
                        raise ValueError("Format de la liste invalide.")
                    if self.path == "/crew":
                        result = owner.crew.set(payload)
                    else:
                        selected = owner.watchlist.set(payload["mmsi"])
                except (ValueError, KeyError, json.JSONDecodeError) as error:
                    self.send_json({"error": str(error)}, 400)
                    return
                with owner.lock:
                    if self.path == "/crew":
                        owner.snapshot = {**owner.snapshot, "crew": result}
                    else:
                        owner.snapshot = {
                            **owner.snapshot,
                            "targets": [t for t in owner.snapshot.get("targets", [])
                                        if f'{t["mmsi"]:09d}' in selected],
                        }
                self.send_json(result if self.path == "/crew" else {"mmsi": selected})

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
