"""Analyze page: one question in, chart and cited explanation out."""
from __future__ import annotations

import streamlit as st

from agent.runner import run_question
from ui import common

PRESETS = [
    "How did unemployment respond to the last three rate-hike cycles?",
    "Is policy restrictive right now?",
    "How does this labor market compare to the one before the 2008 recession?",
    "What has core inflation done over the past two years?",
]

model = common.sidebar_setup()
with st.sidebar:
    use_cache = st.checkbox("Reuse cached answer if available", value=True)

st.title("Precedent")
st.caption("Macro questions answered from FRED, by comparing past episodes with now. "
           "Runs locally: FRED data, a local model, no hosted inference.")

if "question" not in st.session_state:
    st.session_state.question = PRESETS[0]
cols = st.columns(len(PRESETS))
for col, p in zip(cols, PRESETS):
    if col.button(p, width="stretch"):
        st.session_state.question = p

question = st.text_area("Question", key="question", height=80)
run = st.button("Run", type="primary", disabled=not question.strip())

if run:
    with st.status(f"Agent working with {model} (a 7B model on CPU can take 10-20 minutes)...",
                   expanded=True) as status:
        def on_step(s):
            status.write(common.step_label(s))
        try:
            st.session_state.result = run_question(question.strip(), model=model, use_cache=use_cache,
                                                   on_step=on_step)
            status.update(label="Done", state="complete", expanded=False)
        except Exception as e:  # Ollama down, MCP server crash
            st.session_state.result = None
            status.update(label="Failed", state="error")
            st.error(f"{type(e).__name__}: {e}")

out = st.session_state.get("result")
if out is None:
    st.stop()

if out.error:
    st.error(out.error)
else:
    st.caption(common.run_meta(out))
    left, right = st.columns([3, 2])
    with left:
        if out.chart:
            common.chart(out)
        else:
            st.info("No chart was produced.")
    with right:
        st.subheader("Answer")
        st.markdown(out.answer.replace("$", r"\$"))
        st.subheader("Verification")
        common.verification_badge(out)
        common.render_checks(out.verification or {})
    st.subheader("FRED series used")
    common.render_series(out)
st.subheader("Agent steps")
common.render_steps(out.steps)
