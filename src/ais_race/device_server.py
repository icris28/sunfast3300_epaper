"""Read-only, token-protected LAN feed for the physical E1001."""

from __future__ import annotations

import hmac
import json
import secrets
from datetime import datetime, timedelta, timezone
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from threading import Lock, Thread


def load_or_create_token(path: Path) -> str:
    if path.exists():
        token = path.read_text(encoding="ascii").strip()
        if len(token) < 32:
            raise ValueError(f"Token invalide dans {path}")
        return token
    path.parent.mkdir(parents=True, exist_ok=True)
    token = secrets.token_hex(24)
    try:
        with path.open("x", encoding="ascii") as file:
            file.write(token + "\n")
    except FileExistsError:
        return load_or_create_token(path)
    return token


def compact_snapshot(snapshot: dict, current_utc: datetime | None = None) -> dict:
    """Limit history to five minutes and one point per 15 seconds for the E1001."""
    now = snapshot.get("timestamp", 0)
    result = {key: value for key, value in snapshot.items() if key != "targets"}
    current_utc = current_utc or datetime.now(timezone.utc)
    result["server_utc"] = current_utc.isoformat().replace("+00:00", "Z")
    crew = result.get("crew")
    if crew:
        first = current_utc - timedelta(minutes=30)
        last = current_utc + timedelta(hours=4)
        slots = [slot for slot in crew.get("slots", [])
                 if datetime.fromisoformat(slot["start"].replace("Z", "+00:00")) < last
                 and datetime.fromisoformat(slot["end"].replace("Z", "+00:00")) > first]
        result["crew"] = {**crew, "slots": slots}

    result["targets"] = []
    for target in snapshot.get("targets", []):
        points = [point for point in target.get("history", [])
                  if point[0] >= now - 300]
        sampled = []
        for point in points:
            if not sampled or point[0] - sampled[-1][0] >= 15:
                sampled.append(point)
        if points and sampled[-1] != points[-1]:
            sampled.append(points[-1])
        result["targets"].append({**target, "history": sampled})
    return result


class DeviceSnapshotServer:
    def __init__(self, token: str, port: int = 8767, host: str = "0.0.0.0"):
        if len(token) < 32:
            raise ValueError("Le jeton de l'appareil est trop court.")
        self.token = token
        self.lock = Lock()
        self.snapshot: dict = {}
        owner = self

        class Handler(BaseHTTPRequestHandler):
            def do_GET(self):
                if self.path != "/snapshot":
                    self.send_error(404)
                    return
                expected = "Bearer " + owner.token
                if not hmac.compare_digest(self.headers.get("Authorization", ""), expected):
                    self.send_error(401)
                    return
                with owner.lock:
                    snapshot = compact_snapshot(owner.snapshot)
                body = json.dumps(snapshot, separators=(",", ":")).encode("utf-8")
                self.send_response(200)
                self.send_header("Content-Type", "application/json; charset=utf-8")
                self.send_header("Cache-Control", "no-store")
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)

            def log_message(self, format, *args):
                pass

        self.httpd = ThreadingHTTPServer((host, port), Handler)

    def update(self, snapshot: dict) -> None:
        with self.lock:
            self.snapshot = snapshot

    def start(self) -> None:
        Thread(target=self.httpd.serve_forever, daemon=True).start()

    def close(self) -> None:
        self.httpd.shutdown()
        self.httpd.server_close()
