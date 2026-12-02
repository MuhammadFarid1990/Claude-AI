"""Economic Lens: local snapshot, ranges, charts and the RAG bundle. No MCP, no network at render."""
import os
import unittest
from pathlib import Path

from tests.test_agent import FAKE_ENV  # noqa: F401  (sets test env vars)
from tests import fake_fred
from tests.fake_embed import fake_embed
from mcp_server.fred_client import FredClient
from passive.collect import collect_once
from ui import dashboard_data as dd


class DashboardTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        os.environ["FRED_API_KEY"] = "test"
        collect_once(FredClient(transport=fake_fred.fake_transport, sleep=lambda s: None), dd.SERIES)
        cls.snap = dd.snapshot()

    def test_snapshot_is_local(self):
        before = len(fake_fred.CALLS)
        snap = dd.snapshot()
        self.assertEqual(len(fake_fred.CALLS), before)  # reading the snapshot makes no FRED calls
        self.assertEqual(set(snap.series), set(dd.SERIES))
        self.assertEqual(snap.missing, [])

    def test_every_range(self):
        for rng in dd.RANGES:
            kpis = dd.range_kpis(self.snap, rng)
            self.assertEqual([k.key for k in kpis], ["unrate", "payems", "corepce", "fedfunds", "spread"], rng)
            for k in kpis:
                self.assertRegex(k.cite, r"^\[[A-Z0-9]+, [^,\]]+, (as of \d{4}-\d{2}-\d{2}|\d{4}-\d{2}-\d{2} to "
                                         r"\d{4}-\d{2}-\d{2})\]$")
        self.assertIn("vs prior release", dd.range_kpis(self.snap, "1D")[0].delta)  # monthly series, 1-day range
        self.assertIn("vs 1 year ago", dd.range_kpis(self.snap, "1Y")[0].delta)

    def test_charts_for_short_and_long_ranges(self):
        bundle = dd.rag_bundle(self._kb())
        for rng in ("1W", "5Y", "20Y"):
            paths, notes = dd.range_charts(self.snap, rng, bundle["history"])
            self.assertEqual(set(paths), {"labor", "inflation", "payrolls", "curve"})
            self.assertTrue(all(Path(p).exists() for p in paths.values()))
        self.assertIn("labor", dd.range_charts(self.snap, "1W", bundle["history"])[1])

    def test_cards_follow_the_range(self):
        short = {k.key: k for k in dd.range_kpis(self.snap, "1Y")}
        long_ = {k.key: k for k in dd.range_kpis(self.snap, "20Y")}
        u1, u20 = short["unrate"], long_["unrate"]
        self.assertEqual(u1.value, u20.value)            # the latest value does not depend on the range
        self.assertNotEqual(u1.spark, u20.spark)         # the trend line does
        self.assertNotEqual((u1.lo, u1.hi), (u20.lo, u20.hi))
        self.assertEqual(u1.span, "1 year")
        self.assertEqual(dd.range_kpis(self.snap, "1W")[0].span, "last 6 releases")  # monthly data, 1-week range
        self.assertLessEqual(len(u20.spark), 61)

    def _kb(self):
        from knowledge.rag import Knowledge
        return Knowledge(embed=fake_embed)

    def test_rag_bundle(self):
        b = dd.rag_bundle(self._kb())
        self.assertIsNone(b["error"])
        self.assertIn(("2007-12-01", "2009-06-01"), b["history"]["recessions"])
        self.assertIn(("2022-03-16", "2023-07-26", "2022-2023"), b["history"]["hikes"])
        self.assertFalse(any(a == "2007-09-18" for a, _, _ in b["history"]["hikes"]))  # a cut, not a hike
        self.assertEqual(b["kb"]["passages"], b["kb"]["indexed"])

    def test_rag_offline_falls_back_to_notes(self):
        from knowledge.rag import Knowledge

        def dead(texts):
            raise RuntimeError("Ollama down")
        import tempfile
        b = dd.rag_bundle(Knowledge(Path(tempfile.mkdtemp()) / "k.db", embed=dead))
        self.assertIsNotNone(b["error"])
        self.assertEqual(b["history"]["via"], "notes")
        self.assertTrue(b["history"]["hikes"])

    def test_parse_history(self):
        h = dd.parse_history([{"source": "x.md", "text": "- Great Recession: peak December 2007, trough June 2009."},
                              {"source": "c.md", "text": "# Federal Reserve cutting cycles\n- 2007-2008 cycle: start "
                                                         "2007-09-18, end 2008-12-16."}])
        self.assertEqual(h["recessions"], [("2007-12-01", "2009-06-01")])
        self.assertEqual(h["hikes"], [])


if __name__ == "__main__":
    unittest.main()
