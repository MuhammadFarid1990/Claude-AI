"""Run the five fixed questions and write a results table.

    python -m evals.run_evals                          # model from .env (qwen2.5-coder:7b)
    python -m evals.run_evals --model qwen2.5-coder:14b

Records, per question: series chosen, whether they include the expected ones,
whether verification passed (and whether it needed the revision), steps taken,
FRED calls served from cache vs network, and time. The answer cache is always
bypassed so the model actually runs; the FRED cache is kept, which is what the
cache column measures.
"""
from __future__ import annotations

import argparse
import csv
import json
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from agent.runner import run_question  # noqa: E402

HERE = Path(__file__).resolve().parent
QUESTIONS = HERE / "questions.json"
RESULTS_DIR = HERE / "results"

COLUMNS = ["id", "model", "series_chosen", "series_ok", "verified", "revised", "steps",
           "fred_from_cache", "fred_network", "seconds", "error"]


def series_ok(chosen: list[str], expected: list[list[str]]) -> bool:
    """Every group in `expected` must be represented by at least one chosen series."""
    return all(any(s in chosen for s in group) for group in expected)


def run_all(model=None, questions=None, **run_kwargs) -> list[dict]:
    questions = questions or json.loads(QUESTIONS.read_text())
    rows = []
    for q in questions:
        print(f"[{q['id']}] {q['question']}", flush=True)
        try:
            out = run_question(q["question"], model=model, use_cache=False, **run_kwargs)
            chosen = [s["id"] for s in out.series]
            row = {"id": q["id"], "model": out.model, "series_chosen": " ".join(chosen) or "-",
                   "series_ok": series_ok(chosen, q["expected_series"]),
                   "verified": bool(out.verification.get("passed")), "revised": out.revised,
                   "steps": out.n_steps, "fred_from_cache": out.fred_calls.get("cache", 0) +
                   out.fred_calls.get("stale-cache", 0), "fred_network": out.fred_calls.get("network", 0),
                   "seconds": out.elapsed_s, "error": (out.error or "")[:120]}
        except Exception as e:  # keep going: one broken question should not hide the others
            row = {c: "" for c in COLUMNS} | {"id": q["id"], "model": str(model), "series_ok": False,
                                              "verified": False, "error": f"{type(e).__name__}: {e}"[:120]}
        print("   ", {k: row[k] for k in ("series_chosen", "series_ok", "verified", "steps", "error")}, flush=True)
        rows.append(row)
    return rows


def write_results(rows: list[dict], model_name: str, out_dir: Path = RESULTS_DIR) -> Path:
    out_dir.mkdir(parents=True, exist_ok=True)
    stem = f"{time.strftime('%Y%m%d-%H%M%S')}_{model_name.replace(':', '-').replace('/', '-')}"
    with open(out_dir / f"{stem}.csv", "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=COLUMNS)
        w.writeheader()
        w.writerows(rows)
    lines = ["| " + " | ".join(COLUMNS) + " |", "|" + "---|" * len(COLUMNS)]
    lines += ["| " + " | ".join(str(r.get(c, "")) for c in COLUMNS) + " |" for r in rows]
    n = len(rows)
    summary = (f"\n\nSeries correct: {sum(bool(r['series_ok']) for r in rows)}/{n} · "
               f"Verified: {sum(bool(r['verified']) for r in rows)}/{n} · "
               f"Needed revision: {sum(bool(r['revised']) for r in rows)}/{n} · "
               f"FRED calls from cache: {sum(int(r['fred_from_cache'] or 0) for r in rows)}, "
               f"network: {sum(int(r['fred_network'] or 0) for r in rows)}")
    md = out_dir / f"{stem}.md"
    md.write_text(f"# Precedent evals: {model_name}\n\n" + "\n".join(lines) + summary + "\n")
    return md


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--model", default=None, help="Ollama model name, e.g. qwen2.5-coder:7b or qwen2.5-coder:14b")
    a = ap.parse_args()
    import config
    model_name = a.model or config.OLLAMA_MODEL
    rows = run_all(model_name)
    path = write_results(rows, model_name)
    print(path.read_text())
    print(f"Written to {path} (and .csv)")


if __name__ == "__main__":
    main()
