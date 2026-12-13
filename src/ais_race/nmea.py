"""NMEA 0183 sentences emitted by the Actisense NGW-1 USB gateway."""
from __future__ import annotations

import time
from dataclasses import replace
from .core import Observation


def checked_fields(line: str) -> list[str] | None:
    line = line.strip()
    if not line or line[0] not in "!$" or "*" not in line:
        return None
    body, checksum = line[1:].split("*", 1)
    try:
        expected = int(checksum[:2], 16)
    except ValueError:
        return None
    actual = 0
    for char in body:
        actual ^= ord(char)
    return body.split(",") if actual == expected else None


def position(value: str, hemisphere: str, degree_digits: int) -> float | None:
    try:
        degrees = int(value[:degree_digits])
        minutes = float(value[degree_digits:])
    except ValueError:
        return None
    limit = 90 if degree_digits == 2 else 180
    allowed = ("N", "S") if degree_digits == 2 else ("E", "W")
    if hemisphere not in allowed or not 0 <= degrees <= limit or not 0 <= minutes < 60:
        return None
    return (degrees + minutes / 60) * (-1 if hemisphere in "SW" else 1)


def ais_bits(payload: str, fill: int) -> str | None:
    bits = ""
    for char in payload:
        value = ord(char) - 48
        if value > 40:
            value -= 8
        if not 0 <= value < 64:
            return None
        bits += f"{value:06b}"
    return bits[:-fill] if fill else bits


def uint(bits: str, start: int, width: int) -> int:
    return int(bits[start:start + width], 2)


def signed(bits: str, start: int, width: int) -> int:
    value = uint(bits, start, width)
    return value - (1 << width) if value & (1 << (width - 1)) else value


def ais_name(bits: str, start: int, count: int) -> str:
    return "".join(chr(v + 64 if v < 32 else v)
                   for v in (uint(bits, start + i * 6, 6) for i in range(count))).rstrip("@ ").strip()


class NMEAFeed:
    def __init__(self) -> None:
        self.own: Observation | None = None
        self.own_seen = 0.0
        self.targets: dict[int, Observation] = {}
        self.names: dict[int, str] = {}
        self.fragments: dict[tuple[str, str], tuple[float, list[str]]] = {}
        self.ais_seen = 0.0
        self.sentences = 0
        self.invalid = 0

    def ingest(self, line: str, now: float | None = None) -> None:
        now = time.time() if now is None else now
        fields = checked_fields(line)
        if not fields:
            self.invalid += 1
            return
        self.sentences += 1
        kind = fields[0][-3:]
        if kind == "RMC" and len(fields) >= 10 and fields[2] == "A":
            lat = position(fields[3], fields[4], 2)
            lon = position(fields[5], fields[6], 3)
            try:
                sog, cog = float(fields[7]), float(fields[8]) % 360
            except ValueError:
                return
            if lat is not None and lon is not None and 0 <= sog <= 102.2:
                self.own = Observation(0, "NOTRE BATEAU", lat, lon, sog, cog, now)
                self.own_seen = now
        elif kind in ("VDM", "VDO") and len(fields) >= 7:
            try:
                total, number, fill = int(fields[1]), int(fields[2]), int(fields[6])
            except ValueError:
                return
            if not 1 <= total <= 9 or not 1 <= number <= total or not 0 <= fill <= 5:
                return
            payload = fields[5]
            if total > 1:
                key = (fields[3], fields[4])
                if number == 1:
                    self.fragments[key] = (now, [payload])
                    return
                previous = self.fragments.get(key)
                if not previous or now - previous[0] > 10 or len(previous[1]) != number - 1:
                    return
                previous[1].append(payload)
                if number < total:
                    return
                payload = "".join(previous[1])
                del self.fragments[key]
            bits = ais_bits(payload, fill)
            if not bits or len(bits) < 38:
                return
            message, mmsi = uint(bits, 0, 6), uint(bits, 8, 30)
            if not mmsi:
                return
            if message == 5 and len(bits) >= 232:
                self.names[mmsi] = ais_name(bits, 112, 20) or self.names.get(mmsi, "")
                return
            if message == 24 and len(bits) >= 160 and uint(bits, 38, 2) == 0:
                self.names[mmsi] = ais_name(bits, 40, 20) or self.names.get(mmsi, "")
                return
            if message not in (1, 2, 3, 18, 19) or len(bits) < 128:
                return
            sog_at, lon_at, lat_at, cog_at = (50, 61, 89, 116) if message <= 3 else (46, 57, 85, 112)
            sog, lon, lat, cog = uint(bits, sog_at, 10), signed(bits, lon_at, 28), signed(bits, lat_at, 27), uint(bits, cog_at, 12)
            if sog >= 1023 or cog >= 3600 or abs(lon) > 180 * 600000 or abs(lat) > 90 * 600000:
                return
            name = self.names.get(mmsi) or f"MMSI {mmsi:09d}"
            self.targets[mmsi] = Observation(mmsi, name, lat / 600000, lon / 600000,
                                             sog / 10, cog / 10, now)
            self.ais_seen = now
            if len(self.targets) > 512:
                oldest = min(self.targets, key=lambda key: self.targets[key].timestamp)
                del self.targets[oldest]

    def current(self, now: float | None = None) -> tuple[Observation | None, list[Observation]]:
        now = time.time() if now is None else now
        own = self.own if now - self.own_seen <= 10 else None
        targets = [replace(t, name=self.names.get(t.mmsi) or t.name)
                   for t in self.targets.values() if now - t.timestamp <= 180]
        return own, targets
