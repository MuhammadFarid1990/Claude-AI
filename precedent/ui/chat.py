"""Chat page: a conversation with the agent, plus instant graphs.

- A normal message is a full agent run (same local model, MCP tools, recall()
  and verification as Analyze). Follow-ups see earlier answers and their data
  handles (summaries only), and any reply that uses data comes with its chart(s).
- A message starting with /chart pulls the named FRED series through the MCP
  server and plots them in seconds, with no model involved.
"""
from __future__ import annotations

import streamlit as st

from agent.quick import quick_chart
from agent.runner import run_question
from ui import common, theme

HISTORY_TURNS = 3  # earlier agent turns passed to the model; older ones are dropped to keep context small

GRAPH_CHIPS = [
    ("📈 Unemployment since 2000", "/chart UNRATE since 2000"),
    ("🔥 Core inflation: CPI vs PCE", "/chart CPILFESL, PCEPILFE yoy since 2019"),
    ("🏛️ Fed funds rate", "/chart FEDFUNDS since 1990"),
    ("〰️ 10y–2y yield spread", "/chart T10Y2Y since 1990"),
]
ASK_CHIPS = [
    ("📉 Hiking cycles & jobs", "How did unemployment respond to the last three rate-hike cycles?"),
    ("🔁 Same for payrolls", "Now do the same for payroll employment."),
]

theme.inject()
model, use_cache = common.sidebar_setup("Reuse cached answers", "chat_cache")
with st.sidebar:
    if st.button("✦ New conversation", width="stretch"):
        st.session_state.chat = []
        st.rerun()

if "chat" not in st.session_state:
    st.session_state.chat = []

theme.html("""
<div style="margin:.2rem 0 1rem">
  <span class="pc-eyebrow"><span class="pc-dot"></span>Chat</span>
  <h1 style="font-size:2.6rem;margin:.8rem 0 .4rem">Talk to the <span class="pc-grad">data.</span></h1>
  <p class="pc-muted" style="max-width:46rem;line-height:1.6">Ask a question and follow up. Every answer runs through
  ContextFabric and Knowledge-Grounded Generation, and Prism verifies it before you see it. Type <b>/chart</b> plus series ids or words
  (for example <code>/chart UNRATE, FEDFUNDS since 2007</code>) to pull a graph in seconds; add <b>yoy</b> for
  the 12-month percent change.</p>
</div>""")


def render_quick(q):
    if q.error:
        st.error(q.error)
        return
    for p in q.charts:
        st.image(p, width=720)
    for line in q.latest:
        st.markdown(f"- {line}")
    for n in q.notes:
        st.caption(n)
    with st.expander("Data table and series"):
        if q.table is not None:
            st.dataframe(q.table, width="stretch")
        common.render_series(q)
    st.caption(f"Pulled through ContextFabric in {q.elapsed_s}s · no model used")


def render_agent(out):
    if out.error:
        st.error(out.error)
        return
    common.verification_badge(out)
    st.markdown(out.answer.replace("$", r"\$"))
    common.chart(out, width=720)
    common.run_kpis(out)
    with st.expander("Details: checks, FRED series and Prism steps"):
        common.render_checks(out.verification or {})
        common.render_series(out)
        for s in out.steps:
            st.markdown(f"**{common.step_label(s)}**")
            common.render_step_body(s)


for turn in st.session_state.chat:
    with st.chat_message("user"):
        st.markdown(turn["question"])
    with st.chat_message("assistant"):
        (render_quick if turn["kind"] == "quick" else render_agent)(turn["out"])

if not st.session_state.chat:
    st.markdown("**Pull a graph instantly**")
    cols = st.columns(len(GRAPH_CHIPS))
    for c, (label, cmd) in zip(cols, GRAPH_CHIPS):
        if c.button(label, width="stretch", key=f"g_{cmd}"):
            st.session_state.pending = cmd
            st.rerun()
    st.markdown("**Or ask Prism**")
    cols = st.columns(len(ASK_CHIPS))
    for c, (label, q) in zip(cols, ASK_CHIPS):
        if c.button(label, width="stretch", key=f"a_{q}"):
            st.session_state.pending = q
            st.rerun()

prompt = st.chat_input("Ask about the US economy, or /chart UNRATE since 2000")
prompt = prompt or st.session_state.pop("pending", None)
if prompt:
    with st.chat_message("user"):
        st.markdown(prompt)
    with st.chat_message("assistant"):
        if prompt.strip().lower().startswith("/chart"):
            with st.spinner("Pulling from FRED through ContextFabric…"):
                q = quick_chart(prompt)
            render_quick(q)
            st.session_state.chat.append({"question": prompt, "kind": "quick", "out": q})
        else:
            history = [{"question": t["question"], "answer": t["out"].answer, "handles": t["out"].handles}
                       for t in st.session_state.chat if t["kind"] == "agent" and not t["out"].error][-HISTORY_TURNS:]
            with st.status("Prism is working… on a laptop CPU this can take 10-20 minutes", expanded=True) as status:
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
            render_agent(out)
            st.session_state.chat.append({"question": prompt, "kind": "agent", "out": out})
