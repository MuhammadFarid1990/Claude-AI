"""Analyze page: one question in, chart and cited explanation out."""
from __future__ import annotations

import html
import re

import streamlit as st

from agent.runner import run_question
from ui import common, theme, theme_v3 as v3

PRESETS = [
    ("📉", "How did unemployment respond to the last three rate-hike cycles?"),
    ("🏛️", "Is policy restrictive right now?"),
    ("🧭", "How does this labor market compare to the one before the 2008 recession?"),
    ("🔥", "What has core inflation done over the past two years?"),
]

theme.inject()
model, use_cache = common.sidebar_setup("Reuse cached answer if available")

theme.hero(
    "Local macro research agent",
    'Every macro question<br>has a <span class="pc-grad">precedent.</span>',
    "Precedent finds the past episodes that match your question in FRED, lines them up against today, "
    "and shows you what happened next, with every number checked against the source.",
    ["<b>FRED</b> data via <b>ContextFabric</b>", "<b>Prism</b> on your machine", "Every number <b>verified</b>",
     "<b>$0</b> per question"],
)

common.layer_status(model)

theme.section('Start with a <span class="pc-grad">question</span>', "Pick a preset or write your own.")
if "question" not in st.session_state:
    st.session_state.question = PRESETS[0][1]
with st.container(key="presets"):
    cols = st.columns(2, gap="small")
    for i, (icon, p) in enumerate(PRESETS):
        if cols[i % 2].button(f"{icon}  {p}", width="stretch", key=f"preset{i}"):
            st.session_state.question = p

with st.container(key="ask"):
    question = st.text_area("Your question", key="question", height=96, label_visibility="collapsed",
                            placeholder="Ask about the US economy…")
    run = st.button("✦  Run analysis", type="primary", disabled=not question.strip())

CITE = re.compile(r"\[([A-Z0-9_]+), ([^\]]+)\]")


def cited(lines: list[str]) -> tuple[str, list[str]]:
    """Sentences with FRED citations turned into small numbered footnotes, plus the numbered source list."""
    refs: list[str] = []

    def sub(m):
        key = f"{m.group(1)} · {m.group(2)}"
        if key not in refs:
            refs.append(key)
        return f'<sup class="ex-ref" title="{html.escape(key)}">{refs.index(key) + 1}</sup>'
    body = "".join(f'<p class="ex-line">{CITE.sub(sub, html.escape(line))}</p>' for line in lines)
    return body, refs


if run:
    from agent.runner import cached_answer
    q_text = question.strip()
    hit = cached_answer(q_text, model) if use_cache else None
    st.session_state.result = hit
    with st.spinner("Finding the series and pulling FRED data…"):
        try:
            from agent.prism_quick import ask
            st.session_state.quick = ask(q_text)
        except Exception as e:  # never block the page on the quick path
            st.session_state.quick = None
            st.error(f"Could not build the instant answer: {e}")

quick = st.session_state.get("quick")
if quick is not None and quick.question == question.strip():
    if quick.error:
        st.warning(quick.error)
    else:
        with st.container(border=True, key="instant"):
            v3.panel_title("Answer", f"{quick.window} · series: " + ", ".join(s_["id"] for s_ in quick.series),
                           ["rag", "mcp"])
            v3.kpi_strip(quick.kpis)
            left, right = st.columns([1.45, 1], gap="medium")
            with left:
                for pth in quick.charts:
                    st.image(pth, width="stretch")
            with right:
                ok, detail = quick.explanation_check
                theme.badge(bool(ok), "✓ Every number checked against FRED" if ok else "⚠ Check did not pass")
                body, refs = cited(quick.explanation)
                theme.html(body)
                theme.html('<div class="ex-src"><b>Sources (FRED)</b>' + "".join(
                    f"<div><sup>{i}</sup> {html.escape(r)}</div>" for i, r in enumerate(refs, 1)) + "</div>")
                st.caption(detail)
        if st.session_state.get("result") is None:
            if st.button("✦ Get Prism's full written analysis (AI agent, several minutes)", key="run_agent"):
                with st.status("Prism is writing the analysis…", expanded=False) as status:
                    def on_step(s):
                        status.write(common.step_label(s))
                    try:
                        st.session_state.result = run_question(question.strip(), model=model, use_cache=use_cache,
                                                               on_step=on_step)
                        status.update(label="Prism's analysis is ready", state="complete", expanded=False)
                    except Exception as e:  # Ollama down, MCP server crash
                        st.session_state.result = None
                        status.update(label="Prism could not finish", state="error")
                        st.error(f"{type(e).__name__}: {e}")

out = st.session_state.get("result")
if out is not None:
    theme.section('Prism\'s <span class="pc-grad">written analysis</span>', out.question)
    if out.error:
        st.error(out.error)
    else:
        common.run_kpis(out)
        left, right = st.columns([3, 2], gap="medium")
        with left:
            with st.container(border=True):
                if common.chart_paths(out):
                    common.chart(out)
                else:
                    st.info("No chart was produced.")
        with right:
            with st.container(border=True):
                common.verification_badge(out)
                st.markdown(out.answer.replace("$", r"\$"))
            with st.container(border=True):
                st.markdown("**Checks**")
                common.render_checks(out.verification or {})
        st.markdown("**FRED series used**")
        common.render_series(out)
        if out.from_answer_cache:
            st.caption(common.run_meta(out))
    with st.expander(f"Prism steps ({len(out.steps)})  ·  search, retries and checks"):
        common.render_steps(out.steps)

theme.section('How <span class="pc-grad">Precedent</span> works')
theme.cards([
    ("🔌", "ContextFabric", "Our MCP data layer: FRED exposed as five tools. Data stays in local handles; the model sees "
                             "summaries, never raw rows. Every response is cached in SQLite."),
    ("📚", "Knowledge-Grounded Generation", "Our RAG layer: a local index of Fed hiking and cutting cycles, NBER "
                               "recessions and a series glossary tells Prism which past windows to compare."),
    ("🛡️", "Prism, verified", "Before you see it, a separate check confirms chart units, date coverage, and "
                               "that every number traces to a FRED observation."),
])
