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
from agent.prompts import CHAT_NOTE, INSTRUCTIONS, revision_prompt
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
    charts: list[str] = field(default_factory=list)  # every chart of the final answer, main chart first
    series: list[dict] = field(default_factory=list)
    verification: dict = field(default_factory=dict)
    verification_history: list[dict] = field(default_factory=list)
    steps: list[dict] = field(default_factory=list)
    n_steps: int = 0
    revised: bool = False
    fred_calls: dict = field(default_factory=dict)
    recall_sources: list[str] = field(default_factory=list)
    handles: list[dict] = field(default_factory=list)  # compact summaries of the handles the answer used
    task: str = ""  # what the agent was actually given (question plus any chat history)
    from_answer_cache: bool = False
    error: str | None = None
    elapsed_s: float = 0.0


# ---------------- answer cache ----------------
def _cache_conn():
    conn = sqlite3.connect(config.DB_PATH, timeout=30)
    conn.execute("CREATE TABLE IF NOT EXISTS answers (key TEXT PRIMARY KEY, question TEXT, model TEXT, "
                 "created REAL, result TEXT)")
    return conn


def _key(task: str, model: str) -> str:
    return hashlib.sha256(f"{' '.join(task.lower().split())}|{model}".encode()).hexdigest()


def cached_answer(task: str, model: str) -> RunOutput | None:
    with _cache_conn() as c:
        row = c.execute("SELECT created, result FROM answers WHERE key=?", (_key(task, model),)).fetchone()
    if not row or time.time() - row[0] > ANSWER_CACHE_TTL_S:
        return None
    out = RunOutput(**json.loads(row[1]))
    if out.chart and not Path(out.chart).exists():
        return None
    if _data_newer_than(row[0], [s["id"] for s in out.series]):
        return None  # FRED data behind this answer has been refreshed since: answer again
    out.from_answer_cache = True
    return out


def _data_newer_than(created: float, series_ids: list[str]) -> bool:
    """True if any of these series' observations were fetched from FRED after `created`."""
    if not series_ids:
        return False
    sigs = [f"series/observations?series_id={s}" for s in series_ids]
    try:
        with sqlite3.connect(config.DB_PATH, timeout=10) as c:
            row = c.execute(f"SELECT MAX(fetched_at) FROM fred_cache WHERE signature IN ({','.join('?' * len(sigs))})",
                            sigs).fetchone()
    except sqlite3.Error:
        return False
    return bool(row and row[0] and row[0] > created)


def store_answer(out: RunOutput):
    with _cache_conn() as c:
        c.execute("INSERT OR REPLACE INTO answers VALUES (?,?,?,?,?)",
                  (_key(out.task or out.question, out.model), out.question, out.model, time.time(), json.dumps(asdict(out))))


# ---------------- MCP + agent wiring ----------------
def mcp_server_params(extra_env: dict | None = None):
    from mcp import StdioServerParameters
    env = {**os.environ, **(extra_env or {})}
    return StdioServerParameters(command=sys.executable, args=["-m", "mcp_server.server"], cwd=str(config.ROOT), env=env)


def _step_dict(st: ActionStep, phase: str, ctx: RunContext) -> dict:
    t0, t1 = st.timing.start_time, st.timing.end_time or time.time()
    tools = [e for e in ctx.tool_log if t0 <= e["ts"] <= t1]
    return {
        "phase": phase,
        "step": st.step_number,
        "code": st.code_action or "",
        "observations": (st.observations or "")[:2000],
        "error": str(st.error) if st.error else None,
        "tool_calls": [{k: e[k] for k in ("tool", "args", "ok", "info")} for e in tools],
        "seconds": round(t1 - t0, 1),
    }


def _steps_from_memory(agent, phase: str, ctx: RunContext, start_index: int) -> list[dict]:
    return [_step_dict(st, phase, ctx) for st in agent.memory.steps[start_index:] if isinstance(st, ActionStep)]


def compose_task(question: str, history: list[dict] | None) -> str:
    """Prefix a chat question with the earlier turns: their answers and the data handles they made.
    Only summaries go in, never rows, so the context stays small."""
    if not history:
        return question
    lines = ["Conversation so far. The data handles listed still exist: reuse them with load(handle), "
             "cite() and cite_change() instead of fetching again when they fit the new question."]
    for i, turn in enumerate(history, 1):
        lines.append(f"Q{i}: {turn['question']}")
        lines.append(f"A{i}: {turn.get('answer', '')[:800]}")
        for h in turn.get("handles", []):
            lines.append(f"   handle {h['handle']}: {h.get('description', '')}")
    lines.append(f"New question (answer this one): {question}")
    return "\n".join(lines)


def describe_handle(h: dict) -> dict:
    """Compact, row-free description of a handle for chat history."""
    if h.get("paths") is not None:
        desc = (f"event_window of {h['series_id']} ({h['units']}), columns {h.get('columns')}, "
                f"t from -{h.get('months_before')} to +{h.get('months_after')}")
    elif h.get("series_ids"):
        desc = f"aligned frame of {h['series_ids']} ({h.get('frequency')}), {h.get('start')}..{h.get('end')}"
    else:
        desc = f"{h.get('series_id')} ({h.get('units')}, {h.get('frequency')}), {h.get('start')}..{h.get('end')}"
    return {"handle": h["handle"], "description": desc, "summary": h}


def build_agent(model, tools, ctx: RunContext, on_step=None) -> CodeAgent:
    def stop_on_missing_key(step, agent=None):
        if ctx.fred_key_missing and agent is not None:
            agent.interrupt()
        if on_step is not None and isinstance(step, ActionStep):
            try:
                on_step(_step_dict(step, ctx.phase, ctx))
            except Exception:  # a UI callback must never break the run
                pass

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
                 mcp_env: dict | None = None, history: list[dict] | None = None, on_step=None,
                 require_chart: bool = True, pre_recall: bool = True) -> RunOutput:
    """model: a smolagents Model, or an Ollama model name, or None for OLLAMA_MODEL.
    history: earlier chat turns, each {"question", "answer", "handles": [describe_handle(...)]}.
    on_step: called with each step dict as it finishes (for live progress in the UI).
    require_chart: False in chat, where a short factual reply may not need a chart."""
    from smolagents import MCPClient

    from agent.ollama_model import OllamaModel
    from knowledge.rag import Knowledge

    if model is None or isinstance(model, str):
        model = OllamaModel(model or config.OLLAMA_MODEL)
    model_name = getattr(model, "model_id", None) or type(model).__name__
    task = compose_task(question, history)
    if not require_chart:
        task += CHAT_NOTE
    if use_cache and (hit := cached_answer(task, model_name)):
        return hit

    t_start = time.time()
    out = RunOutput(question=question, model=model_name, task=task)
    ctx = RunContext(question)
    for turn in history or []:  # earlier turns' handles may be reused and cited
        ctx.handles += [h["summary"] for h in turn.get("handles", []) if "summary" in h]
    store = HandleStore()
    knowledge = knowledge or Knowledge()
    fred_conn = connect()
    agent_task = task
    if pre_recall and ctx.requires_recall:
        # Retrieve before generating (RAG): the top notes go into the task, which saves the agent a whole step.
        try:
            hits = knowledge.recall(question)
            ctx.recall_called = True
            ctx.recall_sources += [h["source"] for h in hits]
            ctx.log("recall", {"question": question, "when": "before the agent started"}, True,
                    ", ".join(f"{h['source']}::{h['heading']}" for h in hits))
            notes = "\n\n".join(f"[{h['source']}]\n{h['text'][:900]}" for h in hits)
            agent_task = (f"{task}\n\nNotes retrieved for this question (from recall(); use their dates, do not guess):"
                          f"\n\n{notes}")
        except Exception:
            pass  # embeddings offline: the agent calls recall() itself, as before

    with MCPClient(mcp_server_params(mcp_env), structured_output=False) as mcp_tools:
        mcp = {t.name: t for t in mcp_tools}
        tools = build_tools(ctx, mcp, knowledge, store)
        agent = build_agent(model, tools, ctx, on_step)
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
            result = agent.run(agent_task)
        except Exception as e:
            error = f"{type(e).__name__}: {e}"
            for marker in ("Could not reach Ollama", "Ollama returned HTTP", "Ollama at "):
                if marker in error:
                    error = error[error.index(marker):]
                    break
        out.steps += _steps_from_memory(agent, "agent", ctx, 0)

        if ctx.fred_key_missing:
            out.error = ctx.fred_key_missing
        elif error and result is None:
            out.error = error
        else:
            report = verifier.verify(result, ctx, require_chart)
            out.verification_history.append(report.as_dict())
            out.steps.append({"phase": "check", "step": "verify-1", "report": report.as_dict()})
            if on_step:
                on_step(out.steps[-1])
            if not report.passed:
                out.revised = True
                ctx.phase = "revision"
                n_before = len(agent.memory.steps)
                try:
                    result = agent.run(revision_prompt(report.feedback()), reset=False, max_steps=MAX_REVISION_STEPS)
                except Exception as e:
                    out.error = f"revision failed: {type(e).__name__}: {e}"
                out.steps += _steps_from_memory(agent, "revision", ctx, n_before)
                report = verifier.verify(result, ctx, require_chart)
                out.verification_history.append(report.as_dict())
                out.steps.append({"phase": "check", "step": "verify-2", "report": report.as_dict()})
                if on_step:
                    on_step(out.steps[-1])
            out.verification = report.as_dict()
            final, _ = normalize_final(result)
            if final:
                out.answer = str(final["answer"])
                fallback = ctx.charts[-1]["path"] if (ctx.charts and require_chart) else ""
                out.chart = str(final.get("chart") or fallback) or None
                final_phase = ctx.phase
                extra = [c["path"] for c in ctx.charts if c.get("phase") == final_phase]
                out.charts = list(dict.fromkeys(([out.chart] if out.chart else []) + extra))
                sids = []
                for h in ctx.handles:
                    if h["handle"] in final["handles"]:
                        sids += h.get("series_ids") or [h["series_id"]]
                        out.handles.append(describe_handle(h))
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
