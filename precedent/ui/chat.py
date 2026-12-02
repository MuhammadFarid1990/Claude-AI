"""Chat page: a conversation with the agent.

Each message is a full agent run with the same local model, MCP tools,
recall() and verification as the Analyze page. Follow-ups see the earlier
answers and the data handles they produced (summaries only, never rows), so
"now do the same for payrolls" can reuse dates and data.
"""
from __future__ import annotations

import streamlit as st

from agent.runner import run_question
from ui import common

HISTORY_TURNS = 3  # earlier turns passed to the agent; older ones are dropped to keep context small

SUGGESTIONS = [
    "How did unemployment respond to the last three rate-hike cycles?",
    "Now do the same for payroll employment.",
    "Which FRED series measures core PCE inflation, and how often is it revised?",
]

model = common.sidebar_setup()
with st.sidebar:
    use_cache = st.checkbox("Reuse cached answers", value=True, key="chat_cache")
    if st.button("New conversation", width="stretch"):
        st.session_state.chat = []
        st.rerun()

st.title("Chat with Precedent")
st.caption("Ask, then follow up. Every reply goes through the FRED MCP tools and the same verification as "
           "the Analyze page. On a laptop CPU each reply can take 10-20 minutes.")

if "chat" not in st.session_state:
    st.session_state.chat = []


def render_reply(out):
    if out.error:
        st.error(out.error)
        return
    st.markdown(out.answer.replace("$", r"\$"))
    common.chart(out, width=640)
    common.verification_badge(out)
    st.caption(common.run_meta(out))
    with st.expander("Details: checks, FRED series and agent steps"):
        common.render_checks(out.verification or {})
        common.render_series(out)
        for s in out.steps:
            st.markdown(f"**{common.step_label(s)}**")
            common.render_step_body(s)


for turn in st.session_state.chat:
    with st.chat_message("user"):
        st.markdown(turn["question"])
    with st.chat_message("assistant"):
        render_reply(turn["out"])

if not st.session_state.chat:
    st.markdown("**Try:**")
    for s in SUGGESTIONS:
        st.markdown(f"- {s}")

prompt = st.chat_input("Ask about the US economy…")
if prompt:
    with st.chat_message("user"):
        st.markdown(prompt)
    history = [{"question": t["question"], "answer": t["out"].answer, "handles": t["out"].handles}
               for t in st.session_state.chat if not t["out"].error][-HISTORY_TURNS:]
    with st.chat_message("assistant"):
        with st.status("Working…", expanded=True) as status:
            def on_step(s):
                status.write(common.step_label(s))
            try:
                out = run_question(prompt, model=model, use_cache=use_cache, history=history,
                                   on_step=on_step, require_chart=False)
                status.update(label="Done", state="complete", expanded=False)
            except Exception as e:  # Ollama down, MCP server crash
                status.update(label="Failed", state="error")
                st.error(f"{type(e).__name__}: {e}")
                st.stop()
        render_reply(out)
    st.session_state.chat.append({"question": prompt, "out": out})
