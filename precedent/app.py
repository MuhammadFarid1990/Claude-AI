"""Precedent: Streamlit UI.

    streamlit run app.py
"""
from __future__ import annotations

import json
import urllib.request
from pathlib import Path

import pandas as pd
import streamlit as st

import config
from agent.runner import MAX_REVISION_STEPS, MAX_STEPS, run_question

PRESETS = [
    "How did unemployment respond to the last three rate-hike cycles?",
    "Is policy restrictive right now?",
    "How does this labor market compare to the one before the 2008 recession?",
    "What has core inflation done over the past two years?",
]

st.set_page_config(page_title="Precedent", layout="wide")


@st.cache_data(ttl=30)
def ollama_models() -> list[str] | None:
    try:
        with urllib.request.urlopen(f"{config.OLLAMA_BASE_URL}/api/tags", timeout=3) as r:
            return [m["name"] for m in json.loads(r.read()).get("models", [])]
    except Exception:
        return None


# ---------------- sidebar: setup status ----------------
with st.sidebar:
    st.header("Setup")
    key_ok = bool(config.fred_api_key())
    st.markdown(f"{'✅' if key_ok else '❌'} FRED_API_KEY")
    if not key_ok:
        st.caption("Get a free key at https://fredaccount.stlouisfed.org/apikeys and put it in .env. "
                   "Cached data still works without it.")
    models = ollama_models()
    if models is None:
        st.markdown(f"❌ Ollama at `{config.OLLAMA_BASE_URL}`")
        st.caption("Start Ollama, then: `ollama pull qwen2.5-coder:7b` and `ollama pull nomic-embed-text`.")
    else:
        for m in (config.OLLAMA_MODEL, config.OLLAMA_EMBED_MODEL):
            have = any(x == m or x.startswith(m + ":") or x == m + ":latest" for x in models)
            st.markdown(f"{'✅' if have else '❌'} `{m}`")
    st.divider()
    model = st.text_input("Reasoning model", value=config.OLLAMA_MODEL)
    use_cache = st.checkbox("Reuse cached answer if available", value=True)
    st.caption(f"Step cap: {MAX_STEPS} (+{MAX_REVISION_STEPS} for one revision after a failed check).")

# ---------------- question ----------------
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
    with st.spinner(f"Agent working with {model} (a 7B model on CPU can take several minutes)..."):
        try:
            st.session_state.result = run_question(question.strip(), model=model, use_cache=use_cache)
        except Exception as e:  # Ollama down, MCP server crash
            st.session_state.result = None
            st.error(f"{type(e).__name__}: {e}")

out = st.session_state.get("result")
if out is None:
    st.stop()

if out.error:
    st.error(out.error)
    if out.steps:
        st.subheader("Agent steps")
else:
    v = out.verification or {}
    badge = "✅ Verification passed" if v.get("passed") else "⚠️ Verification failed: treat with caution"
    meta = (f"{out.n_steps} steps · revised: {'yes' if out.revised else 'no'} · "
            f"FRED calls: {out.fred_calls.get('cache', 0)} from cache, {out.fred_calls.get('network', 0)} network"
            f"{', ' + str(out.fred_calls.get('stale-cache')) + ' stale' if out.fred_calls.get('stale-cache') else ''}"
            f" · {out.elapsed_s}s")
    if out.from_answer_cache:
        meta = "Served from answer cache (no model or FRED calls now). Original run: " + meta
    st.caption(meta)

    left, right = st.columns([3, 2])
    with left:
        if out.chart and Path(out.chart).exists():
            st.image(out.chart, width="stretch")
        else:
            st.info("No chart was produced.")
    with right:
        st.subheader("Answer")
        st.markdown(out.answer.replace("$", r"\$"))
        st.subheader("Verification")
        (st.success if v.get("passed") else st.warning)(badge)
        for c in v.get("checks", []):
            st.markdown(f"{'✅' if c['ok'] else '❌'} **{c['name']}**: {c['detail']}")

    st.subheader("FRED series used")
    if out.series:
        st.dataframe(pd.DataFrame(out.series).rename(columns={"id": "Series id", "title": "Title", "units": "Units",
                                                              "frequency": "Frequency"}),
                     hide_index=True, width="stretch")
    if out.recall_sources:
        st.caption("Knowledge notes consulted: " + ", ".join(out.recall_sources))
    st.subheader("Agent steps")


def step_label(s: dict) -> str:
    if s["phase"] == "check":
        rep = s["report"]
        return f"🔎 Check ({s['step']}): {'passed' if rep['passed'] else 'failed'}"
    tools = [t["tool"] for t in s.get("tool_calls", [])]
    failed = any(not t["ok"] for t in s.get("tool_calls", [])) or s.get("error")
    kind = "revision" if s["phase"] == "revision" else "step"
    what = ", ".join(dict.fromkeys(tools)) or "code"
    return f"{'↩️' if failed else '▶️'} {kind.title()} {s['step']}: {what}" + (" (error, retrying)" if failed else "")


for s in out.steps:
    with st.expander(step_label(s), expanded=False):
        if s["phase"] == "check":
            for c in s["report"]["checks"]:
                st.markdown(f"{'✅' if c['ok'] else '❌'} **{c['name']}**: {c['detail']}")
            continue
        for t in s.get("tool_calls", []):
            st.markdown(f"{'✅' if t['ok'] else '❌'} `{t['tool']}({json.dumps(t['args'], default=str)[:200]})` → "
                        f"{str(t['info'])[:400]}")
        if s.get("code"):
            st.code(s["code"], language="python")
        if s.get("observations"):
            st.text(s["observations"][:1500])
        if s.get("error"):
            st.error(s["error"][:1500])
