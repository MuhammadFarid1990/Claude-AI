"""End-to-end agent test with a SCRIPTED model (no Ollama) and synthetic FRED data.

Exercises the real CodeAgent, SandboxedExecutor, MCP server over stdio, recall
guard, retry loop, verification failure, one revision, and re-verification.
It does not test whether qwen2.5-coder:7b writes good code; only a live run can.
"""
import os
import tempfile
import unittest
from pathlib import Path

os.environ.setdefault("PRECEDENT_DATA_DIR", tempfile.mkdtemp())
os.environ.setdefault("PRECEDENT_CHART_DIR", tempfile.mkdtemp())
os.environ["FRED_API_KEY"] = "offline-test-not-a-key"

from smolagents.models import ChatMessage, MessageRole, Model  # noqa: E402

from agent import runner  # noqa: E402
from knowledge.rag import Knowledge  # noqa: E402
from tests.fake_embed import fake_embed  # noqa: E402

FAKE_ENV = {"PRECEDENT_FAKE_FRED": "1"}


def block(thought, code):
    return f"Thought: {thought}\n```python\n{code}\n```"


class ScriptedModel(Model):
    def __init__(self, script):
        super().__init__(model_id="scripted-test-model")
        self.script = list(script)
        self.calls = 0

    def generate(self, messages, stop_sequences=None, **kw):
        self.calls += 1
        text = self.script.pop(0) if self.script else block("done", "final_answer('out of script')")
        return ChatMessage(role=MessageRole.ASSISTANT, content=text)


HIKES = '["2004-06-30", "2015-12-16", "2022-03-16"]'

SCRIPT = [
    # 1. tries a data tool before recall -> guard error
    block("search", 'r = search_series("unemployment rate")\nprint(r)'),
    # 2. recall
    block("recall", 'notes = recall("last three hiking cycles")\nprint([n["source"] for n in notes])'),
    # 3. picks a series with too short a history -> clear error
    block("window", f'ew = event_window("UNRATE_SHORT", {HIKES}, months_before=12, months_after=24)'),
    # 4. searches again and picks another series
    block("retry", 'r = search_series("unemployment rate")\nprint([x["id"] for x in r["results"]])'),
    # 5. disallowed import -> clear error
    block("oops", "import os"),
    # 6. correct window, but wrong y label; final answer
    block("chart", f'''import matplotlib.pyplot as plt
info = series_info("UNRATE")
ew = event_window("UNRATE", {HIKES}, months_before=12, months_after=24)
df = load(ew["handle"])
for c in df.columns:
    plt.plot(df.index, df[c], label=c)
plt.ylabel("Rate")
chart = save_chart("Unemployment around first hikes")
a = cite(ew["handle"], 0, "2004-06-30")
b = cite_change(ew["handle"], 0, 24, "2022-03-16")
text = f"Unemployment was {{a}} at the 2004 first hike. In the 2022 cycle it changed {{b}} over 24 months. Uncertain: lags vary."
final_answer({{"answer": text, "chart": chart, "handles": [ew["handle"]]}})'''),
    # 7. revision: relabel
    block("fix label", '''import matplotlib.pyplot as plt
df = load(ew["handle"])
for c in df.columns:
    plt.plot(df.index, df[c], label=c)
plt.ylabel(info["units"])
chart = save_chart("Unemployment around first hikes")
final_answer({"answer": text, "chart": chart, "handles": [ew["handle"]]})'''),
]


class AgentLayerTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.kb = Knowledge(embed=fake_embed)

    def test_full_loop(self):
        out = runner.run_question("How did unemployment respond to the last three rate-hike cycles?",
                                  model=ScriptedModel(SCRIPT), use_cache=False, knowledge=self.kb, mcp_env=FAKE_ENV,
                                  pre_recall=False)
        self.assertIsNone(out.error, out.error)
        errs = [s["error"] or "" for s in out.steps if s["phase"] == "agent"]
        self.assertIn("Call recall(question) first", errs[0])
        self.assertIn("longer history", errs[2])
        self.assertIn("Import of os is not allowed", errs[4])
        first, second = out.verification_history
        self.assertFalse(first["passed"])
        self.assertIn("units", [c["name"] for c in first["checks"] if not c["ok"]])
        self.assertTrue(second["passed"], second)
        self.assertTrue(out.revised)
        self.assertEqual(out.n_steps, 7)
        self.assertEqual(out.series[0]["id"], "UNRATE")
        self.assertIn("[UNRATE, Percent, as of 2004-06-01]", out.answer)
        self.assertTrue(Path(out.chart).exists())
        self.assertIn("fed_hiking_cycles.md", out.recall_sources)
        # second identical question comes from the answer cache, no model calls
        m = ScriptedModel([])
        again = runner.run_question(out.question, model=m, knowledge=self.kb, mcp_env=FAKE_ENV)
        self.assertTrue(again.from_answer_cache)
        self.assertEqual(m.calls, 0)

    def test_pre_recall_puts_notes_in_the_task(self):
        seen = {}

        class Spy(ScriptedModel):
            def generate(self, messages, stop_sequences=None, **kw):
                seen["text"] = " ".join(str(getattr(m, "content", m)) for m in messages)
                return super().generate(messages, stop_sequences, **kw)
        script = [block("go", 'r = search_series("unemployment rate")\nprint(r["count"])')]
        out = runner.run_question("How did unemployment respond to the last three rate-hike cycles?",
                                  model=Spy(script), use_cache=False, knowledge=self.kb, mcp_env=FAKE_ENV)
        self.assertIn("Notes retrieved for this question", seen["text"])
        self.assertIn("fed_hiking_cycles.md", out.recall_sources)
        first = [s for s in out.steps if s["phase"] == "agent"][0]
        self.assertIsNone(first["error"])  # no "call recall first" refusal: the notes were already retrieved

    def test_step_cap(self):
        self.assertEqual(runner.MAX_STEPS, 12)
        looping = [block("loop", "x = 1")] * 20
        m = ScriptedModel(looping)
        out = runner.run_question("What is the unemployment rate now?", model=m, use_cache=False,
                                  knowledge=self.kb, mcp_env=FAKE_ENV)
        self.assertLessEqual(len([s for s in out.steps if s["phase"] == "agent"]), runner.MAX_STEPS + 1)
        self.assertFalse(out.verification.get("passed", False))


if __name__ == "__main__":
    unittest.main()
