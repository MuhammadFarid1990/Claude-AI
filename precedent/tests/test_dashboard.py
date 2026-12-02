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

    def test_tone(self):
        self.assertEqual(dd._tone(0.2, "bad"), "bad")
        self.assertEqual(dd._tone(-0.2, "bad"), "good")
        self.assertEqual(dd._tone(5, "neutral"), "neutral")


if __name__ == "__main__":
    unittest.main()
