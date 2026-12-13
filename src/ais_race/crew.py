"""Persistent five-person watch roster."""

from __future__ import annotations

import json
import os
import re
import tempfile
from datetime import datetime, timezone
from pathlib import Path
from threading import Lock

STATUSES = {"active", "standby", "off"}


def validate_crew(value: object) -> dict:
    if not isinstance(value, dict):
        raise ValueError("Configuration de quart invalide.")
    members = value.get("members")
    if not isinstance(members, list) or len(members) != 5:
        raise ValueError("Il faut exactement cinq équipiers.")
    checked = []
    for member in members:
        if not isinstance(member, dict):
            raise ValueError("Équipier invalide.")
        name, status = member.get("name"), member.get("status")
        if not isinstance(name, str) or not 1 <= len(name.strip()) <= 18:
            raise ValueError("Chaque nom doit contenir entre 1 et 18 caractères.")
        if not isinstance(status, str) or status not in STATUSES:
            raise ValueError("Statut de quart invalide.")
        checked.append({"name": name.strip(), "status": status})
    rotation = value.get("rotation_minutes", 5)
    if type(rotation) is not int or rotation not in (5, 10):
        raise ValueError("Le défilement doit être de 5 ou 10 minutes.")
    times = value.get("iridium_times", ["06:35", "18:35"])
    if not isinstance(times, list) or len(times) > 4 or any(
            not isinstance(item, str) or not re.fullmatch(r"(?:[01][0-9]|2[0-3]):[0-5][0-9]", item)
            for item in times):
        raise ValueError("Horaires Iridium invalides (HH:MM).")
    slots = value.get("slots", [])
    if not isinstance(slots, list) or len(slots) > 1000:
        raise ValueError("Le planning ne peut pas dépasser 1000 créneaux.")
    checked_slots = []
    for slot in slots:
        if not isinstance(slot, dict) or type(slot.get("member")) is not int or not 0 <= slot["member"] < 5:
            raise ValueError("Équipier du créneau invalide.")
        if slot.get("status") not in STATUSES:
            raise ValueError("État du créneau invalide.")
        try:
            start = datetime.fromisoformat(slot["start"].replace("Z", "+00:00"))
            end = datetime.fromisoformat(slot["end"].replace("Z", "+00:00"))
        except (KeyError, AttributeError, ValueError) as error:
            raise ValueError("Dates de créneau invalides.") from error
        if start.tzinfo is None or end.tzinfo is None or end <= start:
            raise ValueError("Chaque créneau doit avoir un début et une fin datés.")
        checked_slots.append({"member": slot["member"], "status": slot["status"],
                              "start": start.astimezone(timezone.utc).isoformat().replace("+00:00", "Z"),
                              "end": end.astimezone(timezone.utc).isoformat().replace("+00:00", "Z")})
    checked_slots.sort(key=lambda slot: (slot["member"], slot["start"]))
    for previous, current in zip(checked_slots, checked_slots[1:]):
        if previous["member"] == current["member"] and previous["end"] > current["start"]:
            raise ValueError("Deux créneaux d'un même équipier se chevauchent.")
    demo = value.get("demo", False)
    if type(demo) is not bool:
        raise ValueError("Indicateur de démonstration invalide.")
    return {"members": checked, "rotation_minutes": rotation,
            "iridium_times": times, "slots": checked_slots, "demo": demo}


class Crew:
    def __init__(self, path: Path) -> None:
        self.path = path
        self.lock = Lock()
        default = {"members": [{"name": name, "status": "off"}
                               for name in ("Noa", "Charlotte", "David", "Mathieu", "Christophe")],
                   "rotation_minutes": 5,
                   "iridium_times": ["06:35", "18:35"], "slots": [], "demo": False}
        saved = json.loads(path.read_text(encoding="utf-8")) if path.exists() else default
        self._crew = validate_crew(saved)

    def get(self) -> dict:
        with self.lock:
            return self._copy()

    def _copy(self) -> dict:
        return {"members": [member.copy() for member in self._crew["members"]],
                "rotation_minutes": self._crew["rotation_minutes"],
                "iridium_times": self._crew["iridium_times"].copy(),
                "slots": [slot.copy() for slot in self._crew["slots"]],
                "demo": self._crew["demo"]}

    def set(self, value: object) -> dict:
        checked = validate_crew(value)
        with self.lock:
            self.path.parent.mkdir(parents=True, exist_ok=True)
            temporary = None
            try:
                with tempfile.NamedTemporaryFile("w", encoding="utf-8", dir=self.path.parent,
                                                 prefix=".crew-", suffix=".tmp", delete=False) as file:
                    temporary = Path(file.name)
                    json.dump(checked, file, ensure_ascii=False, indent=2)
                    file.write("\n")
                os.replace(temporary, self.path)
            finally:
                if temporary and temporary.exists():
                    temporary.unlink()
            self._crew = checked
            return self._copy()
