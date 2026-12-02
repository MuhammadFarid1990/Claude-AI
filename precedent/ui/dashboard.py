"""Economic Lens: the dashboard.

Opens from local data only (fast): the data snapshot stored on this machine and
Knowledge-Grounded Generation over the notes. No ContextFabric (MCP) calls and no
network at load. Ask Prism opens a pop-up that uses ContextFabric live.
"""
from __future__ import annotations

import time

import streamlit as st

from agent.prism_quick import RANGES
from agent.runner import MAX_STEPS
from ui import common, dashboard_data as dd, theme
from ui.prism import ask_prism

theme.inject()
model, _ = common.sidebar_setup()
N = theme.LAYER_NAMES


@st.cache_data(show_spinner=False)
def _snapshot(version_hint: int):
    return dd.snapshot()


@st.cache_data(show_spinner=False, ttl=24 * 3600)
def _rag():
    return dd.rag_bundle()


@st.cache_data(show_spinner=False, max_entries=8)
def _context(version: float, _snap):
    return dd.reading_context(_snap)


@st.cache_resource
def _refresher() -> dict:
    """Process-wide state of the background daily refresh."""
    return {"thread": None, "result": None, "started": 0.0}


def _start_refresh():
    import threading
    state = _refresher()
    if state["thread"] is not None and state["thread"].is_alive():
        return

    def work():
        try:
            state["result"] = dd.refresh_snapshot()
        except BaseException as e:  # never let a refresh crash the app (FredKeyMissing is a SystemExit)
            state["result"] = {"error": str(e)}

    state["started"] = time.time()
    state["thread"] = threading.Thread(target=work, daemon=True)
    state["thread"].start()


@st.cache_data(show_spinner=False, max_entries=32)
def _charts(rng: str, version: float, _snap, _history):
    return dd.range_charts(_snap, rng, _history)


def _snap_version() -> int:
    """Cheap check of the snapshot's age, so the cache refreshes when the collector updates data."""
    import sqlite3

    import config
    try:
        with sqlite3.connect(config.DB_PATH, timeout=5) as c:
            v = c.execute("SELECT MAX(fetched_at) FROM fred_cache WHERE endpoint='series/observations'").fetchone()[0]
        return int(v or 0)
    except sqlite3.Error:
        return 0


# ---------------- header ----------------
top_l, top_g, top_r = st.columns([3.4, 1, 1.3], vertical_alignment="center")
with top_l:
    theme.html('<div class="pc-dash-title">Economic Lens</div>')
with top_g:
    theme.globe_link("world", "World")
with top_r:
    if st.button("✦ Ask Prism", type="primary", width="stretch", key="ask_ai"):
        ask_prism(st.session_state.get("range", dd.DEFAULT_RANGE))

snap = _snapshot(_snap_version())
rag = _rag()

if not snap.series:
    st.info("No local data yet. Load the dashboard's series once (about 10 seconds, needs your FRED key); after "
            "that the dashboard opens instantly from your machine.")
    if st.button("↻ Load data snapshot", type="primary"):
        with st.spinner("Fetching from FRED…"):
            res = dd.refresh_snapshot()
        st.cache_data.clear()
        st.success(f"Loaded {res['refreshed']} series.")
        st.rerun()
    st.stop()

# ---------------- daily refresh in the background ----------------
_state = _refresher()
if dd.needs_refresh(snap) and (_state["thread"] is None or not _state["thread"].is_alive()) \
        and time.time() - _state["started"] > 600:
    _start_refresh()
_busy = _state["thread"] is not None and _state["thread"].is_alive()
if _busy:
    @st.fragment(run_every="4s")
    def _watch_refresh():
        if _state["thread"] is not None and not _state["thread"].is_alive():
            st.cache_data.clear()
            st.rerun()
        theme.freshness_pill(f"Data from {dd.ago(snap.version)} · fetching today's values from FRED in the "
                             "background…", busy=True)
    _watch_refresh()
else:
    theme.freshness_pill(f"Data updated {dd.ago(snap.version)} · refreshes automatically when older than a day")

# ---------------- the three layers ----------------
models = common.ollama_models()
agent_on = models is not None and any(m == model or m.startswith(model + ":") for m in models)
kb = rag["kb"]
theme.layer_strip([
    ("rag", "📚", N["rag"],
     f"RAG layer · powers this page · {len(snap.series)} series stored locally (updated "
     f"{dd.ago(snap.version)}) · {kb.get('passages', 0)} note passages", rag["error"] is None),
    ("mcp", "🔌", N["mcp"], "MCP data layer · live FRED pulls for Ask Prism · 5 tools", True),
    ("agent", "✦", N["agent"], f"Agent layer · step cap {MAX_STEPS} · every answer verified"
                                + ("" if agent_on else " · model not reachable"), agent_on),
])


# ---------------- range + indicators + charts (re-run alone when the range changes) ----------------
@st.fragment
def range_section():
    theme.html('<div style="height:.9rem"></div>')
    c1, c2 = st.columns([5, 1.2], vertical_alignment="center")
    with c1:
        rng = st.segmented_control("Range", list(RANGES), default=dd.DEFAULT_RANGE, key="range",
                                   label_visibility="collapsed") or dd.DEFAULT_RANGE
    with c2:
        if st.button("↻ Refresh", key="refresh", width="stretch",
                     help="Fetch the latest values for these six series from FRED (needs network)"):
            with st.spinner("Refreshing from FRED…"):
                dd.refresh_snapshot()
            st.cache_data.clear()
            st.rerun()

    theme.label_row("Indicators", ["rag"])
    theme.kpi_cards(dd.range_kpis(snap, rng))
    theme.html(f'<div class="pc-asof">Changes over the selected range · data stored locally, updated '
               f'{dd.ago(snap.version)} · hover a card for its FRED citation</div>')

    theme.label_row("Charts", ["rag"])
    paths, notes = _charts(rng, snap.version, snap, rag["history"])
    shade_src = ", ".join(rag["history"].get("sources", [])) or "the notes"
    panels = [("labor", "Labor market", "Unemployment rate · recessions and hiking cycles shaded from " + shade_src),
              ("inflation", "Core inflation", "Core CPI vs core PCE, 12-month % change"),
              ("payrolls", "Payroll gains", "Monthly change in nonfarm payrolls · recessions shaded"),
              ("curve", "Yield curve", "10y minus 2y Treasury · pink when inverted · recessions shaded")]
    for row in (panels[:2], panels[2:]):
        cols = st.columns(2, gap="medium")
        for col, (key, title, sub) in zip(cols, row):
            with col, st.container(border=True, key=f"panel_{key}"):
                theme.panel_head(title, sub + (f" · {notes[key]}" if key in notes else ""))
                if key in paths:
                    st.image(paths[key], width="stretch")
                else:
                    st.caption("Not in the local data yet. Use ↻ Refresh.")


range_section()

# ---------------- context (RAG) ----------------
theme.label_row("What the notes say about today's readings", ["rag"])
ctx, ctx_err = _context(snap.version, snap)
if ctx_err:
    st.warning(f"{N['rag']} retrieval is offline (start Ollama): today's readings are shown without notes, and "
               "chart shading is read from the notes directly.")
theme.context_cards(ctx)
theme.html('<div class="pc-asof">Each card reads today\'s value from the local data, turns it into a question, '
           'and retrieves the closest passage from the notes. When the data changes, so do the question and the '
           'passage. Hover the white line for its FRED citation.</div>')


# ---------------- knowledge base + answers ----------------
@st.fragment
def knowledge_panel():
    with st.container(border=True, key="panel_kb"):
        theme.panel_head("Knowledge base", f"Notes indexed with {kb.get('model', 'nomic-embed-text')} · "
                         "ask a question to see what retrieval finds", ["rag"])
        if kb.get("files"):
            theme.file_bars(kb["files"])
        with st.container(key="asknotes"):
            with st.form("ask_notes", clear_on_submit=False, border=False):
                c1, c2 = st.columns([3, 1.1], vertical_alignment="center")
                q = c1.text_input("Ask the notes", placeholder="e.g. When did the 2015 hiking cycle start?",
                                  label_visibility="collapsed")
                go = c2.form_submit_button("✦ Search", type="primary", width="stretch")
        if go and q.strip():
            try:
                from knowledge.rag import Knowledge
                hits = Knowledge().recall(q.strip())
                st.session_state.note_hits = (q.strip(), [{**h, "snippet": dd.snippet(h["text"], 320)} for h in hits])
            except Exception as e:
                st.session_state.note_hits = None
                st.error(f"{N['rag']} is offline: {e}")
        if st.session_state.get("note_hits"):
            asked, hits = st.session_state.note_hits
            theme.html(f'<div class="pc-asof" style="margin:.8rem 0 0">Top {len(hits)} passages for '
                       f'“{theme._esc(asked)}” · retrieval only, no model</div>')
            theme.passage_cards(hits)


theme.label_row("Knowledge and answers", ["rag", "agent"])
left, right = st.columns([1.15, 1], gap="medium")
with left:
    knowledge_panel()
with right:
    with st.container(border=True, key="panel_recent"):
        theme.panel_head("Recent answers", "Verified answers from Prism, stored locally", ["agent"])
        qs = dd.recent_questions()
        if not qs:
            st.caption("No questions yet. Use ✦ Ask Prism, Analyze or Chat.")
        theme.list_rows([("✓" if q_["passed"] else "!", q_["question"], f"{q_['steps']} steps · {q_['model']}",
                          dd.ago(q_["created"]), "good" if q_["passed"] else "bad") for q_ in qs])
    with st.container(border=True, key="panel_activity"):
        act = dd.data_activity()
        calls = act["calls"]
        total = sum(calls.values())
        hit = (calls.get("cache", 0) + calls.get("stale-cache", 0)) / total if total else 0.0
        theme.panel_head("Data activity", f"FRED calls through {N['mcp']} in the last 24 hours", ["mcp"])
        theme.progress_rows([
            ("🗄️", "Served from cache", f"{calls.get('cache', 0)} of {total} calls", hit),
            ("🌐", "Fetched from FRED", f"{calls.get('network', 0)} calls",
             (calls.get("network", 0) / total) if total else 0),
        ])
        theme.list_rows([("📦", f"{act['series']} series stored locally", "refreshed daily or with ↻ Refresh",
                          dd.ago(act["last"]), "neutral")])
