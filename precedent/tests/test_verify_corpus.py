"""The knowledge-note fact-checker: catches wrong dates and metadata (FRED itself is the reference)."""
import unittest

import pandas as pd

from knowledge.verify_corpus import (check_cycles, check_glossary_entry, check_recessions, recession_blocks,
                                     target_changes)


def target():
    days = pd.date_range("2015-01-01", "2019-12-31", freq="D")
    s = pd.Series(0.25, index=days)
    for d, v in [("2015-12-17", 0.5), ("2016-12-15", 0.75), ("2017-03-16", 1.0), ("2018-12-20", 2.5),
                 ("2019-08-01", 2.25)]:
        s[s.index >= d] = v
    return s


class VerifyCorpusTest(unittest.TestCase):
    def test_cycles(self):
        ups, downs = target_changes(target())
        good = "- 2015-2018 cycle: start 2015-12-16, end 2018-12-19. Raised.\n"
        res = check_cycles(good, ups, downs, "hike", target())
        self.assertTrue(all(r[0] == "ok" for r in res), res)  # decision dates, effective the next day
        wrong = "- 2015-2018 cycle: start 2015-11-10, end 2018-12-19.\n"
        self.assertEqual(check_cycles(wrong, ups, downs, "hike", target())[0][0], "WRONG")
        counted = "- 2015-2018 cycle: start 2015-12-16, end 2018-12-19, in 9 increases.\n"
        self.assertIn("WRONG", [r[0] for r in check_cycles(counted, ups, downs, "hike", target())])  # only 4 here
        cut = "- cut on 2019-07-31 and nothing else\n"
        self.assertEqual(check_cycles(cut, ups, downs, "cut", target())[0][0], "ok")
        approx = "- 1988-1989 cycle: roughly March 1988 to May 1989.\n"
        self.assertEqual(check_cycles(approx, ups, downs, "hike", target())[0][0], "skipped")
        notes = "- 2015-2018 cycle: start 2015-12-16, end 2018-12-19.\n## Notes\n- DFEDTAR ends 2008-12-15.\n"
        self.assertEqual(len(check_cycles(notes, ups, downs, "hike", target())), 2)

    def test_recessions(self):
        idx = pd.date_range("2006-01-01", "2021-12-01", freq="MS")
        usrec = pd.Series(0, index=idx)
        usrec[(idx >= "2008-01-01") & (idx <= "2009-06-01")] = 1
        usrec[(idx >= "2020-03-01") & (idx <= "2020-04-01")] = 1
        blocks = recession_blocks(usrec)
        self.assertEqual(blocks, [("2007-12", "2009-06"), ("2020-02", "2020-04")])
        ok = "- Great Recession: peak December 2007, trough June 2009.\n- 2020: peak February 2020, trough April 2020."
        self.assertTrue(all(r[0] == "ok" for r in check_recessions(ok, blocks, "2006-01")))
        bad = "- Great Recession: peak November 2007, trough June 2009.\n- 2020: peak February 2020, trough April 2020."
        self.assertEqual(check_recessions(bad, blocks, "2006-01")[0][0], "WRONG")
        missing = "- Great Recession: peak December 2007, trough June 2009."
        self.assertEqual(check_recessions(missing, blocks, "2006-01")[-1][0], "WRONG")  # the 2020 one is absent

    def test_glossary(self):
        info = {"units": "Percent", "frequency": "Monthly", "frequency_short": "M", "observation_start": "1948-01-01"}
        self.assertEqual(check_glossary_entry("UNRATE: unemployment. Percent, monthly, SA, from 1948.", info)[0], "ok")
        self.assertEqual(check_glossary_entry("UNRATE: unemployment. Percent, monthly, from 1950.", info)[0], "WRONG")
        self.assertEqual(check_glossary_entry("UNRATE: unemployment. Percent, quarterly.", info)[0], "WRONG")
        self.assertEqual(check_glossary_entry("X: thing", None)[0], "WRONG")


if __name__ == "__main__":
    unittest.main()
