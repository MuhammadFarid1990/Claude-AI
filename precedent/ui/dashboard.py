"""Economic Lens: the dashboard.

Opens from local data only (fast): the data snapshot stored on this machine and
Knowledge-Grounded Generation over the notes. No ContextFabric (MCP) calls and no
network at load. Ask Prism opens a pop-up that uses ContextFabric live.
"""
from __future__ import annotations

import time

import streamlit as st

from agent.prism_quick import RANGES
from ui import common, dashboard_data as dd, theme, theme_v3 as v3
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


# ---------------- data ----------------
snap = _snapshot(_snap_version())
rag = _rag()
kb = rag["kb"]

if not snap.series:
    with st.container(key="hdr"):
        theme.html('<div class="lx-title">Economic Lens</div><div class="lx-sub">No local data yet</div>')
    st.info("Load the dashboard's series once (about 10 seconds, needs your FRED key); after that it opens "
            "instantly from your machine.")
    if st.button("↻ Load data", type="primary"):
        with st.spinner("Fetching from FRED…"):
            dd.refresh_snapshot()
        st.cache_data.clear()
        st.rerun()
    st.stop()

# daily refresh in the background when the local data is more than a day old
_state = _refresher()
if dd.needs_refresh(snap) and (_state["thread"] is None or not _state["thread"].is_alive()) \
        and time.time() - _state["started"] > 600:
    _start_refresh()
_busy = _state["thread"] is not None and _state["thread"].is_alive()
latest = max(s.index[-1] for s in snap.series.values()).strftime("%d %b %Y")

# ---------------- header bar ----------------
with st.container(key="hdr"):
    c_t, c_r, c_g, c_a = st.columns([2.2, 4.1, .7, 1.45], vertical_alignment="center")
    with c_t:
        state_txt = "refreshing in the background…" if _busy else f"updated {dd.ago(snap.version)}"
        theme.html(f'<div class="lx-title">Economic Lens</div><div class="lx-sub">United States · latest <b>{latest}</b>'
                   f' · {state_txt}</div>')
    with c_r:
        r1, r2 = st.columns([6, 1], vertical_alignment="center")
        with r1:
            rng = st.segmented_control("Range", list(RANGES), default=dd.DEFAULT_RANGE, key="range",
                                       label_visibility="collapsed") or dd.DEFAULT_RANGE
        with r2:
            if st.button("↻", key="refresh", help="Fetch the latest values for these six series from FRED"):
                with st.spinner("Refreshing from FRED…"):
                    dd.refresh_snapshot()
                st.cache_data.clear()
                st.rerun()
    with c_g:
        theme.globe_link("world", "World")
    with c_a:
        if st.button("✦ Ask Prism", type="primary", width="stretch", key="ask_ai"):
            ask_prism(rng)

if _busy:
    @st.fragment(run_every="4s")
    def _watch_refresh():
        if _state["thread"] is not None and not _state["thread"].is_alive():
            st.cache_data.clear()
            st.rerun()
    _watch_refresh()

# ---------------- KPI strip ----------------
v3.kpi_strip(dd.range_kpis(snap, rng))

# ---------------- panels ----------------
paths, notes = _charts(rng, snap.version, snap, rag["history"])
shade_src = ", ".join(rag["history"].get("sources", []))
PANEL_H = 345


def chart_panel(key, title, sub, layers=("rag",)):
    with st.container(border=True, key=f"panel_{key}", height=PANEL_H):
        v3.panel_title(title, sub + (f" · {notes[key]}" if key in notes else ""), layers)
        if key in paths:
            st.image(paths[key], width="stretch")
        else:
            st.caption("Not in the local data yet. Use ↻.")


a1, a2, a3 = st.columns([1.55, 1.25, 1.25], gap="small")
with a1:
    chart_panel("labor", "Labor market", "Unemployment rate · recessions and hiking cycles shaded")
with a2:
    chart_panel("inflation", "Core inflation", "Core CPI vs core PCE · 12-month % change")
with a3:
    with st.container(border=True, key="panel_alerts", height=PANEL_H):
        v3.panel_title("Insights & alerts", "Today's readings and what the notes say", ["rag"])
        ctx, ctx_err = _context(snap.version, snap)
        if ctx_err:
            st.caption(f"{N['rag']} retrieval is offline (start Ollama): readings shown without notes.")
        v3.alerts(ctx)

b1, b2, b3 = st.columns([1.55, 1.25, 1.25], gap="small")
with b1:
    chart_panel("payrolls", "Payroll gains", "Monthly change in nonfarm payrolls · recessions shaded")
with b2:
    chart_panel("curve", "Yield curve", "10y minus 2y Treasury · pink when inverted")


@st.fragment
def knowledge_panel():
    with st.container(border=True, key="panel_kb", height=PANEL_H):
        v3.panel_title("Knowledge base", f"Notes indexed with {kb.get('model', 'nomic-embed-text')}", ["rag"])
        with st.container(key="asknotes"):
            with st.form("ask_notes", clear_on_submit=False, border=False):
                c1, c2 = st.columns([4, 1], vertical_alignment="center")
                q = c1.text_input("Ask the notes", placeholder="Ask the notes…", label_visibility="collapsed")
                go = c2.form_submit_button("🔍", type="primary", width="stretch", help="Search the notes")
        if go and q.strip():
            try:
                from knowledge.rag import Knowledge
                hits = Knowledge().recall(q.strip())
                st.session_state.note_hits = (q.strip(), [{**h, "snippet": dd.snippet(h["text"], 260)} for h in hits])
            except Exception as e:
                st.session_state.note_hits = None
                st.error(f"{N['rag']} is offline: {e}")
        if st.session_state.get("note_hits"):
            asked, hits = st.session_state.note_hits
            theme.html(f'<div class="pc-asof" style="margin:.4rem 0 0">Top {len(hits)} passages for '
                       f'“{theme._esc(asked)}” · retrieval only</div>')
            theme.passage_cards(hits)
        elif kb.get("files"):
            theme.file_bars(kb["files"])


with b3:
    knowledge_panel()

c1, c2 = st.columns([1.3, 1.7], gap="small")
with c1:
    with st.container(border=True, key="panel_activity"):
        act = dd.data_activity()
        calls = act["calls"]
        total = sum(calls.values())
        hit = (calls.get("cache", 0) + calls.get("stale-cache", 0)) / total if total else 0.0
        v3.panel_title("Data activity", f"FRED calls through {N['mcp']} · last 24 hours", ["mcp"])
        theme.progress_rows([
            ("🗄️", "Served from cache", f"{calls.get('cache', 0)} of {total} calls", hit),
            ("🌐", "Fetched from FRED", f"{calls.get('network', 0)} calls",
             (calls.get("network", 0) / total) if total else 0),
        ])
        theme.list_rows([("📦", f"{act['series']} series stored locally", "refreshed daily or with ↻",
                          dd.ago(act["last"]), "neutral")])
with c2:
    with st.container(border=True, key="panel_recent"):
        v3.panel_title("Recent answers", "Verified answers from Prism, stored locally", ["agent"])
        qs = dd.recent_questions()
        if not qs:
            st.caption("No questions yet. Use ✦ Ask Prism, Analyze or Chat.")
        theme.list_rows([("✓" if q_["passed"] else "!", q_["question"], f"{q_['steps']} steps · {q_['model']}",
                          dd.ago(q_["created"]), "good" if q_["passed"] else "bad") for q_ in qs])
if shade_src:
    theme.html(f'<div class="pc-asof">Shaded periods come from {shade_src} ({N["rag"]}). Hover any number for its '
               'FRED citation; the big number is the latest value; the ring, trend line and low–high follow the selected range.</div>')
