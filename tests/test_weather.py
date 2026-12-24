from copy import deepcopy
from datetime import datetime, timedelta, timezone
from pathlib import Path
import tempfile
import unittest

from weather import LOCATIONS, FIELDS, normalize, refresh, TZ


def fixture(location, coords, now):
    # Synthetic data used only to exercise schema validation; never published.
    start = now.astimezone(TZ).date()
    return {"timezone":"Europe/Brussels", "latitude":coords[0], "longitude":coords[1],
            "daily_units":{"time":"iso8601", **{k:v[0] for k,v in FIELDS.items()}},
            "daily":{"time":[(start+timedelta(days=i)).isoformat() for i in range(14)],
                     "temperature_2m_min":[-1]*14,"temperature_2m_max":[8]*14,
                     "precipitation_sum":[3]*14,"wind_gusts_10m_max":[31]*14}}


class WeatherTests(unittest.TestCase):
    def setUp(self):
        self.now = datetime(2026,12,24,23,30,tzinfo=timezone.utc)
        self.key = "ghent"
        self.payload = fixture(self.key, LOCATIONS[self.key], self.now)

    def test_timezone_and_full_grid(self):
        r = normalize(self.payload,self.key,self.now)
        self.assertEqual(len(r),14)
        self.assertEqual(r[0]["date"],"2026-12-25")
        self.assertEqual(r[0]["retrieved_utc"],"2026-12-24T23:30:00Z")

    def test_bad_upstream_values(self):
        for mutate in [lambda p:p["daily"]["temperature_2m_min"].__setitem__(0,100),
                       lambda p:p["daily"]["temperature_2m_max"].__setitem__(0,None),
                       lambda p:p["daily"]["precipitation_sum"].__setitem__(0,-1),
                       lambda p:p["daily"]["time"].__setitem__(1,p["daily"]["time"][0]),
                       lambda p:p["daily_units"].__setitem__("wind_gusts_10m_max","mph"),
                       lambda p:p.__setitem__("latitude",0),
                       lambda p:p["daily"]["wind_gusts_10m_max"].pop()]:
            p=deepcopy(self.payload); mutate(p)
            with self.assertRaises((ValueError,KeyError)): normalize(p,self.key,self.now)

    def test_atomic_all_locations(self):
        with tempfile.TemporaryDirectory() as d:
            output=Path(d)/"weather.csv"
            output.write_text("previous valid snapshot")
            def fail(key,coords):
                if key=="turnhout": raise RuntimeError("Unavailable")
                return fixture(key,coords,self.now)
            with self.assertRaises(RuntimeError): refresh(output,fail,self.now)
            self.assertEqual(output.read_text(),"previous valid snapshot")
            self.assertEqual(len(refresh(output,lambda k,c:fixture(k,c,self.now),self.now)),42)
            self.assertEqual(len(output.read_text().splitlines()),43)


if __name__ == "__main__":
    unittest.main()
