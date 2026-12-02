"""The verifier must reject uncited numbers, wrong numbers, bad labels, gaps and long answers."""
import os
import tempfile
import unittest
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402

from agent.tools import Cite, CiteChange, RunContext  # noqa: E402
from agent.verify import Verifier  # noqa: E402
from mcp_server.fred_client import FredClient  # noqa: E402
from mcp_server.service import FredTools  # noqa: E402
from mcp_server.store import HandleStore  # noqa: E402
from tests import fake_fred  # noqa: E402


class VerifyTest(unittest.TestCase):
    def setUp(self):
        os.environ["FRED_API_KEY"] = "test"
        db = Path(tempfile.mkdtemp()) / "v.db"
        self.store = HandleStore(db)
        self.tools = FredTools(FredClient(db, transport=fake_fred.fake_transport, sleep=lambda s: None), self.store)
        self.v = Verifier(self.tools.series_info, self.tools.get_observations, self.store)
        self.ctx = RunContext("How did unemployment respond to the last three rate-hike cycles?")
        self.ew = self.tools.event_window("UNRATE", ["2004-06-30", "2022-03-16"], 12, 24, False)
        self.ctx.handles.append(self.ew)
        self.cite = Cite(self.ctx, self.store)
        self.change = CiteChange(self.ctx, self.store)
        self.chart = str(Path(tempfile.mkdtemp()) / "c.png")

    def _chart(self, ylabel):
        plt.plot([1, 2], [1, 2]); plt.ylabel(ylabel); plt.savefig(self.chart); plt.close()
        self.ctx.charts.append({"path": self.chart, "ylabels": [ylabel], "title": ""})

    def _final(self, text):
        return {"answer": text, "chart": self.chart, "handles": [self.ew["handle"]]}

    def test_good_answer_passes(self):
        self._chart("Percent")
        a = self.cite(self.ew["handle"], 0, "2004-06-30")
        b = self.change(self.ew["handle"], 0, 24, "2022-03-16")
        r = self.v.verify(self._final(f"In 2004 unemployment was {a}. Over 24 months of the 2022 cycle it moved {b}. "
                                      f"Three cycles is a small sample."), self.ctx)
        self.assertTrue(r.passed, r.feedback())

    def test_invented_number_fails(self):
        self._chart("Percent")
        r = self.v.verify(self._final("Unemployment rose 1.7 points after hikes."), self.ctx)
        self.assertIn("numbers", [c.name for c in r.failures()])

    def test_wrong_cited_value_fails(self):
        self._chart("Percent")
        r = self.v.verify(self._final("It was 99.9 [UNRATE, Percent, as of 2004-06-01]."), self.ctx)
        self.assertIn("numbers", [c.name for c in r.failures()])

    def test_wrong_label_fails(self):
        self._chart("Rate")
        a = self.cite(self.ew["handle"], 0, "2004-06-30")
        r = self.v.verify(self._final(f"It was {a}."), self.ctx)
        self.assertEqual([c.name for c in r.failures()], ["units"])

    def test_long_answer_fails(self):
        self._chart("Percent")
        r = self.v.verify(self._final("word " * 205), self.ctx)
        self.assertIn("length", [c.name for c in r.failures()])

    def test_truncated_window_needs_acknowledgement(self):
        ew = self.tools.event_window("UNRATE", ["2026-01-01"], 6, 24, False)
        self.ctx.handles.append(ew)
        self._chart("Percent")
        a = self.cite(ew["handle"], 0, "2026-01-01")
        final = {"answer": f"It was {a}.", "chart": self.chart, "handles": [ew["handle"]]}
        self.assertIn("coverage", [c.name for c in self.v.verify(final, self.ctx).failures()])
        final["answer"] = f"It was {a}; this episode is ongoing."
        self.assertTrue(self.v.verify(final, self.ctx).passed)

    def test_indexed_citation(self):
        ew = self.tools.event_window("UNRATE", ["2004-06-30"], 12, 24, True)
        self.ctx.handles.append(ew)
        self._chart("Index (t=0 = 100)")
        a = self.cite(ew["handle"], 12, "2004-06-30")
        final = {"answer": f"Indexed, it was {a}.", "chart": self.chart, "handles": [ew["handle"]]}
        self.assertTrue(self.v.verify(final, self.ctx).passed, self.v.verify(final, self.ctx).feedback())

    def test_hallucination_attempts_are_caught(self):
        self._chart("Percent")
        real = self.cite(self.ew["handle"], 0, "2004-06-30")           # e.g. "7.1 [UNRATE, Percent, as of 2004-06-01]"
        value = real.split(" [")[0]
        attempts = {
            "right value, wrong date": f"It was {value} [UNRATE, Percent, as of 2004-07-01].",
            "series that does not exist": f"It was {value} [MADEUP1, Percent, as of 2004-06-01].",
            "wrong percent change": "Prices rose 9.9 [UNRATE, percent change, 2004-06-01 to 2005-06-01].",
            "uncited percentage": f"It was {real}. Inflation hit 4.5% that year.",
            "uncited number with units": f"It was {real}. Payrolls grew by 250,000.",
        }
        for name, text in attempts.items():
            r = self.v.verify(self._final(text), self.ctx)
            self.assertIn("numbers", [c.name for c in r.failures()], name)

    def test_plain_string_fails(self):
        self.assertFalse(self.v.verify("just text", self.ctx).passed)


if __name__ == "__main__":
    unittest.main()
