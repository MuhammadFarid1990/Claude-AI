"""Active layer: one user-triggered analysis, end to end.

    question -> CodeAgent (qwen2.5-coder:7b via Ollama, SandboxedExecutor, MCP tools + recall)
             -> verification pass -> (if it fails) one revision -> verification again
             -> cached result

Results are cached in SQLite keyed by (question, model), so asking the same thing
twice costs no inference.
"""
from __future__ import annotations

import hashlib
import json
import os
import sqlite3
import sys
import time
from dataclasses import asdict, dataclass, field
from pathlib import Path

from smolagents import CodeAgent
from smolagents.memory import ActionStep

import config
from agent.executor import ALLOWED_IMPORTS, AUTHORIZED_PATTERNS, build_executor
from agent.prompts import INSTRUCTIONS, revision_prompt
from agent.tools import RunContext, build_tools
from agent.verify import Verifier, normalize_final
from mcp_server.fred_client import cache_stats, connect
from mcp_server.store import HandleStore

MAX_STEPS = 12           # cap on agent steps for the main loop
MAX_REVISION_STEPS = 4   # cap on steps for the single revision after a failed verification
ANSWER_CACHE_TTL_S = 6 * 3600


@dataclass
class RunOutput:
    question: str
    model: str
    answer: str = ""
    chart: str | None = None
    series: list[dict] = field(default_factory=list)
    verification: dict = field(default_factory=dict)
    verification_history: list[dict] = field(default_factory=list)
    steps: list[dict] = field(default_factory=list)
    n_steps: int = 0
    revised: bool = False
    fred_calls: dict = field(default_factory=dict)
    recall_sources: list[str] = field(default_factory=list)
    from_answer_cache: bool = False
    error: str | None = None
    elapsed_s: float = 0.0


# ---------------- answer cache ----------------
def _cache_conn():
    conn = sqlite3.connect(config.DB_PATH, timeout=30)
    conn.execute("CREATE TABLE IF NOT EXISTS answers (key TEXT PRIMARY KEY, question TEXT, model TEXT, "
                 "created REAL, result TEXT)")
    return conn


def _key(question: str, model: str) -> str:
    return hashlib.sha256(f"{' '.join(question.lower().split())}|{model}".encode()).hexdigest()


def cached_answer(question: str, model: str) -> RunOutput | None:
    with _cache_conn() as c:
        row = c.execute("SELECT created, result FROM answers WHERE key=?", (_key(question, model),)).fetchone()
    if not row or time.time() - row[0] > ANSWER_CACHE_TTL_S:
        return None
    out = RunOutput(**json.loads(row[1]))
    if out.chart and not Path(out.chart).exists():
        return None
    out.from_answer_cache = True
    return out


def store_answer(out: RunOutput):
    with _cache_conn() as c:
        c.execute("INSERT OR REPLACE INTO answers VALUES (?,?,?,?,?)",
                  (_key(out.question, out.model), out.question, out.model, time.time(), json.dumps(asdict(out))))


# ---------------- MCP + agent wiring ----------------
def mcp_server_params(extra_env: dict | None = None):
    from mcp import StdioServerParameters
    env = {**os.environ, **(extra_env or {})}
    return StdioServerParameters(command=sys.executable, args=["-m", "mcp_server.server"], cwd=str(config.ROOT), env=env)


def _steps_from_memory(agent, phase: str, ctx: RunContext, start_index: int) -> list[dict]:
    out = []
    for st in agent.memory.steps[start_index:]:
        if not isinstance(st, ActionStep):
            continue
        t0, t1 = st.timing.start_time, st.timing.end_time or time.time()
        tools = [e for e in ctx.tool_log if t0 <= e["ts"] <= t1]
        out.append({
            "phase": phase,
            "step": st.step_number,
            "code": st.code_action or "",
            "observations": (st.observations or "")[:2000],
            "error": str(st.error) if st.error else None,
            "tool_calls": [{k: e[k] for k in ("tool", "args", "ok", "info")} for e in tools],
            "seconds": round(t1 - t0, 1),
        })
    return out


def build_agent(model, tools, ctx: RunContext) -> CodeAgent:
    def stop_on_missing_key(step, agent=None):
        if ctx.fred_key_missing and agent is not None:
            agent.interrupt()

    agent = CodeAgent(
        tools=tools,
        model=model,
        executor=build_executor(),
        additional_authorized_imports=list(ALLOWED_IMPORTS),
        max_steps=MAX_STEPS,
        instructions=INSTRUCTIONS,
        code_block_tags="markdown",
        step_callbacks=[stop_on_missing_key],
        verbosity_level=0,
    )
    agent.authorized_imports = list(AUTHORIZED_PATTERNS)  # what the system prompt tells the model
    return agent


def run_question(question: str, model=None, use_cache: bool = True, knowledge=None,
                 mcp_env: dict | None = None) -> RunOutput:
    """model: a smolagents Model, or an Ollama model name, or None for OLLAMA_MODEL."""
    from smolagents import MCPClient

    from agent.ollama_model import OllamaModel
    from knowledge.rag import Knowledge

    if model is None or isinstance(model, str):
        model = OllamaModel(model or config.OLLAMA_MODEL)
    model_name = getattr(model, "model_id", None) or type(model).__name__
    if use_cache and (hit := cached_answer(question, model_name)):
        return hit

    t_start = time.time()
    out = RunOutput(question=question, model=model_name)
    ctx = RunContext(question)
    store = HandleStore()
    knowledge = knowledge or Knowledge()
    fred_conn = connect()

    with MCPClient(mcp_server_params(mcp_env), structured_output=False) as mcp_tools:
        mcp = {t.name: t for t in mcp_tools}
        tools = build_tools(ctx, mcp, knowledge, store)
        agent = build_agent(model, tools, ctx)
        by_name = {t.name: t for t in tools}

        def _bypass_guard(fn):
            def call(*a):
                was = ctx.requires_recall
                ctx.requires_recall = False
                try:
                    return fn(*a)
                finally:
                    ctx.requires_recall = was
            return call

        verifier = Verifier(_bypass_guard(lambda sid: by_name["series_info"](sid)),
                            _bypass_guard(lambda sid, s, e: by_name["get_observations"](sid, s, e)), store)

        result, error = None, None
        try:
            result = agent.run(question)
        except Exception as e:
            error = f"{type(e).__name__}: {e}"
        out.steps += _steps_from_memory(agent, "agent", ctx, 0)

        if ctx.fred_key_missing:
            out.error = ctx.fred_key_missing
        elif error and result is None:
            out.error = error
        else:
            report = verifier.verify(result, ctx)
            out.verification_history.append(report.as_dict())
            out.steps.append({"phase": "check", "step": "verify-1", "report": report.as_dict()})
            if not report.passed:
                out.revised = True
                n_before = len(agent.memory.steps)
                try:
                    result = agent.run(revision_prompt(report.feedback()), reset=False, max_steps=MAX_REVISION_STEPS)
                except Exception as e:
                    out.error = f"revision failed: {type(e).__name__}: {e}"
                out.steps += _steps_from_memory(agent, "revision", ctx, n_before)
                report = verifier.verify(result, ctx)
                out.verification_history.append(report.as_dict())
                out.steps.append({"phase": "check", "step": "verify-2", "report": report.as_dict()})
            out.verification = report.as_dict()
            final, _ = normalize_final(result)
            if final:
                out.answer = str(final["answer"])
                out.chart = str(final.get("chart") or (ctx.charts[-1]["path"] if ctx.charts else "")) or None
                sids = []
                for h in ctx.handles:
                    if h["handle"] in final["handles"]:
                        sids += h.get("series_ids") or [h["series_id"]]
                for sid in dict.fromkeys(sids):
                    info = verifier.info(sid)
                    out.series.append({"id": sid, "title": info.get("title"), "units": info.get("units"),
                                       "frequency": info.get("frequency")})
            else:
                out.answer = str(result)
        agent.cleanup()

    out.n_steps = sum(1 for s in out.steps if s["phase"] in ("agent", "revision"))
    out.fred_calls = cache_stats(fred_conn, t_start)
    out.recall_sources = sorted(set(ctx.recall_sources))
    out.elapsed_s = round(time.time() - t_start, 1)
    if not out.error:
        store_answer(out)
    return out
