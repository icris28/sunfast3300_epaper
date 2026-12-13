"""Indicative UTC publication times for the next weather-model files."""

from __future__ import annotations

from datetime import datetime, time, timedelta, timezone

# UTC times. IFS open data follows the end of the ECMWF dissemination window.
# AIFS is released as produced; these are the first scheduled transfer times.
# GFS uses the rounded 30-day average start of NOAA's first 12-hour products.
# These are estimates, never proof that a GRIB file is already downloadable.
ECMWF_SCHEDULE = "https://confluence.ecmwf.int/spaces/DAC/pages/272310483/Dissemination%2Bschedule"
ECMWF_OPEN_DATA = "https://www.ecmwf.int/en/forecasts/datasets/open-data"
NOAA_STATUS = "https://www.nco.ncep.noaa.gov/pmb/nwprod/prodstat/"

# (cycle UTC, publication hour UTC, minute UTC, day offset after cycle date)
MODELS = (
    ("ECMWF IFS", ((0, 7, 34, 0), (6, 12, 27, 0), (12, 19, 34, 0), (18, 0, 27, 1)),
     ECMWF_OPEN_DATA),
    ("GFS", ((0, 3, 40, 0), (6, 9, 38, 0), (12, 15, 39, 0), (18, 21, 41, 0)),
     NOAA_STATUS),
    ("AIFS", ((0, 5, 45, 0), (6, 12, 27, 0), (12, 17, 45, 0), (18, 0, 27, 1)),
     ECMWF_SCHEDULE),
)


def next_releases(now: datetime | None = None) -> list[dict]:
    """Return the next estimated file time for each model, with UTC ISO dates."""
    now = now or datetime.now(timezone.utc)
    if now.tzinfo is None or now.utcoffset() is None:
        raise ValueError("now must be timezone-aware")
    now = now.astimezone(timezone.utc)
    releases = []
    for model, slots, source in MODELS:
        candidates = []
        for offset in (-1, 0, 1):
            cycle_date = now.date() + timedelta(days=offset)
            for cycle, hour, minute, day_offset in slots:
                due_date = cycle_date + timedelta(days=day_offset)
                due = datetime.combine(due_date, time(hour, minute), tzinfo=timezone.utc)
                if due >= now:
                    candidates.append((due, cycle))
        due, cycle = min(candidates)
        releases.append({
            "model": model,
            "cycle_utc": f"{cycle:02d}Z",
            "estimated_utc": due.isoformat().replace("+00:00", "Z"),
            "source": source,
        })
    return releases
