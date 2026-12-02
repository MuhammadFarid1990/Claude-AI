"""Dashboard page: the US economy at a glance, straight from FRED through MCP (no model)."""
from __future__ import annotations

import time

import streamlit as st

from ui import common, dashboard_data as dd, theme

theme.inject()
common.sidebar_setup()


@st.cache_data(ttl=3600, show_spinner=False)
def _load(hour_bucket: int):
    return dd.load()


top_l, top_r = st.columns([4, 1.3], vertical_alignment="center")
with top_l:
    theme.html('<div class="pc-dash-title">Dashboard</div>'
               '<div class="pc-muted">The US economy at a glance, pulled from FRED through the MCP tools.</div>')
with top_r:
    if st.button("✦ Ask Precedent", type="primary", width="stretch", key="ask_ai"):
        st.switch_page("ui/chat.py")

with st.spinner("Pulling the latest FRED data through MCP…"):
    data = _load(int(time.time() // 3600))

if data.error:
    st.error(data.error)
    st.stop()

theme.kpi_cards(data.kpis)
theme.html(f'<div class="pc-asof">Latest observation {data.as_of} · every figure cites its FRED series and date '
           f'(hover a card) · refreshed hourly</div>')

panels = [("labor", "Labor market", "Unemployment rate, last 10 years"),
          ("inflation", "Core inflation", "Core CPI vs core PCE, 12-month % change"),
          ("payrolls", "Payroll gains", "Monthly change in nonfarm payrolls, last 24 months"),
          ("curve", "Yield curve", "10-year minus 2-year Treasury, monthly average; shaded when inverted")]
for row in (panels[:2], panels[2:]):
    cols = st.columns(2, gap="medium")
    for col, (key, title, sub) in zip(cols, row):
        with col, st.container(border=True, key=f"panel_{key}"):
            theme.panel_head(title, sub)
            if key in data.charts:
                st.image(data.charts[key], width="stretch")
            else:
                st.caption("Not available.")

left, right = st.columns(2, gap="medium")
with left, st.container(border=True, key="panel_recent"):
    theme.panel_head("Recent questions", "Answers stored in the local cache")
    qs = dd.recent_questions()
    if not qs:
        st.caption("No questions yet. Try the Analyze or Chat page.")
    theme.list_rows([("✓" if q["passed"] else "!", q["question"], f"{q['steps']} steps · {q['model']}",
                      dd.ago(q["created"]), "good" if q["passed"] else "bad") for q in qs])
with right, st.container(border=True, key="panel_activity"):
    theme.panel_head("Data activity", "FRED cache and MCP calls in the last 24 hours")
    act = dd.data_activity()
    calls = act["calls"]
    total = sum(calls.values()) or 0
    hit = (calls.get("cache", 0) + calls.get("stale-cache", 0)) / total if total else 0.0
    theme.progress_rows([
        ("🗄️", "Served from cache", f"{calls.get('cache', 0)} of {total} calls", hit),
        ("🌐", "Fetched from FRED", f"{calls.get('network', 0)} calls", (calls.get("network", 0) / total) if total else 0),
    ])
    theme.list_rows([("📦", f"{act['series']} series cached locally", "full history, refreshed by the collector",
                      dd.ago(act["last"]), "neutral")])
if data.notes:
    st.caption(" · ".join(data.notes))
