"""/chart: parse the request, pull through MCP, plot, cite the latest values."""
import unittest
from pathlib import Path

from tests.test_agent import FAKE_ENV  # sets test env vars
from agent.quick import parse, quick_chart


class QuickChartTest(unittest.TestCase):
    def test_parse(self):
        self.assertEqual(parse("/chart UNRATE, PAYEMS since 2007 to 2012"),
                         (["UNRATE", "PAYEMS"], "2007-01-01", "2012-01-01"))
        self.assertEqual(parse("/chart core cpi less food and energy from 2019-06"),
                         (["core cpi less food and energy"], "2019-06-01", None))
        self.assertEqual(parse("/chart UNRATE vs FEDFUNDS")[0], ["UNRATE", "FEDFUNDS"])

    def test_same_units_one_panel_and_search(self):
        out = quick_chart("/chart UNRATE, federal funds since 2000", mcp_env=FAKE_ENV)
        self.assertIsNone(out.error, out.notes)
        self.assertEqual([s["id"] for s in out.series], ["UNRATE", "FEDFUNDS"])
        self.assertTrue(Path(out.charts[0]).exists())
        self.assertIn("[UNRATE, Percent, as of 2026-10-01]", out.latest[0])
        self.assertLessEqual(len(out.table), 12)

    def test_yoy_inflation(self):
        out = quick_chart("/chart CPILFESL, PCEPILFE yoy since 2019", mcp_env=FAKE_ENV)
        self.assertIsNone(out.error, out.notes)
        self.assertTrue(out.yoy)
        self.assertEqual(out.table.index.min().year >= 2019, True)
        self.assertIn("[CPILFESL, percent change, 2025-10-01 to 2026-10-01]", out.latest[0])

    def test_unknown_series_reported(self):
        out = quick_chart("/chart NOSUCHSERIES", mcp_env=FAKE_ENV)
        self.assertIsNotNone(out.error)


if __name__ == "__main__":
    unittest.main()
