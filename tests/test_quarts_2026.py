"""Check the published Sydney-Hobart watch plan across every half-hour."""
from collections import Counter
from datetime import datetime, timedelta, timezone
import json
from pathlib import Path
import unittest

from ais_race.crew import validate_crew
from ais_race.device_server import compact_snapshot

PLAN = Path(__file__).resolve().parents[1] / "config/quarts_sydney_hobart_2026.json"
ZONE = timezone(timedelta(hours=11))
START = datetime(2026, 12, 26, 16, tzinfo=ZONE)


class PublishedWatchTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.plan = validate_crew(json.loads(PLAN.read_text(encoding="utf-8")))

    def status_at(self, member: int, when: datetime) -> str:
        instant = when.astimezone(timezone.utc).isoformat().replace("+00:00", "Z")
        found = [slot["status"] for slot in self.plan["slots"]
                 if slot["member"] == member and slot["start"] <= instant < slot["end"]]
        self.assertEqual(len(found), 1, (member, when))
        return found[0]

    def test_five_crew_are_covered_for_all_240_half_hours(self):
        self.assertEqual(len(self.plan["slots"]), 483)
        self.assertFalse(self.plan["demo"])
        for i in range(240):
            states = Counter(self.status_at(member, START + timedelta(minutes=30*i))
                             for member in range(5))
            self.assertEqual(states, {"active": 2, "standby": 1, "off": 2})

    def test_day_boundaries_and_standby_changes(self):
        expected = [
            (datetime(2026, 12, 26, 16, tzinfo=ZONE), {1, 2}, 3),
            (datetime(2026, 12, 26, 16, 30, tzinfo=ZONE), {1, 2}, 4),
            (datetime(2026, 12, 27, 0, tzinfo=ZONE), {0, 3}, 4),
            (datetime(2026, 12, 31, 15, 30, tzinfo=ZONE), {1, 3}, 2),
        ]
        for when, active, standby in expected:
            with self.subTest(when=when):
                self.assertEqual({m for m in range(5) if self.status_at(m, when) == "active"}, active)
                self.assertEqual(self.status_at(standby, when), "standby")

    def test_usb_frame_contains_only_visible_watch_window(self):
        local = datetime(2026, 12, 28, 6, 40, tzinfo=ZONE)
        frame = compact_snapshot({"timestamp": 0, "targets": [], "crew": self.plan},
                                 local.astimezone(timezone.utc))
        self.assertLess(len(frame["crew"]["slots"]), 80)
        self.assertEqual({slot["member"] for slot in frame["crew"]["slots"]}, set(range(5)))
        self.assertLess(len(json.dumps(frame).encode("utf-8")), 65536)
        early = compact_snapshot({"timestamp": 0, "targets": [], "crew": self.plan},
                                 datetime(2026, 12, 13, tzinfo=timezone.utc))
        self.assertEqual(early["crew"]["slots"], [])
        self.assertEqual(len(self.plan["slots"]), 483)  # Filtering did not mutate the saved plan.


if __name__ == "__main__":
    unittest.main()
