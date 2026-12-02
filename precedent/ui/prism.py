"""The Ask Prism pop-up.

Quick tab ("Dashboard"): Knowledge-Grounded Generation picks the series and dates,
ContextFabric pulls the data, and cards, charts and context appear in seconds.
"Analysis" tab: Prism's full written, verified answer (the agent run), started
on demand because it takes minutes on a CPU; cached answers show instantly.
"""
from __future__ import annotations

import streamlit as st

import config
from agent.prism_quick import ask
from agent.runner import cached_answer, run_question
from ui import common, theme

SUGGESTIONS = [
    "How did unemployment respond to the last three rate-hike cycles?",
    "What has core inflation done over the past two years?",
    "Is policy restrictive right now?",
    "How did payrolls behave around the last two recessions?",
]


def _render_quick(r):
    N = theme.LAYER_NAMES
    if r.error:
        st.error(r.error)
        return
    t = r.timings
    theme.html(
        '<div class="pc-trace">'
        f'<span class="pc-layer rag">{N["rag"]}</span><span class="pc-arrow">→</span>'
        f'<span class="pc-layer mcp">{N["mcp"]}</span><span class="pc-arrow">→</span>'
        f'<span class="pc-layer agent">✦ {N["agent"]}</span>'
        f'<span class="pc-took">answered in {t.get("total_s", 0):.1f}s · {r.window}</span></div>')
    theme.kpi_cards(r.kpis)
    for p in r.charts:
        st.image(p, width="stretch")
    if r.notes:
        theme.html(f'<div class="pc-asof" style="margin:.6rem 0 0">What the notes say · {N["rag"]}</div>')
        from ui.dashboard_data import snippet
        theme.passage_cards([{**n, "snippet": snippet(n["text"], 260)} for n in r.notes])
    with st.expander("How Prism got this"):
        for line in r.trace:
            st.markdown(f"- {line}")
        st.markdown("**Series**")
        for s in r.series:
            st.markdown(f"- `{s['id']}` {s['title']} ({s['units']}, {s['frequency']}): {s['chosen_by']}")
        st.caption(" · ".join(f"{k.replace('_s', '')} {v:.2f}s" for k, v in t.items()))


def _render_analysis(question: str):
    model = config.OLLAMA_MODEL
    out = cached_answer(question, model)
    if out is None:
        theme.html('<div class="pc-asof">Prism writes a short, cited answer and checks every number against FRED. '
                   'On a laptop CPU this takes 10–20 minutes; the quick dashboard is ready now.</div>')
        if not st.button("✦ Run full Prism analysis", type="primary", key="run_full"):
            return
        with st.status("Prism is working…", expanded=True) as status:
            try:
                out = run_question(question, model=model, on_step=lambda s: status.write(common.step_label(s)))
                status.update(label="Done", state="complete", expanded=False)
            except Exception as e:
                status.update(label="Failed", state="error")
                st.error(f"{type(e).__name__}: {e}")
                return
    if out.error:
        st.error(out.error)
        return
    common.verification_badge(out)
    st.markdown(out.answer.replace("$", r"\$"))
    common.chart(out)
    common.run_kpis(out)
    with st.expander("Checks, series and Prism steps"):
        common.render_checks(out.verification or {})
        common.render_series(out)
        common.render_steps(out.steps)


def _data_version() -> float:
    import sqlite3
    try:
        with sqlite3.connect(config.DB_PATH, timeout=5) as c:
            return c.execute("SELECT MAX(fetched_at) FROM fred_cache").fetchone()[0] or 0.0
    except sqlite3.Error:
        return 0.0


def _pick(question: str):
    st.session_state.prism_q = question
    st.session_state.prism_input = question


@st.dialog("✦ Ask Prism", width="large")
def ask_prism(default_range: str = "5Y"):
    if "prism_q" not in st.session_state:
        st.session_state.prism_q = ""
    with st.container(key="prism_ask"):
        with st.form("prism_form", border=False):
            c1, c2 = st.columns([4, 1], vertical_alignment="center")
            q = c1.text_input("Question", key="prism_input", label_visibility="collapsed",
                              placeholder="Ask about the US economy…")
            go = c2.form_submit_button("✦ Ask", type="primary", width="stretch")
    if not st.session_state.prism_q:
        cols = st.columns(2)
        for i, s in enumerate(SUGGESTIONS):
            cols[i % 2].button(s, key=f"psug{i}", width="stretch", on_click=_pick, args=(s,))
    if go and q.strip():
        st.session_state.prism_q = q.strip()
    question = st.session_state.prism_q
    if not question:
        return
    cache = st.session_state.setdefault("prism_results", {})
    key = (question, default_range, _data_version())  # a data refresh invalidates earlier results
    if key not in cache:
        with st.spinner(f"{theme.LAYER_NAMES['rag']} is finding the series, {theme.LAYER_NAMES['mcp']} is "
                        "pulling the data…"):
            cache[key] = ask(question, default_range)
    st.markdown(f"#### {question}")
    tab_dash, tab_analysis = st.tabs(["📊 Dashboard", "🧠 Analysis"])
    with tab_dash:
        _render_quick(cache[key])
    with tab_analysis:
        _render_analysis(question)
