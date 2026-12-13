import unittest
from ais_race.nmea import NMEAFeed


def sentence(body):
    checksum = 0
    for char in body:
        checksum ^= ord(char)
    return f"!{body}*{checksum:02X}"


def ais_position(mmsi=123456789):
    bits = ["0"] * 168
    def put(at, width, value):
        bits[at:at+width] = f"{value & ((1 << width)-1):0{width}b}"
    put(0, 6, 1); put(8, 30, mmsi); put(50, 10, 89)
    put(61, 28, round(-4 * 600000)); put(89, 27, round(47 * 600000)); put(116, 12, 2157)
    return "".join(chr(int("".join(bits[i:i+6]), 2) + (48 if int("".join(bits[i:i+6]), 2) < 40 else 56))
                   for i in range(0, 168, 6))


class NMEATests(unittest.TestCase):
    def test_gps_and_ais_position_with_checksum(self):
        feed = NMEAFeed()
        feed.ingest("$GPRMC,123519,A,4807.038,N,01131.000,E,022.4,084.4,230394,003.1,W*6A", 1000)
        feed.ingest(sentence("AIVDM,1,1,,A," + ais_position() + ",0"), 1000)
        own, targets = feed.current(1001)
        self.assertAlmostEqual(own.lat, 48.1173, places=4)
        self.assertAlmostEqual(own.lon, 11.5166667, places=4)
        self.assertEqual(targets[0].mmsi, 123456789)
        self.assertAlmostEqual(targets[0].lat, 47)
        self.assertAlmostEqual(targets[0].lon, -4)
        self.assertAlmostEqual(targets[0].sog, 8.9)
        self.assertAlmostEqual(targets[0].cog, 215.7)
        self.assertIsNone(feed.current(1011)[0])
        self.assertEqual(feed.current(1181)[1], [])

    def test_bad_checksum_and_multipart(self):
        feed = NMEAFeed()
        payload = ais_position()
        feed.ingest("!AIVDM,1,1,,A," + payload + ",0*00", 1000)
        self.assertEqual(feed.current(1000)[1], [])
        feed.ingest(sentence("AIVDM,2,1,4,A," + payload[:14] + ",0"), 1000)
        feed.ingest(sentence("AIVDM,2,2,4,A," + payload[14:] + ",0"), 1001)
        self.assertEqual(len(feed.current(1001)[1]), 1)


if __name__ == "__main__":
    unittest.main()
