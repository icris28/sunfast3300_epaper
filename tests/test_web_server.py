import json
import unittest
from urllib.error import HTTPError
from urllib.request import Request, urlopen

from ais_race.server import SnapshotServer
from ais_race.core import RaceEngine
from ais_race.simulator import FleetSimulator


class WebServerTests(unittest.TestCase):
    def setUp(self):
        self.server = SnapshotServer(port=0)
        engine, sim = RaceEngine(), FleetSimulator()
        engine.ingest(*sim.observations())
        self.server.update(engine.snapshot())
        self.server.start()
        self.url = f"http://127.0.0.1:{self.server.httpd.server_port}"

    def tearDown(self):
        self.server.close()

    def test_boat_display_and_optional_lab_assets(self):
        with urlopen(self.url + "/?test=1") as r:
            self.assertIn(b'id="screen"', r.read())
        with urlopen(self.url + "/lab/") as r:
            self.assertIn(b'data-source="server"', r.read())
        for name, mime in (("core.js", "text/javascript"), ("epaper.js", "text/javascript"),
                           ("renderer.js", "text/javascript"), ("app.js", "text/javascript"), ("style.css", "text/css")):
            with urlopen(self.url + "/lab/" + name) as r:
                self.assertIn(mime, r.headers["Content-Type"])
                self.assertGreater(len(r.read()), 100)

    def test_snapshot_and_asset_allowlist(self):
        with urlopen(self.url + "/snapshot") as r:
            self.assertEqual(len(json.load(r)["targets"]), 6)
        for path in ("/../core.py", "/core.py", "/unknown", "/static/../core.py"):
            with self.assertRaises(HTTPError) as error:
                urlopen(self.url + path)
            self.assertEqual(error.exception.code, 404)

    def test_source_switch_requires_boolean_and_does_not_change_watchlist(self):
        state = {"test": False}
        def switch(enabled):
            state["test"] = enabled
            return enabled
        server = SnapshotServer(port=0, mode_get=lambda: state["test"], mode_set=switch)
        server.start()
        url = f"http://127.0.0.1:{server.httpd.server_port}"
        try:
            self.assertEqual(json.load(urlopen(url + "/mode")), {"test": False})
            request = Request(url + "/mode", data=b'{"test":true}',
                              headers={"Content-Type": "application/json"}, method="POST")
            self.assertEqual(json.load(urlopen(request)), {"test": True})
            self.assertEqual(json.load(urlopen(url + "/mode")), {"test": True})
            invalid = Request(url + "/mode", data=b'{"test":"yes"}',
                              headers={"Content-Type": "application/json"}, method="POST")
            with self.assertRaises(HTTPError) as error:
                urlopen(invalid)
            self.assertEqual(error.exception.code, 400)
            self.assertTrue(state["test"])
        finally:
            server.close()
