"""Prove every point of the project brief, live, and write a report with the evidence.

    python -m evals.prove              # full proof: real FRED + local Ollama (about 30-40 minutes on a laptop CPU)
    python -m evals.prove --docker     # also build the Docker image (needs Docker Desktop)

Requirements checked (from the brief):
  R1  Answers "How did unemployment respond to the last three rate-hike cycles?": finds the right FRED series,
      pulls it, analyses it in code, produces a chart and a short explanation.
  R2  Tools: FRED series search, data fetch and Python execution are all used.
  R3  Loop: when a series has the wrong frequency or date range, the agent searches again and picks another.
  R4  Check: units and dates are verified before answering (and a wrong label or date is rejected).
  R5  Data: FRED API (St. Louis Fed) with a free API key.
  R6  Model runs locally through Ollama: no hosted API, no API cost.
  R7  Stack: smolagents (code-writing agent), pandas (time series), Streamlit (question box, chart, FRED series
      used), Docker (packaging).
The report goes to evals/results/proof_<time>.md, with the chart and the agent's full step trace.
"""
from __future__ import annotations

import argparse
import importlib.metadata as md
import json
import re
import shutil
import subprocess
import sys
import time
import urllib.request
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import config  # noqa: E402

MAIN_Q = "How did unemployment respond to the last three rate-hike cycles?"
LOOP_Q = "How did the U-6 unemployment rate behave around the 1990 recession?"
DATA_TOOLS = {"get_observations", "event_window", "align_series"}
RETRY_WORDS = re.compile(r"starts \d{4}|longer history|does not cover|covers_requested\": false|Frequency mismatch|"
                         r"coverage_problem|search again|before requested", re.I)
RESULTS = Path(__file__).resolve().parent / "results"
RUNS_FILE = RESULTS / "proof_runs.json"


def save_run(kind: str, out):
    from dataclasses import asdict
    RESULTS.mkdir(parents=True, exist_ok=True)
    data = json.loads(RUNS_FILE.read_text()) if RUNS_FILE.exists() else {}
    data[kind] = {"saved": time.time(), "run": asdict(out)}
    RUNS_FILE.write_text(json.dumps(data, default=str))


def previous_run(kind: str, question: str, model: str, max_age_s: float = 3 * 24 * 3600):
    """A finished run to reuse: from proof_runs.json, else the newest answer of this question in the answer cache."""
    import sqlite3

    from agent.runner import RunOutput
    if RUNS_FILE.exists():
        rec = json.loads(RUNS_FILE.read_text()).get(kind)
        if rec and time.time() - rec["saved"] < max_age_s and rec["run"].get("model") == model:
            return RunOutput(**rec["run"]), rec["saved"]
    try:
        with sqlite3.connect(config.DB_PATH, timeout=10) as c:
            row = c.execute("SELECT created, result FROM answers WHERE question=? AND model=? ORDER BY created DESC "
                            "LIMIT 1", (question, model)).fetchone()
    except sqlite3.Error:
        row = None
    if row and time.time() - row[0] < max_age_s:
        return RunOutput(**json.loads(row[1])), row[0]
    return None, None


class Proof:
    def __init__(self):
        self.rows: list[tuple[str, str, str, str]] = []   # id, status, claim, evidence
        self.sections: list[str] = []

    def add(self, rid, ok, claim, evidence):
        status = "PROVEN" if ok is True else "NOT PROVEN" if ok is False else str(ok)
        self.rows.append((rid, status, claim, evidence))
        print(f"[{status:>10}] {rid} {claim} | {evidence[:150]}", flush=True)

    def section(self, title, body):
        self.sections.append(f"## {title}\n\n{body}\n")


def calls(out) -> list[dict]:
    return [dict(t, step=s["step"], phase=s["phase"]) for s in out.steps if s.get("phase") in ("agent", "revision")
            for t in s.get("tool_calls", [])]


def trace_md(out) -> str:
    lines = []
    for s in out.steps:
        if s["phase"] == "check":
            rep = s["report"]
            lines.append(f"- **check {s['step']}**: {'passed' if rep['passed'] else 'failed'} — "
                         + "; ".join(f"{c['name']}: {'ok' if c['ok'] else 'FAIL'}" for c in rep["checks"]))
            continue
        tools = ", ".join(f"`{t['tool']}`{'' if t['ok'] else ' (error)'}" for t in s.get("tool_calls", [])) or "code only"
        err = f" — error: {s['error'][:160]}" if s.get("error") else ""
        lines.append(f"- **{s['phase']} step {s['step']}** ({s.get('seconds', 0)} s): {tools}{err}")
    return "\n".join(lines)


# ---------------- R5, R6, R7 (environment) ----------------
def prove_environment(p: Proof, mcp_env=None):
    from agent import mcp_conn
    from mcp_server.fred_client import BASE_URL
    key = config.fred_api_key()
    p.add("R5", bool(key), "FRED API key is configured", "FRED_API_KEY set in .env (value not shown)" if key else "missing")
    try:
        info = mcp_conn.call("series_info", mcp_env, series_id="UNRATE")
        p.add("R5", True, "FRED API (St. Louis Fed) answers through ContextFabric",
              f"{BASE_URL} → UNRATE: '{info['title']}', {info['units']}, {info['frequency']}, "
              f"{info['observation_start']}..{info['observation_end']}")
    except Exception as e:
        p.add("R5", False, "FRED API answers", str(e)[:200])
    base = config.OLLAMA_BASE_URL
    local = re.search(r"//(localhost|127\.0\.0\.1|host\.docker\.internal)(:|/|$)", base) is not None
    try:
        with urllib.request.urlopen(f"{base}/api/tags", timeout=5) as r:
            names = [m["name"] for m in json.loads(r.read()).get("models", [])]
    except Exception as e:
        names, err = [], str(e)
    have = {m: any(n == m or n.startswith(m + ":") for n in names) for m in (config.OLLAMA_MODEL, config.OLLAMA_EMBED_MODEL)}
    p.add("R6", local and all(have.values()), "Model and embeddings run locally through Ollama",
          f"OLLAMA_BASE_URL={base} (local: {local}); installed: {', '.join(names) or 'none'}")
    hosted = [k for k in ("OPENAI_API_KEY", "ANTHROPIC_API_KEY", "HF_TOKEN", "GROQ_API_KEY")
              if __import__("os").getenv(k)]
    p.add("R6", not hosted, "No hosted-model API keys are used (no API cost)",
          "none set" if not hosted else f"set but unused: {hosted}")
    vers = {}
    for pkg in ("smolagents", "pandas", "streamlit", "mcp", "matplotlib"):
        try:
            vers[pkg] = md.version(pkg)
        except md.PackageNotFoundError:
            vers[pkg] = None
    p.add("R7", all(vers.values()), "Stack installed", ", ".join(f"{k} {v}" for k, v in vers.items()))


# ---------------- R1, R2, R4 (main question) ----------------
def get_run(p: Proof, kind, question, model, reuse, mcp_env=None, knowledge=None):
    from agent.runner import run_question
    if reuse:
        out, when = previous_run(kind, question, model if isinstance(model, str) else getattr(model, "model_id", ""))
        if out is not None:
            p.section(f"Note on the {kind} run", f"Reused the run finished at {time.strftime('%Y-%m-%d %H:%M', time.localtime(when))}.")
            print(f"  reusing the {kind} run from {time.strftime('%Y-%m-%d %H:%M', time.localtime(when))}", flush=True)
            return out
        print(f"  no earlier {kind} run found; running it now", flush=True)
    t0 = time.time()

    def progress(st):
        if st.get("phase") == "check":
            print(f"    check: {'passed' if st['report']['passed'] else 'failed'}", flush=True)
            return
        tools = ", ".join(t["tool"] for t in st.get("tool_calls", [])) or "code"
        print(f"    step {st['step']} done after {(time.time() - t0) / 60:.1f} min: {tools}"
              + (" (error, the agent will react)" if st.get("error") else ""), flush=True)
    out = run_question(question, model=model, use_cache=False, mcp_env=mcp_env, knowledge=knowledge,
                       on_step=progress)
    if not out.error:
        save_run(kind, out)
    return out


def prove_main(p: Proof, model, mcp_env=None, knowledge=None, reuse=False):
    out = get_run(p, "main", MAIN_Q, model, reuse, mcp_env, knowledge)
    if out.error:
        p.add("R1", False, "Main question answered", out.error)
        return out
    cs = calls(out)
    tools_ok = {t["tool"] for t in cs if t["ok"]}
    ids = [s["id"] for s in out.series]
    words = len(re.sub(r"\[[^\]]*\]", "", out.answer).split())
    chart_ok = bool(out.chart and Path(out.chart).exists())
    p.add("R1", "UNRATE" in ids, "Finds the right FRED series", f"series used: {', '.join(ids) or 'none'}")
    p.add("R1", bool(tools_ok & DATA_TOOLS), "Pulls the data", f"data tools that succeeded: {sorted(tools_ok & DATA_TOOLS)}")
    code_steps = [s for s in out.steps if s.get("code")]
    p.add("R1", bool(code_steps), "Analyses it in code (the model wrote and ran Python)",
          f"{len(code_steps)} steps of generated code; executed in the SandboxedExecutor")
    p.add("R1", chart_ok, "Produces a chart", out.chart or "no chart")
    p.add("R1", 0 < words < 200, "Short explanation", f"{words} words")
    p.add("R2", "search_series" in tools_ok, "Tool used: FRED series search",
          f"search_series calls: {sum(t['tool'] == 'search_series' for t in cs)}")
    p.add("R2", bool(tools_ok & DATA_TOOLS), "Tool used: data fetch", f"{sorted(tools_ok & DATA_TOOLS)}")
    p.add("R2", bool(code_steps), "Tool used: Python execution", f"{len(code_steps)} code steps run in the sandbox")
    v = out.verification or {}
    checks = {c["name"]: c for c in v.get("checks", [])}
    p.add("R4", checks.get("units", {}).get("ok", False), "Units verified before answering",
          checks.get("units", {}).get("detail", "no units check"))
    p.add("R4", checks.get("coverage", {}).get("ok", False), "Dates verified before answering",
          checks.get("coverage", {}).get("detail", "no coverage check"))
    p.add("R4", checks.get("numbers", {}).get("ok", False), "Every number traced to a FRED observation",
          checks.get("numbers", {}).get("detail", ""))
    RESULTS.mkdir(parents=True, exist_ok=True)
    chart_copy = ""
    if chart_ok:
        chart_copy = RESULTS / f"proof_chart_{time.strftime('%Y%m%d-%H%M%S')}.png"
        shutil.copy(out.chart, chart_copy)
    p.section("R1–R2: the main question, live",
              f"**Question:** {MAIN_Q}\n\n**Answer ({words} words):**\n\n> {out.answer}\n\n"
              f"**Series:** " + "; ".join(f"`{s['id']}` {s['title']} ({s['units']}, {s['frequency']})" for s in out.series)
              + f"\n\n**Verification:** {'PASSED' if v.get('passed') else 'FAILED'} · steps {out.n_steps} · revised "
              f"{out.revised} · {out.elapsed_s} s · model `{out.model}`\n\n"
              + (f"![chart]({chart_copy.name})\n\n" if chart_copy else "")
              + "**Agent trace:**\n\n" + trace_md(out))
    return out


# ---------------- R3 (loop) ----------------
def find_retry(out) -> tuple[bool, str]:
    cs = calls(out)
    for i, t in enumerate(cs):
        failed = (not t["ok"] and t["tool"] in DATA_TOOLS | {"series_info"} and RETRY_WORDS.search(str(t["info"]))) or \
                 (t["ok"] and t["tool"] in DATA_TOOLS and "covers_requested\": false" in str(t["info"]).lower())
        if not failed:
            continue
        bad = t["args"].get("series_id") or t["args"].get("series_ids")
        for u in cs[i + 1:]:
            if u["ok"] and u["tool"] in DATA_TOOLS and (u["args"].get("series_id") or u["args"].get("series_ids")) != bad:
                searched = any(w["tool"] == "search_series" for w in cs[i + 1:cs.index(u)])
                return True, (f"step {t['step']}: {t['tool']}({bad}) → \"{str(t['info'])[:140]}\" · then "
                              f"{'search_series, then ' if searched else ''}step {u['step']}: {u['tool']}"
                              f"({u['args'].get('series_id') or u['args'].get('series_ids')}) succeeded")
    return False, "no failed data call followed by a different series in this run"


def prove_loop(p: Proof, model, mcp_env=None, knowledge=None, reuse=False):
    out = get_run(p, "loop", LOOP_Q, model, reuse, mcp_env, knowledge)
    if out.error:
        p.add("R3", False, "Loop question answered", out.error)
        return out
    ok, ev = find_retry(out)
    p.add("R3", ok, "Loop: wrong date range → searches again → another series", ev)
    p.section("R3: the retry loop, live", f"**Question:** {LOOP_Q} (FRED's U6RATE starts in 1994, so it cannot cover "
              f"1990)\n\n**Result:** {'retry observed' if ok else 'retry NOT observed'} — {ev}\n\n"
              f"**Answer:** {out.answer or out.error}\n\n**Agent trace:**\n\n" + trace_md(out))
    return out


# ---------------- R4 (negative test on real data) ----------------
def prove_check_rejects(p: Proof, mcp_env=None):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    from agent import mcp_conn
    from agent.tools import Cite, RunContext
    from agent.verify import Verifier
    from mcp_server.store import HandleStore
    store = HandleStore()
    call = lambda name, **kw: mcp_conn.call(name, mcp_env, **kw)  # noqa: E731
    ew = call("event_window", series_id="UNRATE", event_dates=["2004-06-30", "2015-12-16", "2022-03-16"],
              months_before=12, months_after=36, index_to_zero=False)
    ctx = RunContext(MAIN_Q)
    ctx.handles.append(ew)
    v = Verifier(lambda sid: call("series_info", series_id=sid),
                 lambda sid, s, e: call("get_observations", series_id=sid, start=s, end=e), store)
    good = Cite(ctx, store)(ew["handle"], 0, "2004-06-30")
    value = good.split(" [")[0]
    chart = str(RESULTS / "proof_check_chart.png")
    RESULTS.mkdir(parents=True, exist_ok=True)

    def make(label):
        plt.plot([0, 1], [0, 1]); plt.ylabel(label); plt.savefig(chart); plt.close()
        ctx.charts[:] = [{"path": chart, "ylabels": [label], "title": ""}]

    def verdict(text):
        r = v.verify({"answer": text, "chart": chart, "handles": [ew["handle"]]}, ctx)
        return r.passed, "; ".join(f"{c.name}: {c.detail}" for c in r.failures())[:200]

    make("Percent")
    ok_good, _ = verdict(f"Unemployment was {good} at the 2004 first hike.")
    make("Rate")
    ok_label, why_label = verdict(f"Unemployment was {good} at the 2004 first hike.")
    make("Percent")
    ok_date, why_date = verdict(f"Unemployment was {value} [UNRATE, Percent, as of 2004-09-01] at the first hike.")
    ok_made, why_made = verdict(f"Unemployment was {good}. It peaked at 7.9% later.")
    p.add("R4", ok_good, "A correct answer on real FRED data passes the check", good)
    p.add("R4", not ok_label, "A chart labelled in the wrong units is rejected", why_label)
    p.add("R4", not ok_date, "A number cited with the wrong date is rejected", why_date)
    p.add("R4", not ok_made, "An invented number is rejected", why_made)


# ---------------- R7 (Streamlit, Docker) ----------------
def prove_streamlit(p: Proof, main_out=None):
    from streamlit.testing.v1 import AppTest

    from agent.runner import cached_answer, store_answer
    if main_out is None or main_out.error:
        p.add("R7", False, "Streamlit page shows the answer", "no successful main run to display")
        return
    store_answer(main_out)  # the page must show this answer from the cache, not start a new model run
    if cached_answer(main_out.task or main_out.question, main_out.model) is None:
        p.add("R7", False, "Streamlit page shows the answer", "could not place the main run in the answer cache")
        return
    root = Path(__file__).resolve().parent.parent
    at = AppTest.from_file(str(root / "ui" / "analyze.py"), default_timeout=120)
    at.run()
    has_box = len(at.text_area) > 0
    at.text_area[0].set_value(MAIN_Q)
    run_btn = next((b for b in at.button if "Run analysis" in str(b.label)), None)
    if run_btn is not None:
        run_btn.click()
        at.run()
    n_img = len(at.get("image"))
    shows_chart = n_img > 0
    series_df = [d.value for d in at.dataframe]
    shows_series = any("UNRATE" in df.to_string() for df in series_df)
    p.add("R7", has_box and run_btn is not None, "Streamlit: question box and Run button", "ui/analyze.py rendered")
    p.add("R7", shows_chart, "Streamlit: shows the resulting chart", f"chart images on the page: {n_img}")
    p.add("R7", shows_series, "Streamlit: lists the FRED series used", "series table contains UNRATE" if shows_series
          else "series table not found")
    p.add("R7", not at.exception, "Streamlit: no errors", "; ".join(str(e.value)[:120] for e in at.exception) or "none")


def prove_docker(p: Proof, build: bool):
    root = Path(__file__).resolve().parent.parent
    docker = shutil.which("docker")
    p.add("R7", (root / "Dockerfile").exists() and (root / "docker-compose.yml").exists(),
          "Docker packaging files present", "Dockerfile, docker-compose.yml")
    if not build:
        p.add("R7", "SKIPPED", "Docker image builds", "run with --docker to build (needs Docker Desktop)")
        return
    if not docker:
        p.add("R7", False, "Docker image builds", "docker not installed")
        return
    r = subprocess.run([docker, "build", "-t", "precedent:proof", "."], cwd=root, capture_output=True, text=True,
                       timeout=1800)
    p.add("R7", r.returncode == 0, "Docker image builds", (r.stdout + r.stderr).strip().splitlines()[-1][:200]
          if (r.stdout + r.stderr).strip() else f"exit {r.returncode}")


def write_report(p: Proof, model_name: str, path: Path | None = None) -> Path:
    RESULTS.mkdir(parents=True, exist_ok=True)
    path = path or RESULTS / f"proof_{time.strftime('%Y%m%d-%H%M%S')}.md"
    proven = sum(r[1] == "PROVEN" for r in p.rows)
    failed = [r for r in p.rows if r[1] == "NOT PROVEN"]
    table = "\n".join(f"| {rid} | **{st}** | {claim} | {ev.replace('|', '/')} |" for rid, st, claim, ev in p.rows)
    path.write_text(
        f"# Precedent: proof of the brief\n\nRun {time.strftime('%Y-%m-%d %H:%M')} · model `{model_name}` · "
        f"{proven}/{len(p.rows)} proven{' · ' + str(len(failed)) + ' not proven' if failed else ''}\n\n"
        "| Req | Status | Claim | Evidence |\n|---|---|---|---|\n" + table + "\n\n" + "\n".join(p.sections),
        encoding="utf-8")
    return path


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--model", default=None)
    ap.add_argument("--docker", action="store_true", help="also build the Docker image")
    ap.add_argument("--reuse", action="store_true", help="reuse the agent runs from an earlier proof (last 3 days)")
    ap.add_argument("--skip-agent", action="store_true", help="skip the two live agent runs (quick check)")
    ap.add_argument("--rerun", choices=["main", "loop"], action="append", default=[],
                    help="with --reuse: run this one again instead of reusing it (can be given twice)")
    a = ap.parse_args()
    model = a.model or config.OLLAMA_MODEL
    p = Proof()
    path = RESULTS / f"proof_{time.strftime('%Y%m%d-%H%M%S')}.md"
    main_out = None

    def step(label, fn, rid):
        nonlocal main_out
        print(label, flush=True)
        try:
            r = fn()
            if rid == "main":
                main_out = r
        except BaseException as e:  # record and continue; FredKeyMissing is a SystemExit
            if isinstance(e, KeyboardInterrupt):
                raise
            p.add(rid if rid != "main" else "R1", False, f"{label.rstrip('…')} could not finish", f"{type(e).__name__}: {e}"[:300])
        write_report(p, model, path)

    step("Environment…", lambda: prove_environment(p), "R5")
    step("Check rejects bad answers (real FRED data)…", lambda: prove_check_rejects(p), "R4")
    if not a.skip_agent:
        step(f"Main question with {model} (10-20 minutes on CPU)…", lambda: prove_main(p, model, reuse=a.reuse and "main" not in a.rerun), "main")
        step(f"Retry loop question with {model} (10-20 minutes on CPU)…", lambda: prove_loop(p, model, reuse=a.reuse and "loop" not in a.rerun), "R3")
        step("Streamlit page…", lambda: prove_streamlit(p, main_out), "R7")
    step("Docker…", lambda: prove_docker(p, a.docker), "R7")
    print(f"\nReport: {path}")
    print(f"{sum(r[1] == 'PROVEN' for r in p.rows)}/{len(p.rows)} proven")


if __name__ == "__main__":
    main()
