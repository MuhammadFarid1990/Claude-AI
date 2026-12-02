"""Dashboard data: KPIs computed from FRED via MCP, every KPI cited, charts rendered."""
import unittest
from pathlib import Path

from tests.test_agent import FAKE_ENV  # sets test env vars
from ui import dashboard_data as dd


class DashboardTest(unittest.TestCase):
    def test_load(self):
        d = dd.load(FAKE_ENV)
        self.assertIsNone(d.error, d.notes)
        self.assertEqual([k.key for k in d.kpis], ["unrate", "payems", "corepce", "fedfunds", "spread"])
        for k in d.kpis:
            self.assertRegex(k.cite, r"^\[[A-Z0-9]+, [^,\]]+, (as of \d{4}-\d{2}-\d{2}|\d{4}-\d{2}-\d{2} to \d{4}-\d{2}-\d{2})\]$")
            self.assertIn(k.tone, ("good", "bad", "neutral"))
        self.assertEqual(set(d.charts), {"labor", "inflation", "payrolls", "curve"})
        self.assertTrue(all(Path(p).exists() for p in d.charts.values()))

    def test_rag_layer_on_dashboard(self):
        from knowledge.rag import Knowledge
        from tests.fake_embed import fake_embed
        d = dd.load(FAKE_ENV, knowledge=Knowledge(embed=fake_embed))
        self.assertIsNone(d.rag_error)
        self.assertIn(("2007-12-01", "2009-06-01"), d.history["recessions"])
        self.assertIn(("2022-03-16", "2023-07-26", "2022-2023"), d.history["hikes"])
        self.assertFalse(any(a == "2007-09-18" for a, _, _ in d.history["hikes"]))  # a cutting cycle, not a hike
        self.assertEqual([c["key"] for c in d.context], ["unrate", "payems", "corepce", "fedfunds", "spread"])
        self.assertTrue(all(c["source"].endswith(".md") and c["snippet"] for c in d.context))
        self.assertEqual(d.kb["passages"], d.kb["indexed"])

    def test_parse_history(self):
        h = dd.parse_history([{"source": "x.md", "text": "- Great Recession: peak December 2007, trough June 2009."},
                              {"source": "c.md", "text": "# Federal Reserve cutting cycles\n- 2007-2008 cycle: start "
                                                         "2007-09-18, end 2008-12-16."}])
        self.assertEqual(h["recessions"], [("2007-12-01", "2009-06-01")])
        self.assertEqual(h["hikes"], [])

    def test_tone(self):
        self.assertEqual(dd._tone(0.2, "bad"), "bad")
        self.assertEqual(dd._tone(-0.2, "bad"), "good")
        self.assertEqual(dd._tone(5, "neutral"), "neutral")


if __name__ == "__main__":
    unittest.main()
