"""The eval script runs all questions, survives failures, and writes the table."""
import tempfile
import unittest
from pathlib import Path

from tests.test_agent import FAKE_ENV, ScriptedModel  # noqa: F401  (sets test env vars)
from evals.run_evals import run_all, series_ok, write_results
from knowledge.rag import Knowledge
from tests.fake_embed import fake_embed


class EvalTest(unittest.TestCase):
    def test_series_ok(self):
        self.assertTrue(series_ok(["DFF", "PCEPILFE"], [["FEDFUNDS", "DFF"], ["PCEPILFE"]]))
        self.assertFalse(series_ok(["DFF"], [["FEDFUNDS", "DFF"], ["PCEPILFE"]]))

    def test_run_and_write(self):
        qs = [{"id": "a", "question": "What is the unemployment rate now?", "expected_series": [["UNRATE"]]}]
        rows = run_all(ScriptedModel([]), qs, knowledge=Knowledge(embed=fake_embed), mcp_env=FAKE_ENV)
        self.assertEqual(rows[0]["verified"], False)
        md = write_results(rows, "scripted", Path(tempfile.mkdtemp()))
        self.assertIn("| a | scripted-test-model |", md.read_text())
        self.assertTrue(md.with_suffix(".csv").exists())


if __name__ == "__main__":
    unittest.main()
