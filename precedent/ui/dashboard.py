"""Dashboard page: the US economy at a glance, with all three layers visible.

- MCP layer: indicator cards and charts, pulled from FRED through the MCP tools.
- RAG layer: context notes per indicator, recession and hiking-cycle shading on
  the charts, and an "Ask the notes" search, all retrieved from the local
  knowledge base with nomic-embed-text.
- Agent layer: "Ask Precedent" and the recent verified answers.
No reasoning-model call happens on this page.
"""
from __future__ import annotations

import time

import streamlit as st

from agent.runner import MAX_STEPS
from ui import common, dashboard_data as dd, theme

theme.inject()
model = common.sidebar_setup()


@st.cache_data(ttl=3600, show_spinner=False)
def _load(hour_bucket: int):
    return dd.load()


# ---------------- header ----------------
top_l, top_r = st.columns([4, 1.3], vertical_alignment="center")
with top_l:
    theme.html('<div class="pc-dash-title">Dashboard</div>'
               '<div class="pc-muted">The US economy at a glance: data through MCP, context through RAG, '
               'answers from the agent.</div>')
with top_r:
    if st.button("✦ Ask Precedent", type="primary", width="stretch", key="ask_ai"):
        st.switch_page("ui/chat.py")

with st.spinner("Pulling FRED data through MCP and retrieving context from the knowledge base…"):
    data = _load(int(time.time() // 3600))

if data.error:
    st.error(data.error)
    st.stop()

# ---------------- the three layers, live ----------------
act = dd.data_activity()
calls = act["calls"]
total = sum(calls.values())
hit_rate = (calls.get("cache", 0) + calls.get("stale-cache", 0)) / total if total else 0.0
kb = data.kb
models = common.ollama_models()
agent_on = models is not None and any(m == model or m.startswith(model + ":") for m in models)
theme.layer_strip([
    ("mcp", "🔌", "MCP data layer", f"5 FRED tools · {act['series']} series cached · {hit_rate:.0%} served "
                                    f"from cache (24h)", True),
    ("rag", "📚", "RAG knowledge layer",
     (f"{kb.get('passages', 0)} passages from {len(kb.get('files', {}))} notes · {kb.get('model', '')}"
      if not data.rag_error else "offline: start Ollama to enable retrieval"), not data.rag_error),
    ("agent", "✦", "Agent layer", f"{model} · step cap {MAX_STEPS} · every answer verified"
                                   + ("" if agent_on else " · model not reachable"), agent_on),
])

# ---------------- indicators (MCP) ----------------
theme.label_row("Indicators", ["mcp"])
theme.kpi_cards(data.kpis)
theme.html(f'<div class="pc-asof">Latest observation {data.as_of} · hover a card for its FRED citation · '
           f'refreshed hourly</div>')

# ---------------- context (RAG) ----------------
theme.label_row("What the notes say about today", ["rag"])
if data.rag_error:
    st.warning("The RAG layer is offline, so context notes and chart shading are hidden. "
               f"Start Ollama and pull nomic-embed-text. ({data.rag_error[:160]})")
else:
    theme.context_cards(data.context)
    theme.html('<div class="pc-asof">For each indicator, the dashboard asks the knowledge base the question in '
               'quotes and shows the closest passage, with its source note and similarity.</div>')

# ---------------- charts (MCP, shading from RAG) ----------------
theme.label_row("Charts", ["mcp", "rag"] if data.history else ["mcp"])
shade_src = ", ".join(data.history.get("sources", []))
panels = [("labor", "Labor market", "Unemployment rate, last 10 years"
           + (f" · shading retrieved from {shade_src}" if shade_src else ""), ["mcp", "rag"] if shade_src else ["mcp"]),
          ("inflation", "Core inflation", "Core CPI vs core PCE, 12-month % change", ["mcp"]),
          ("payrolls", "Payroll gains", "Monthly change in nonfarm payrolls, last 24 months", ["mcp"]),
          ("curve", "Yield curve", "10y minus 2y Treasury, monthly average; pink when inverted"
           + (" · recessions from nber_recessions.md" if shade_src else ""), ["mcp", "rag"] if shade_src else ["mcp"])]
for row in (panels[:2], panels[2:]):
    cols = st.columns(2, gap="medium")
    for col, (key, title, sub, layers) in zip(cols, row):
        with col, st.container(border=True, key=f"panel_{key}"):
            theme.panel_head(title, sub, layers)
            if key in data.charts:
                st.image(data.charts[key], width="stretch")
            else:
                st.caption("Not available.")

# ---------------- knowledge base + agent + activity ----------------
theme.label_row("Knowledge, answers and data", ["rag", "agent", "mcp"])
left, right = st.columns([1.15, 1], gap="medium")
with left, st.container(border=True, key="panel_kb"):
    theme.panel_head("Knowledge base", f"Markdown notes indexed with {kb.get('model', 'nomic-embed-text')} · "
                     f"{'index up to date' if kb.get('current') else 'index rebuilds on next search'}", ["rag"])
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
            st.error(f"RAG layer offline: {e}")
    if st.session_state.get("note_hits"):
        asked, hits = st.session_state.note_hits
        theme.html(f'<div class="pc-asof" style="margin:.8rem 0 0">Top {len(hits)} passages for “{theme._esc(asked)}” '
                   f'· retrieval only, no model</div>')
        theme.passage_cards(hits)

with right:
    with st.container(border=True, key="panel_recent"):
        theme.panel_head("Recent answers", "Verified answers from the agent, stored locally", ["agent"])
        qs = dd.recent_questions()
        if not qs:
            st.caption("No questions yet. Use Ask Precedent, Analyze or Chat.")
        theme.list_rows([("✓" if q_["passed"] else "!", q_["question"], f"{q_['steps']} steps · {q_['model']}",
                          dd.ago(q_["created"]), "good" if q_["passed"] else "bad") for q_ in qs])
    with st.container(border=True, key="panel_activity"):
        theme.panel_head("Data activity", "FRED calls through MCP in the last 24 hours", ["mcp"])
        theme.progress_rows([
            ("🗄️", "Served from cache", f"{calls.get('cache', 0)} of {total} calls", hit_rate),
            ("🌐", "Fetched from FRED", f"{calls.get('network', 0)} calls",
             (calls.get("network", 0) / total) if total else 0),
        ])
        theme.list_rows([("📦", f"{act['series']} series cached locally", "full history, refreshed by the collector",
                          dd.ago(act["last"]), "neutral")])
if data.notes:
    st.caption(" · ".join(data.notes))
