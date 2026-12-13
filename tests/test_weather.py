import unittest
from datetime import datetime, timedelta, timezone

from ais_race.weather import next_releases


class WeatherScheduleTests(unittest.TestCase):
    def test_next_release_uses_publication_times_not_run_times(self):
        now = datetime(2026, 9, 26, 2, 0, tzinfo=timezone.utc)
        result = {item["model"]: item for item in next_releases(now)}
        self.assertEqual(result["ECMWF IFS"]["cycle_utc"], "00Z")
        self.assertEqual(result["ECMWF IFS"]["estimated_utc"], "2026-09-26T07:34:00Z")
        self.assertEqual(result["GFS"]["estimated_utc"], "2026-09-26T03:40:00Z")
        self.assertEqual(result["AIFS"]["estimated_utc"], "2026-09-26T05:45:00Z")

    def test_18z_release_crosses_midnight(self):
        now = datetime(2026, 9, 26, 23, 0, tzinfo=timezone.utc)
        result = {item["model"]: item for item in next_releases(now)}
        self.assertEqual(result["ECMWF IFS"]["cycle_utc"], "18Z")
        self.assertEqual(result["ECMWF IFS"]["estimated_utc"], "2026-09-27T00:27:00Z")
        self.assertEqual(result["GFS"]["cycle_utc"], "00Z")
        self.assertEqual(result["GFS"]["estimated_utc"], "2026-09-27T03:40:00Z")
        self.assertEqual(result["AIFS"]["estimated_utc"], "2026-09-27T00:27:00Z")

    def test_release_rolls_forward_after_deadline(self):
        now = datetime(2026, 9, 27, 0, 28, tzinfo=timezone.utc)
        result = {item["model"]: item for item in next_releases(now)}
        self.assertEqual(result["ECMWF IFS"]["cycle_utc"], "00Z")
        self.assertEqual(result["ECMWF IFS"]["estimated_utc"], "2026-09-27T07:34:00Z")

    def test_local_timezone_does_not_shift_utc_deadlines(self):
        local = datetime(2026, 9, 26, 13, 0, tzinfo=timezone(timedelta(hours=11)))
        result = {item["model"]: item for item in next_releases(local)}
        self.assertEqual(result["GFS"]["estimated_utc"], "2026-09-26T03:40:00Z")


if __name__ == "__main__":
    unittest.main()
