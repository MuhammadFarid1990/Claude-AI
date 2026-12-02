"""Analysis engine on synthetic data with known answers."""
import unittest

import numpy as np
import pandas as pd

from analysis import engine as E

IDX = pd.date_range("1980-01-01", "2026-10-01", freq="MS")


def series(values, idx=IDX):
    return pd.Series(values, index=idx[:len(values)], dtype=float)


class EngineTest(unittest.TestCase):
    def test_precedent_finds_the_exact_twin(self):
        rng = np.random.default_rng(1)
        a = pd.Series(rng.normal(0, 1, len(IDX)).cumsum(), index=IDX)
        b = pd.Series(rng.normal(0, 1, len(IDX)).cumsum(), index=IDX)
        twin = pd.Timestamp("1995-06-01")
        a.iloc[-1], b.iloc[-1] = a[twin], b[twin]          # today looks exactly like June 1995
        out = pd.Series(np.arange(len(IDX), dtype=float), index=IDX)   # rises by 1 a month
        usrec = pd.Series(0, index=IDX)
        usrec[(IDX >= "1996-03-01") & (IDX <= "1996-08-01")] = 1
        r = E.precedent_finder({"a": a, "b": b}, {"o": out}, usrec, k=3)
        self.assertEqual(r.analogs[0].date, twin)
        self.assertAlmostEqual(r.analogs[0].similarity, 1.0)
        self.assertEqual(r.analogs[0].outcomes[12]["o"], 12.0)
        self.assertTrue(r.analogs[0].recession_within[12])
        self.assertFalse(r.analogs[0].recession_within[6])
        gaps = [abs((x.date - y.date).days) for x in r.analogs for y in r.analogs if x is not y]
        self.assertTrue(all(g >= 18 * 28 for g in gaps))     # analogs are spread out
        self.assertTrue(all(a_.date <= r.today - pd.DateOffset(months=24) for a_ in r.analogs))

    def test_cycle_paths_and_stats(self):
        s = series(np.r_[np.full(300, 5.0), np.linspace(5, 7, 60), np.full(200, 7.0)])
        df = E.cycle_paths(s, ["2005-01-15"], 12, 36)
        self.assertEqual(df.index.min(), -12)
        st = E.cycle_stats(df)
        self.assertAlmostEqual(st.loc["2005-01-15", "at t=0"], 5.0)
        self.assertGreater(st.loc["2005-01-15", "change by +24"], 0)

    def test_sahm_rule(self):
        u = series(np.r_[np.full(100, 4.0), np.full(20, 5.0)])
        s = E.sahm_rule(u)
        self.assertLess(s[IDX[90]], 0.5)          # before the jump
        self.assertGreaterEqual(s.max(), 0.5)
        self.assertEqual(len(E.first_crossings(s, 0.5)), 1)

    def test_inversions_and_recessions(self):
        sp = series(np.r_[np.full(50, 1.0), np.full(10, -0.5), np.full(40, 0.8)])
        sp_daily = sp.resample("D").ffill()
        spells = E.inversion_spells(sp_daily)
        self.assertEqual(len(spells), 1)
        self.assertEqual(spells[0]["months"], 10)
        usrec = series(np.r_[np.zeros(70), np.ones(8), np.zeros(30)])
        rec = E.recessions_from_usrec(usrec)
        self.assertEqual(len(rec), 1)
        tr = E.track_record([spells[0]["start"]], rec)
        self.assertEqual(tr[0]["lead (months)"], 20)

    def test_lead_lag_finds_the_lag(self):
        rng = np.random.default_rng(3)
        x = pd.Series(rng.normal(0, 1, len(IDX)).cumsum(), index=IDX)
        y = x.shift(6)
        r = E.lead_lag(x, y, max_lag=24, transform="change12")
        self.assertEqual(r.best_lag, 6)
        self.assertGreater(r.best_corr, 0.99)

    def test_real_rate_and_momentum(self):
        p = series(np.full(60, 5.0))
        cpi = series(100 * 1.02 ** (np.arange(60) / 12))
        rr = E.real_rate(p, cpi)
        self.assertAlmostEqual(rr.iloc[-1], 3.0, places=1)
        pm = E.payroll_momentum(series(np.arange(60) * 100.0))
        self.assertAlmostEqual(pm["3m avg"].iloc[-1], 100.0)


if __name__ == "__main__":
    unittest.main()
