"""Rendering shared by the Analyze and Chat pages."""
from __future__ import annotations

import json
import urllib.request
from pathlib import Path

import pandas as pd
import streamlit as st

import config
from agent.runner import MAX_REVISION_STEPS, MAX_STEPS


@st.cache_data(ttl=30)
def ollama_models() -> list[str] | None:
    try:
        with urllib.request.urlopen(f"{config.OLLAMA_BASE_URL}/api/tags", timeout=3) as r:
            return [m["name"] for m in json.loads(r.read()).get("models", [])]
    except Exception:
        return None


def sidebar_setup(cache_label: str | None = None, cache_key: str = "use_cache") -> tuple[str, bool]:
    """Collapsed Setup section in the sidebar. Returns (reasoning model from .env, reuse-cache choice)."""
    from ui.theme import LAYER_NAMES
    model = config.OLLAMA_MODEL
    use_cache = True
    with st.sidebar:
        key_ok = bool(config.fred_api_key())
        models = ollama_models()
        have = {m: models is not None and any(x == m or x.startswith(m + ":") for x in models)
                for m in (config.OLLAMA_MODEL, config.OLLAMA_EMBED_MODEL)}
        all_ok = key_ok and all(have.values())
        st.markdown('<div class="lx-side-h">SYSTEM &amp; SETTINGS</div>', unsafe_allow_html=True)
        with st.expander(f"⚙️ Setup {'· all set' if all_ok else '· needs attention'}", expanded=False):
            st.markdown(f"{'✅' if key_ok else '❌'} FRED API key")
            if not key_ok:
                st.caption("Get a free key at https://fredaccount.stlouisfed.org/apikeys and put it in .env. "
                           "Cached data still works without it.")
            if models is None:
                st.markdown(f"❌ Ollama at `{config.OLLAMA_BASE_URL}`")
                st.caption("Start Ollama, then: `ollama pull qwen2.5-coder:7b` and `ollama pull nomic-embed-text`.")
            else:
                st.markdown(f"{'✅' if have[config.OLLAMA_MODEL] else '❌'} {LAYER_NAMES['agent']} model")
                st.markdown(f"{'✅' if have[config.OLLAMA_EMBED_MODEL] else '❌'} {LAYER_NAMES['rag']} embeddings")
            st.caption(f"Step cap: {MAX_STEPS} (+{MAX_REVISION_STEPS} for one revision after a failed check).")
            if cache_label:
                use_cache = st.checkbox(cache_label, value=True, key=cache_key)
        _status_card()
    return model, use_cache


def _status_card():
    """Bottom-of-sidebar card: how fresh the local data is and how much is served from cache."""
    from ui import dashboard_data as dd
    try:
        act = dd.data_activity()
        snap_age = dd.ago(act["last"])
    except Exception:
        return
    calls = act["calls"]
    total = sum(calls.values())
    hit = (calls.get("cache", 0) + calls.get("stale-cache", 0)) / total if total else 0.0
    st.markdown(
        f'<div class="lx-side-card"><div class="t">DATA STATUS</div><div class="v">{act["series"]} series</div>'
        f'<div class="s">stored locally · updated {snap_age}</div>'
        f'<div class="bar"><span style="width:{hit * 100:.0f}%"></span></div>'
        f'<div class="f">{hit:.0%} of FRED calls served from cache (24h)</div></div>', unsafe_allow_html=True)


def step_label(s: dict) -> str:
    if s["phase"] == "check":
        rep = s["report"]
        return f"🔎 Check ({s['step']}): {'passed' if rep['passed'] else 'failed'}"
    tools = [t["tool"] for t in s.get("tool_calls", [])]
    failed = any(not t["ok"] for t in s.get("tool_calls", [])) or s.get("error")
    kind = "revision" if s["phase"] == "revision" else "step"
    what = ", ".join(dict.fromkeys(tools)) or "code"
    return f"{'↩️' if failed else '▶️'} {kind.title()} {s['step']}: {what}" + (" (error, retrying)" if failed else "")


def render_step_body(s: dict):
    if s["phase"] == "check":
        render_checks(s["report"])
        return
    for t in s.get("tool_calls", []):
        st.markdown(f"{'✅' if t['ok'] else '❌'} `{t['tool']}({json.dumps(t['args'], default=str)[:200]})` → "
                    f"{str(t['info'])[:400]}")
    if s.get("code"):
        st.code(s["code"], language="python")
    if s.get("observations"):
        st.text(s["observations"][:1500])
    if s.get("error"):
        st.error(s["error"][:1500])


def render_steps(steps: list[dict]):
    for s in steps:
        with st.expander(step_label(s), expanded=False):
            render_step_body(s)


def render_checks(report: dict):
    for c in report.get("checks", []):
        st.markdown(f"{'✅' if c['ok'] else '❌'} **{c['name']}**: {c['detail']}")


def run_meta(out) -> str:
    calls = out.fred_calls or {}
    meta = (f"{out.n_steps} steps · revised: {'yes' if out.revised else 'no'} · "
            f"FRED calls: {calls.get('cache', 0)} from cache, {calls.get('network', 0)} network"
            f"{', ' + str(calls.get('stale-cache')) + ' stale' if calls.get('stale-cache') else ''}"
            f" · {out.elapsed_s}s")
    if out.from_answer_cache:
        meta = "Served from answer cache (no model or FRED calls now). Original run: " + meta
    return meta


def render_series(out):
    if out.series:
        st.dataframe(pd.DataFrame(out.series).rename(columns={"id": "Series id", "title": "Title", "units": "Units",
                                                              "frequency": "Frequency"}),
                     hide_index=True, width="stretch")
    if getattr(out, "recall_sources", None):
        st.caption("Knowledge notes consulted: " + ", ".join(out.recall_sources))


def verification_badge(out):
    from ui import theme
    ok = bool((out.verification or {}).get("passed"))
    theme.badge(ok, "✓ Verified against FRED" if ok else "⚠ Verification failed: treat with caution")


def chart_paths(out) -> list[str]:
    paths = list(getattr(out, "charts", None) or []) or ([out.chart] if out.chart else [])
    return [p for p in paths if p and Path(p).exists()]


def chart(out, width="stretch"):
    for p in chart_paths(out):
        st.image(p, width=width)


def run_kpis(out):
    from ui import theme
    calls = out.fred_calls or {}
    v = out.verification or {}
    theme.kpis([
        ("✓ passed" if v.get("passed") else "✗ failed", "verification"),
        (str(out.n_steps), "Prism steps" + (" · revised" if out.revised else "")),
        (f"{calls.get('cache', 0)}/{calls.get('cache', 0) + calls.get('network', 0)}", "FRED calls from cache"),
        ("cached" if out.from_answer_cache else f"{out.elapsed_s:.0f}s", "answer" if out.from_answer_cache else "run time"),
    ])


def layer_status(model: str):
    """The three layers with live status (shown on the Analyze page)."""
    from agent.runner import MAX_STEPS
    from ui import dashboard_data as dd
    from ui import theme
    N = theme.LAYER_NAMES
    snap = dd.snapshot()
    try:
        from knowledge.rag import Knowledge
        kb = Knowledge().stats()
    except Exception:
        kb = {}
    models = ollama_models()
    have = lambda m: models is not None and any(x == m or x.startswith(m + ":") for x in models)  # noqa: E731
    theme.layer_strip([
        ("rag", "📚", N["rag"], f"RAG layer · {kb.get('passages', 0)} note passages · {len(snap.series)} US series "
                                f"stored locally (updated {dd.ago(snap.version)})", have(config.OLLAMA_EMBED_MODEL)),
        ("mcp", "🔌", N["mcp"], "MCP data layer · 5 FRED tools · live pulls for Prism, Ask Prism and the World map",
         bool(config.fred_api_key())),
        ("agent", "✦", N["agent"], f"Agent layer · step cap {MAX_STEPS} · every answer verified"
                                   + ("" if have(model) else " · model not reachable"), have(model)),
    ])


def range_pills(key: str, options: list[str], default: str) -> str:
    """Range pills that always keep one range selected (clicking the active pill again does not clear it)."""
    last_key = f"{key}__last"
    st.session_state.setdefault(last_key, default)

    def keep():
        if st.session_state.get(key) is None:
            st.session_state[key] = st.session_state[last_key]
        st.session_state[last_key] = st.session_state[key]

    value = st.segmented_control("Range", options, default=st.session_state[last_key], key=key,
                                 label_visibility="collapsed", on_change=keep)
    return value or st.session_state[last_key]
