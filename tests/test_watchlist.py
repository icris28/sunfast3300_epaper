import json
import tempfile
import unittest
from pathlib import Path
from urllib.error import HTTPError
from urllib.request import Request, urlopen

from ais_race.app import ingest_watched
from ais_race.core import RaceEngine
from ais_race.server import SnapshotServer
from ais_race.simulator import FleetSimulator
from ais_race.watchlist import DEFAULT_BOAT_MMSI, Watchlist


class WatchlistTests(unittest.TestCase):
    def test_boat_defaults_and_saved_override(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "watchlist.json"
            watchlist = Watchlist(path, DEFAULT_BOAT_MMSI)
            self.assertEqual(watchlist.get(), DEFAULT_BOAT_MMSI)
            watchlist.set(["003000001"])
            self.assertEqual(Watchlist(path, DEFAULT_BOAT_MMSI).get(), ["003000001"])

    def test_saved_selection_controls_snapshots_and_survives_restart(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "watchlist.json"
            watchlist = Watchlist(path)
            sim, engine = FleetSimulator(), RaceEngine()
            own, targets = sim.observations()
            self.assertEqual(ingest_watched(engine, own, targets, watchlist)["targets"], [])

            server = SnapshotServer(port=0, watchlist=watchlist)
            server.update(engine.snapshot(set()), [{"mmsi": str(t.mmsi), "name": t.name} for t in targets])
            server.start()
            base = f"http://127.0.0.1:{server.httpd.server_address[1]}"
            try:
                discovered = json.load(urlopen(base + "/watchlist"))
                self.assertEqual(len(discovered["detected"]), 6)
                selected = targets[1].mmsi
                request = Request(base + "/watchlist",
                                  data=json.dumps({"mmsi": [str(selected)]}).encode(),
                                  headers={"Content-Type": "application/json"}, method="POST")
                self.assertEqual(json.load(urlopen(request))["mmsi"], [str(selected)])
                own, targets = sim.step()
                server.update(ingest_watched(engine, own, targets, watchlist))
                displayed = json.load(urlopen(base + "/snapshot"))["targets"]
                self.assertEqual([row["mmsi"] for row in displayed], [selected])
                self.assertEqual(Watchlist(path).get(), [str(selected)])

                bad = Request(base + "/watchlist",
                              data=b'{"mmsi":["12"]}',
                              headers={"Content-Type": "application/json"}, method="POST")
                with self.assertRaises(HTTPError) as response:
                    urlopen(bad)
                self.assertEqual(response.exception.code, 400)
                self.assertEqual(watchlist.get(), [str(selected)])
            finally:
                server.close()

    def test_removed_mmsi_is_hidden_immediately(self):
        with tempfile.TemporaryDirectory() as folder:
            watchlist = Watchlist(Path(folder) / "watchlist.json")
            watchlist.set(["227000101"])
            server = SnapshotServer(port=0, watchlist=watchlist)
            server.update({"own": {}, "targets": [{"mmsi": 227000101}]})
            server.start()
            base = f"http://127.0.0.1:{server.httpd.server_address[1]}"
            try:
                request = Request(base + "/watchlist", data=b'{"mmsi":[]}',
                                  headers={"Content-Type": "application/json"}, method="POST")
                urlopen(request).close()
                self.assertEqual(json.load(urlopen(base + "/snapshot"))["targets"], [])
            finally:
                server.close()

    def test_leading_zero_mmsi_keeps_all_nine_digits(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "watchlist.json"
            Watchlist(path).set(["003000001"])
            self.assertEqual(Watchlist(path).get(), ["003000001"])

    def test_removing_target_discards_its_history(self):
        with tempfile.TemporaryDirectory() as folder:
            watchlist = Watchlist(Path(folder) / "watchlist.json")
            sim, engine = FleetSimulator(), RaceEngine()
            watched = "227000101"
            watchlist.set([watched])
            for _ in range(3):
                own, targets = sim.step()
                ingest_watched(engine, own, targets, watchlist)
            self.assertEqual(len(engine.gaps[int(watched)]), 3)
            watchlist.set([])
            own, targets = sim.step()
            ingest_watched(engine, own, targets, watchlist)
            self.assertNotIn(int(watched), engine.gaps)
            watchlist.set([watched])
            own, targets = sim.step()
            ingest_watched(engine, own, targets, watchlist)
            self.assertEqual(len(engine.gaps[int(watched)]), 1)


if __name__ == "__main__":
    unittest.main()
