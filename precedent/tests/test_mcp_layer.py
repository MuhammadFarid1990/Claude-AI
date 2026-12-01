"""Offline tests for the MCP layer (synthetic data). Run: python -m unittest discover tests"""
import os
import tempfile
import unittest
from pathlib import Path

from mcp_server import fred_client
from mcp_server.fred_client import FredClient, FredKeyMissing, cache_stats
from mcp_server.service import FredTools
from mcp_server.store import HandleStore
from tests import fake_fred


class MCPLayerTest(unittest.TestCase):
    def setUp(self):
        self.db = Path(tempfile.mkdtemp()) / "t.db"
        os.environ["FRED_API_KEY"] = "test-key"
        self.sleeps = []
        self.client = FredClient(self.db, transport=fake_fred.fake_transport, sleep=self.sleeps.append)
        self.tools = FredTools(self.client, HandleStore(self.db))

    def test_summary_has_no_rows(self):
        out = self.tools.get_observations("UNRATE", "1990-01-01", "2020-12-01")
        self.assertEqual(set(out) - {"coverage_problem"}, {"handle", "series_id", "units", "frequency", "rows",
                         "start", "end", "first", "last", "requested", "covers_requested", "source"})
        self.assertLess(len(str(out)), 600)
        df, meta = self.tools.store.get(out["handle"])
        self.assertEqual(len(df), out["rows"])

    def test_cache_second_call(self):
        self.tools.series_info("UNRATE")
        before = len(fake_fred.CALLS)
        FredTools(self.client, HandleStore(self.db)).series_info("UNRATE")
        self.assertEqual(len(fake_fred.CALLS), before)
        self.assertGreaterEqual(cache_stats(self.client.conn)["cache"], 1)

    def test_429_backoff(self):
        fake_fred.FAIL_429_TIMES["n"] = 3
        self.tools.series_info("PAYEMS")
        backoffs = [s for s in self.sleeps if s >= 1.0]
        self.assertEqual(backoffs, [1.0, 2.0, 4.0])

    def test_min_interval(self):
        self.tools.series_info("FEDFUNDS")
        self.tools.series_info("GDPC1")
        self.assertTrue(any(0 < s <= fred_client.MIN_INTERVAL_S for s in self.sleeps))

    def test_stale_cache_when_network_dies(self):
        self.tools.series_info("JTSJOL")
        with self.client.conn:
            self.client.conn.execute("UPDATE fred_cache SET fetched_at = 0")
        def dead(url):
            raise OSError("network down")
        c2 = FredClient(self.db, transport=dead, sleep=lambda s: None)
        r = c2.series("JTSJOL")
        self.assertEqual(r.source, "stale-cache")

    def test_missing_key_exits(self):
        os.environ["FRED_API_KEY"] = ""
        with self.assertRaises(FredKeyMissing) as cm:
            self.tools.series_info("CPILFESL")
        self.assertIn("fredaccount.stlouisfed.org/apikeys", str(cm.exception.code))
        self.assertIsInstance(cm.exception, SystemExit)

    def test_align_mismatch_raises(self):
        with self.assertRaisesRegex(ValueError, "Frequency mismatch"):
            self.tools.align_series(["UNRATE", "GDPC1"], "M")
        out = self.tools.align_series(["UNRATE", "GDPC1"], "Q", "mean")
        self.assertEqual(out["frequency"], "Quarterly")

    def test_event_window_paths(self):
        out = self.tools.event_window("UNRATE", ["2004-06-30", "2015-12-16", "2022-03-16"], 12, 24, True)
        df, _ = self.tools.store.get(out["handle"])
        self.assertEqual(list(df.index[[0, -1]]), [-12, 24])
        for col in df.columns:
            self.assertAlmostEqual(df.loc[0, col], 100.0)
        self.assertTrue(all(p["complete"] for p in out["paths"]))

    def test_event_window_short_history_errors(self):
        with self.assertRaisesRegex(ValueError, "longer history"):
            self.tools.event_window("UNRATE_SHORT", ["2004-06-30"], 12, 24)

    def test_event_window_truncated_tail(self):
        out = self.tools.event_window("UNRATE", ["2026-01-01"], 6, 24)
        p = out["paths"][0]
        self.assertFalse(p["complete"])
        self.assertTrue(p["truncated_by_series_end"])

    def test_coverage_flag(self):
        out = self.tools.get_observations("JTSJOL", "1990-01-01", "2020-01-01")
        self.assertFalse(out["covers_requested"])
        self.assertIn("Search again", out["coverage_problem"])


if __name__ == "__main__":
    unittest.main()
