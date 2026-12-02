"""Today's readings: the question (and so the retrieved passage) follows the data."""
import time
import unittest

import pandas as pd

from tests.test_agent import FAKE_ENV  # noqa: F401  (sets test env vars)
from tests.fake_embed import fake_embed
from ui import dashboard_data as dd


def monthly(values, end="2026-10-01"):
    idx = pd.date_range(end=end, periods=len(values), freq="MS")
    return pd.Series(values, index=idx, dtype=float)


def snap(unrate, spread_daily, pce_growth=0.0025, ff=4.0):
    s = dd.Snapshot()
    s.series["UNRATE"] = monthly(unrate)
    pce = [100 * (1 + pce_growth) ** i for i in range(30)]
    s.series["PCEPILFE"] = monthly(pce)
    s.series["FEDFUNDS"] = monthly([ff] * 30)
    s.series["PAYEMS"] = monthly([150000 + 50 * i for i in range(30)])
    s.series["T10Y2Y"] = pd.Series(spread_daily, index=pd.date_range(end="2026-11-27", periods=len(spread_daily)),
                                   dtype=float)
    s.version = time.time()
    return s


class ReadingsTest(unittest.TestCase):
    def q(self, sn, key):
        return next(r for r in dd.readings(sn) if r["key"] == key)

    def test_questions_follow_the_data(self):
        rising = snap([3.5] * 18 + [3.6, 3.7, 3.8, 3.9, 4.0, 4.1, 4.2, 4.3, 4.4, 4.4, 4.5, 4.6], [0.5] * 800)
        falling = snap([5.0] * 18 + [4.9, 4.8, 4.7, 4.6, 4.5, 4.4, 4.3, 4.2, 4.1, 4.0, 3.9, 3.8], [0.5] * 800)
        self.assertIn("rising", self.q(rising, "unrate")["query"].lower())
        self.assertIn("falling", self.q(falling, "unrate")["query"].lower())
        self.assertNotEqual(self.q(rising, "unrate")["query"], self.q(falling, "unrate")["query"])

    def test_yield_curve_states(self):
        base = [3.5] * 30
        inverted = snap(base, [0.4] * 400 + [-0.3] * 400)
        reinverted = snap(base, [-0.5] * 400 + [0.3] * 300)
        normal = snap(base, [0.8] * 800)
        self.assertIn("inverted", self.q(inverted, "spread")["fact"])
        self.assertIn("after an inversion", self.q(reinverted, "spread")["fact"])
        self.assertEqual(self.q(normal, "spread")["fact"], "0.80 pp: not inverted")

    def test_inflation_vs_target(self):
        hot = snap([3.5] * 30, [0.5] * 800, pce_growth=0.004)   # about 4.9% a year
        cool = snap([3.5] * 30, [0.5] * 800, pce_growth=0.0008)  # about 1% a year
        self.assertIn("above the Fed's 2% goal", self.q(hot, "corepce")["fact"])
        self.assertIn("below the Fed's 2% goal", self.q(cool, "corepce")["fact"])

    def test_every_reading_is_cited(self):
        for r in dd.readings(snap([3.5] * 30, [0.5] * 800)):
            self.assertRegex(r["cite"], r"^\[[A-Z0-9]+, ")

    def test_context_retrieves_a_passage_per_reading(self):
        from knowledge.rag import Knowledge
        ctx, err = dd.reading_context(snap([3.5] * 30, [0.5] * 800), Knowledge(embed=fake_embed))
        self.assertIsNone(err)
        self.assertEqual(len(ctx), 5)
        self.assertTrue(all(c["source"].endswith(".md") for c in ctx))

    def test_needs_refresh_after_a_day(self):
        s = dd.Snapshot()
        s.version = time.time() - 2 * 24 * 3600
        self.assertTrue(dd.needs_refresh(s))
        s.version = time.time() - 3600
        self.assertFalse(dd.needs_refresh(s))


if __name__ == "__main__":
    unittest.main()
