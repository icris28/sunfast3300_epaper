import json
import tempfile
import unittest
from pathlib import Path

from ais_race.crew import Crew, validate_crew


class CrewTests(unittest.TestCase):
    def test_default_roster_and_iridium_times(self):
        with tempfile.TemporaryDirectory() as directory:
            crew = Crew(Path(directory) / "crew.json")
            config = crew.get()
            self.assertEqual([m["name"] for m in config["members"]],
                             ["Noa", "Charlotte", "David", "Mathieu", "Christophe"])
            self.assertEqual(config["iridium_times"], ["06:35", "18:35"])
            self.assertFalse(config["demo"])
            config["members"][0]["status"] = "active"
            crew.set(config)
            self.assertEqual(Crew(Path(directory) / "crew.json").get()["members"][0]["status"], "active")

    def test_dated_slots_are_saved_and_overlaps_rejected(self):
        with tempfile.TemporaryDirectory() as directory:
            crew = Crew(Path(directory) / "crew.json")
            config = crew.get()
            config["slots"] = [
                {"member": 0, "status": "active", "start": "2026-11-04T18:00:00Z",
                 "end": "2026-11-04T20:00:00Z"},
                {"member": 0, "status": "standby", "start": "2026-11-04T20:00:00Z",
                 "end": "2026-11-04T21:00:00Z"},
            ]
            crew.set(config)
            self.assertEqual(len(Crew(Path(directory) / "crew.json").get()["slots"]), 2)
            config["slots"][1]["start"] = "2026-11-04T19:59:00Z"
            with self.assertRaises(ValueError):
                validate_crew(config)

    def test_invalid_schedule_rejected(self):
        with tempfile.TemporaryDirectory() as directory:
            config = Crew(Path(directory) / "crew.json").get()
            config["iridium_times"] = ["25:00"]
            with self.assertRaises(ValueError):
                validate_crew(config)
            config["iridium_times"] = ["06:35"]
            config["members"] = config["members"][:4]
            with self.assertRaises(ValueError):
                validate_crew(config)


if __name__ == "__main__":
    unittest.main()
