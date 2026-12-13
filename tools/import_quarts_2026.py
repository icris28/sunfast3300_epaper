"""Convert the six-page Sydney/Hobart 2026 watch plan to dated UTC slots."""
from __future__ import annotations

import argparse
import json
import re
from datetime import datetime, timedelta, timezone
from pathlib import Path

from pypdf import PdfReader

from ais_race.crew import Crew, validate_crew

NAMES = ("Noa", "Charlotte", "David", "Mathieu", "Christophe")
LOCAL_ZONE = timezone(timedelta(hours=11))
START = datetime(2026, 12, 26, 16, tzinfo=LOCAL_ZONE)
END = datetime(2026, 12, 31, 16, tzinfo=LOCAL_ZONE)
ROW = re.compile(
    r"^\s*(\d{2})h\D+(\d{2})h\s+"
    r"(Noa|Charlotte|David|Mathieu|Christophe)\s+et\s+"
    r"(Noa|Charlotte|David|Mathieu|Christophe)\s+"
    r"(Noa|Charlotte|David|Mathieu|Christophe)\s+"
    r"(Noa|Charlotte|David|Mathieu|Christophe)\s*$"
)


def parse_pdf(path: Path) -> list[tuple[datetime, tuple[str, ...]]]:
    pdf = PdfReader(path)
    if len(pdf.pages) != 6:
        raise ValueError("Le planning doit avoir six pages.")
    rows = []
    expected = START
    for page_index, page in enumerate(pdf.pages):
        extracted = [match.groups() for line in page.extract_text(extraction_mode="layout").splitlines()
                     if (match := ROW.match(line))]
        expected_count = 8 if page_index == 0 else 16 if page_index == 5 else 24
        if len(extracted) != expected_count:
            raise ValueError(f"Page {page_index+1}: {len(extracted)} heures au lieu de {expected_count}.")
        for start_hour, end_hour, *names in extracted:
            hour = datetime(expected.year, expected.month, expected.day,
                            int(start_hour), tzinfo=LOCAL_ZONE)
            if hour != expected or (int(start_hour) + 1) % 24 != int(end_hour):
                raise ValueError(f"Rupture horaire à {expected.isoformat()}.")
            if len(set(names)) != 4 or any(name not in NAMES for name in names):
                raise ValueError(f"Équipage invalide à {expected.isoformat()}.")
            rows.append((hour, tuple(names)))
            expected += timedelta(hours=1)
    if expected != END or len(rows) != 120:
        raise ValueError("La période du planning n'est pas complète.")
    return rows


def slots_from_rows(rows: list[tuple[datetime, tuple[str, ...]]]) -> list[dict]:
    half_hours: dict[str, list[tuple[datetime, str]]] = {name: [] for name in NAMES}
    for hour, (active_a, active_b, standby_first, standby_second) in rows:
        for minute, standby in ((0, standby_first), (30, standby_second)):
            moment = hour + timedelta(minutes=minute)
            for name in NAMES:
                status = "active" if name in (active_a, active_b) else (
                    "standby" if name == standby else "off")
                half_hours[name].append((moment, status))
    slots = []
    for member, name in enumerate(NAMES):
        samples = half_hours[name]
        run_start, run_status = samples[0]
        for moment, status in samples[1:] + [(END, "end")]:
            if status != run_status:
                slots.append({
                    "member": member, "status": run_status,
                    "start": run_start.astimezone(timezone.utc).isoformat().replace("+00:00", "Z"),
                    "end": moment.astimezone(timezone.utc).isoformat().replace("+00:00", "Z"),
                })
                run_start, run_status = moment, status
    return slots


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("pdf", type=Path)
    args = parser.parse_args()
    root = Path(__file__).resolve().parents[1]
    current = Crew(root / "config/crew.json").get()
    rows = parse_pdf(args.pdf)
    payload = validate_crew({
        "members": [{"name": name, "status": "off"} for name in NAMES],
        "rotation_minutes": current["rotation_minutes"],
        "iridium_times": current["iridium_times"],
        "slots": slots_from_rows(rows),
        "demo": False,
    })
    source = root / "config/quarts_sydney_hobart_2026.json"
    source.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    Crew(root / "config/crew.json").set(payload)
    print(f"{len(rows)} heures, {len(payload['slots'])} créneaux datés, "
          f"{START:%d/%m %Hh}–{END:%d/%m %Hh} UTC+11; démo désactivée.")


if __name__ == "__main__":
    main()
