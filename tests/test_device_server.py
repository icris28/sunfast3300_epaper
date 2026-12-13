import json
import tempfile
import unittest
from pathlib import Path
from urllib.error import HTTPError
from urllib.request import Request, urlopen

from ais_race.device_server import DeviceSnapshotServer, compact_snapshot, load_or_create_token


class DeviceServerTests(unittest.TestCase):
    def test_token_is_persistent(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "device_token.txt"
            first = load_or_create_token(path)
            self.assertEqual(first, load_or_create_token(path))
            self.assertGreaterEqual(len(first), 32)

    def test_only_authorized_snapshot_is_available(self):
        server = DeviceSnapshotServer("a" * 48, port=0, host="127.0.0.1")
        server.update({
            "schema": 1, "timestamp": 400,
            "own": {"name": "NOUS"},
            "targets": [{"mmsi": 227000101, "history":
                         [[0, 1.0], [100, .9], [110, .8], [115, .7], [400, .4]]}],
        })
        server.start()
        base = f"http://127.0.0.1:{server.httpd.server_address[1]}"
        try:
            with self.assertRaises(HTTPError) as denied:
                urlopen(base + "/snapshot")
            self.assertEqual(denied.exception.code, 401)
            request = Request(base + "/snapshot",
                              headers={"Authorization": "Bearer " + "a" * 48})
            result = json.load(urlopen(request))
            self.assertEqual(result["targets"][0]["history"],
                             [[100, .9], [115, .7], [400, .4]])
            with self.assertRaises(HTTPError) as missing:
                urlopen(Request(base + "/watchlist",
                                headers={"Authorization": "Bearer " + "a" * 48}))
            self.assertEqual(missing.exception.code, 404)
        finally:
            server.close()


if __name__ == "__main__":
    unittest.main()
