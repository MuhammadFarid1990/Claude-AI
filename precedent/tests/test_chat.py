"""Chat: a follow-up turn sees earlier answers and reuses their data handles."""
import unittest

from tests.test_agent import FAKE_ENV, SCRIPT, ScriptedModel, block  # sets test env vars
from agent import runner
from knowledge.rag import Knowledge
from tests.fake_embed import fake_embed


class SpyModel(ScriptedModel):
    def generate(self, messages, stop_sequences=None, **kw):
        self.seen = " ".join(str(getattr(m, "content", m)) for m in messages)
        return super().generate(messages, stop_sequences, **kw)


class ChatTest(unittest.TestCase):
    def test_follow_up_reuses_handle_without_refetching(self):
        kb = Knowledge(embed=fake_embed)
        first = runner.run_question("How did unemployment respond to the last three rate-hike cycles?",
                                    model=ScriptedModel(SCRIPT), use_cache=False, knowledge=kb,
                                    mcp_env=FAKE_ENV, require_chart=False, pre_recall=False)
        self.assertTrue(first.verification["passed"])
        self.assertEqual(len(first.handles), 1)
        h = first.handles[0]["handle"]
        self.assertNotIn("rows", first.handles[0]["description"])

        no_chart = f'a = cite("{h}", 0, "2015-12-16")\nfinal_answer({{"answer": f"At t=0 it was {{a}}.", ' \
                   f'"chart": None, "handles": ["{h}"]}})'
        with_chart = (f'import matplotlib.pyplot as plt\ndf = load("{h}")\nplt.plot(df.index, df["2015-12-16"], '
                      f'label="2015 cycle")\nplt.ylabel("Percent")\nc = save_chart("2015 cycle")\n'
                      f'a = cite("{h}", 0, "2015-12-16")\n'
                      f'final_answer({{"answer": f"At t=0 it was {{a}}.", "chart": c, "handles": ["{h}"]}})')
        follow = SpyModel([block("reuse", no_chart), block("add the chart", with_chart)])
        history = [{"question": first.question, "answer": first.answer, "handles": first.handles}]
        out = runner.run_question("What value did it have at t=0 for the middle column?", model=follow,
                                  use_cache=False, knowledge=kb, mcp_env=FAKE_ENV, history=history,
                                  require_chart=False)
        self.assertIn("Conversation so far", follow.seen)
        self.assertIn(h, follow.seen)
        first_check, second_check = out.verification_history
        self.assertFalse(first_check["passed"])  # used data but showed no chart
        self.assertTrue(second_check["passed"], second_check)
        self.assertEqual(out.n_steps, 2)
        self.assertIn("as of 2015-12-01", out.answer)
        self.assertTrue(out.chart and out.charts[0] == out.chart)

    def test_chart_still_required_on_analyze(self):
        kb = Knowledge(embed=fake_embed)
        m = ScriptedModel([block("text only", 'final_answer({"answer": "No data needed.", "chart": None, '
                                              '"handles": []})')] * 3)
        out = runner.run_question("What does UNRATE measure?", model=m, use_cache=False, knowledge=kb,
                                  mcp_env=FAKE_ENV)
        self.assertFalse(out.verification["passed"])
        chat = runner.run_question("What does UNRATE measure?",
                                   model=ScriptedModel([block("text only", 'final_answer({"answer": "It measures '
                                                              'the share of the labor force without a job.", '
                                                              '"chart": None, "handles": []})')]),
                                   use_cache=False, knowledge=kb, mcp_env=FAKE_ENV, require_chart=False)
        self.assertTrue(chat.verification["passed"], chat.verification)


if __name__ == "__main__":
    unittest.main()
