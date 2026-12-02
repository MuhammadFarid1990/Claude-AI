"""Ask Prism quick path: RAG picks series and dates, MCP pulls data, cards are cited. No reasoning model."""
import unittest
from pathlib import Path

from tests.test_agent import FAKE_ENV  # sets test env vars
from agent.prism_quick import ask
from knowledge.rag import Knowledge, glossary_entries
from tests.fake_embed import fake_embed
import config


class PrismQuickTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.kb = Knowledge(embed=fake_embed)

    def test_glossary_index(self):
        ids = [e["id"] for e in glossary_entries(config.CORPUS_DIR / "series_glossary.md")]
        self.assertIn("UNRATE", ids)
        self.assertIn("DFEDTARL", ids)  # "DFEDTARU and DFEDTARL:" splits into two
        self.assertTrue(self.kb.find_series("unemployment rate", k=3))

    def test_hiking_cycles_event_mode(self):
        r = ask("How did unemployment respond to the last three rate-hike cycles?", knowledge=self.kb, mcp_env=FAKE_ENV)
        self.assertIsNone(r.error, r.error)
        self.assertEqual(r.mode, "event")
        self.assertEqual(r.events, ["2004-06-30", "2015-12-16", "2022-03-16"])
        self.assertEqual(r.series[0]["id"], "UNRATE")
        self.assertEqual(len(r.kpis), 3)
        self.assertTrue(Path(r.charts[0]).exists())
        self.assertTrue(any("ContextFabric event_window" in t for t in r.trace))

    def test_core_inflation_window_and_yoy(self):
        r = ask("What has core inflation done over the past two years?", knowledge=self.kb, mcp_env=FAKE_ENV)
        self.assertIsNone(r.error, r.error)
        self.assertEqual(r.window, "past 2 years")
        self.assertEqual({s["id"] for s in r.series}, {"PCEPILFE", "CPILFESL"})
        self.assertTrue(all(s["units"] == "Percent change from year ago" for s in r.series))

    def test_policy_real_rate(self):
        r = ask("Is policy restrictive right now?", knowledge=self.kb, mcp_env=FAKE_ENV)
        self.assertIn("Real policy rate (approx.)", [k.label for k in r.kpis])

    def test_recession_event_dates(self):
        r = ask("How did payrolls behave around the last two recessions?", knowledge=self.kb, mcp_env=FAKE_ENV)
        self.assertEqual(r.events, ["2007-12-01", "2020-02-01"])

    def test_fast(self):
        r = ask("What has the unemployment rate done over the past 5 years?", knowledge=self.kb, mcp_env=FAKE_ENV)
        self.assertLess(r.timings["total_s"], 10)


if __name__ == "__main__":
    unittest.main()
