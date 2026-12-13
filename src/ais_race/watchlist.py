"""Persistent MMSI allowlist shared by the simulator and local HTTP interface."""

from __future__ import annotations

import json
import os
import tempfile
from pathlib import Path
from threading import Lock

DEFAULT_BOAT_MMSI = ["503204210", "503097760", "503161750", "503107670", "503080360"]
DEFAULT_BOAT_NAMES = {
    503204210: "MINH RIVER", 503097760: "DISKO TROOPER",
    503161750: "TOUCAN", 503107670: "BRITTANY DOUBLE",
    503080360: "MISTRAL",
}


def validate_mmsi(values: object) -> list[str]:
    if not isinstance(values, list):
        raise ValueError("La liste MMSI doit être un tableau.")
    if len(values) > 100:
        raise ValueError("La liste est limitée à 100 MMSI.")
    result = []
    for value in values:
        if isinstance(value, bool) or not isinstance(value, (int, str)):
            raise ValueError("Chaque MMSI doit contenir 9 chiffres.")
        digits = str(value)
        if len(digits) != 9 or not digits.isascii() or not digits.isdigit():
            raise ValueError("Chaque MMSI doit contenir 9 chiffres.")
        if digits not in result:
            result.append(digits)
    return result


class Watchlist:
    def __init__(self, path: Path, defaults: list[str] | None = None) -> None:
        self.path = path
        self.lock = Lock()
        saved = json.loads(path.read_text(encoding="utf-8")) if path.exists() else {"mmsi": defaults or []}
        self._mmsi = validate_mmsi(saved["mmsi"])

    def get(self) -> list[str]:
        with self.lock:
            return self._mmsi.copy()

    def set(self, values: object) -> list[str]:
        checked = validate_mmsi(values)
        with self.lock:
            self.path.parent.mkdir(parents=True, exist_ok=True)
            payload = json.dumps({"mmsi": checked}, indent=2) + "\n"
            temporary = None
            try:
                with tempfile.NamedTemporaryFile("w", encoding="utf-8", dir=self.path.parent,
                                                 prefix=".watchlist-", suffix=".tmp", delete=False) as file:
                    temporary = Path(file.name)
                    file.write(payload)
                os.replace(temporary, self.path)
            finally:
                if temporary and temporary.exists():
                    temporary.unlink()
            self._mmsi = checked
            return checked.copy()
