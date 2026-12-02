"""When FRED publishes new data, every number moves to it (no stale caches)."""
import json
import os
import tempfile
import time
import unittest

from tests.test_agent import FAKE_ENV  # noqa: F401  (sets test env vars)
from agent import runner
from mcp_server.fred_client import FredClient
from passive.collect import collect_once
from ui import dashboard_data as dd
from world import catalog, views


class UpdatesTest(unittest.TestCase):
    def test_new_release_reaches_every_number(self):
        extra = os.path.join(tempfile.mkdtemp(), "extra.json")
        os.environ["PRECEDENT_FAKE_FRED_EXTRA"] = extra
        os.environ["PRECEDENT_FAKE_FRED"] = "1"  # the refresh path (collector) uses the offline FRED too
        env = {"PRECEDENT_FAKE_FRED": "1", "PRECEDENT_FAKE_FRED_EXTRA": extra}
        try:
            collect_once(FredClient(), dd.SERIES)
            jpn = catalog.countries()["JPN"]
            catalog.load(jpn, env)
            s1 = dd.snapshot()
            k1 = {k.key: k for k in dd.range_kpis(s1, "1Y")}
            runner.store_answer(runner.RunOutput(question="q", model="m", task="q", answer="x",
                                                 series=[{"id": "UNRATE", "title": "", "units": "", "frequency": ""}]))
            self.assertIsNotNone(runner.cached_answer("q", "m"))
            time.sleep(1.1)
            json.dump({"UNRATE": [["2026-11-01", 6.4]], "T10Y2Y": [["2026-12-01", -0.41]],
                       "LRHUTTTTJPM156S": [["2026-10-01", 4.9]]}, open(extra, "w"))
            dd.refresh_snapshot()
            catalog.refresh(jpn)
            s2 = dd.snapshot()
            k2 = {k.key: k for k in dd.range_kpis(s2, "1Y")}
            self.assertGreater(s2.version, s1.version)
            self.assertEqual(k2["unrate"].value, "6.4")
            self.assertIn("2026-11-01", k2["unrate"].cite)
            self.assertNotEqual((k1["unrate"].ring, k1["unrate"].hi), (k2["unrate"].ring, k2["unrate"].hi))
            self.assertIn("inverted", next(r for r in dd.readings(s2) if r["key"] == "spread")["fact"])
            self.assertEqual({k.key: k for k in views.kpis(catalog.load(jpn, env), "1Y")}["unemp"].value, "4.9")
            self.assertIsNone(runner.cached_answer("q", "m"))  # answer made on old data is not reused
        finally:
            os.environ.pop("PRECEDENT_FAKE_FRED_EXTRA", None)
            os.environ.pop("PRECEDENT_FAKE_FRED", None)


if __name__ == "__main__":
    unittest.main()
