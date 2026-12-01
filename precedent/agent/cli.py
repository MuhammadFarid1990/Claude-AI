"""Ask Precedent a question from the terminal.

    python -m agent.cli "How did unemployment respond to the last three rate-hike cycles?"
    python -m agent.cli --model qwen2.5-coder:14b --no-cache "Is policy restrictive right now?"
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from agent.runner import run_question  # noqa: E402


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("question")
    ap.add_argument("--model", default=None, help="Ollama model name (default: OLLAMA_MODEL from .env)")
    ap.add_argument("--no-cache", action="store_true")
    ap.add_argument("--steps", action="store_true", help="print every agent step")
    a = ap.parse_args()
    out = run_question(a.question, model=a.model, use_cache=not a.no_cache)
    if out.error:
        sys.exit(out.error)
    if a.steps:
        for s in out.steps:
            print(json.dumps(s, indent=2, default=str))
    print(f"\n{out.answer}\n")
    print("Chart:", out.chart)
    for s in out.series:
        print(f"  {s['id']}: {s['title']} ({s['units']}, {s['frequency']})")
    print("Verification:", "PASSED" if out.verification.get("passed") else "FAILED")
    for c in out.verification.get("checks", []):
        print(f"  [{'ok' if c['ok'] else 'FAIL'}] {c['name']}: {c['detail']}")
    print(f"Steps: {out.n_steps}  revised: {out.revised}  FRED calls: {out.fred_calls}  "
          f"answer cache: {out.from_answer_cache}  {out.elapsed_s}s")


if __name__ == "__main__":
    main()
