"""Navy + orange dashboard design (overrides the earlier violet theme in ui/theme.py).

Crisp panels with thin borders, small uppercase panel titles, a compact KPI strip
with range rings and sparklines, and an insights list with coloured edges.
Everything is local CSS/SVG; no external fonts or scripts.
"""
from __future__ import annotations

import streamlit as st

ORANGE = "#f97316"

CSS = """
<style>
:root {
  --bg: #070b16; --panel: #0f1729; --panel-2: #131d33; --line: #1e2a45; --line-2: #26344f;
  --text: #e2e8f0; --muted: #94a3b8; --dim: #64748b;
  --accent: #f97316; --accent-2: #fb923c; --accent-soft: rgba(249,115,22,.14);
  --good: #22c55e; --bad: #ef4444; --warn: #f59e0b; --info: #3b82f6;
  --grad: linear-gradient(100deg, #ea580c 0%, #f97316 45%, #fbbf24 100%);
}
[data-testid="stApp"] {
  background: radial-gradient(1100px 500px at 0% -10%, rgba(249,115,22,.07), transparent 60%),
              radial-gradient(900px 600px at 100% 0%, rgba(59,130,246,.06), transparent 60%), var(--bg) !important;
}
.block-container { padding-top: 1.4rem !important; max-width: 1480px !important; }
.pc-grad { background: var(--grad) !important; -webkit-background-clip: text !important; background-clip: text !important; }
h1, h2, h3, h4 { color: var(--text); }

/* ---------- sidebar ---------- */
[data-testid="stSidebar"] { background: #0a1020 !important; border-right: 1px solid var(--line) !important; }
[data-testid="stSidebarNav"] a { border-radius: 8px !important; padding: .55rem .8rem !important; margin: .1rem 0;
  color: var(--muted) !important; box-shadow: none !important; }
[data-testid="stSidebarNav"] a span { color: inherit !important; font-weight: 600; }
[data-testid="stSidebarNav"] a:hover { background: var(--panel-2) !important; color: var(--text) !important; }
[data-testid="stSidebarNav"] a[aria-current="page"] { background: var(--accent) !important; color: #fff !important;
  box-shadow: 0 4px 16px rgba(249,115,22,.35) !important; }
.lx-side-h { font-size: .7rem; font-weight: 800; letter-spacing: .14em; color: var(--dim); margin: 1.1rem 0 .4rem .2rem; }
[data-testid="stSidebar"] [data-testid="stExpander"] details { background: transparent !important; border: 1px solid var(--line) !important;
  border-radius: 8px !important; }
.lx-side-card { margin-top: 1.2rem; padding: .9rem 1rem; border-radius: 10px; background: var(--panel);
  border: 1px solid var(--line); }
.lx-side-card .t { font-size: .68rem; font-weight: 800; letter-spacing: .12em; color: var(--dim); }
.lx-side-card .v { font-size: 1.55rem; font-weight: 800; color: var(--text); margin: .2rem 0 .1rem; }
.lx-side-card .s { font-size: .78rem; color: var(--accent-2); font-weight: 650; }
.lx-side-card .bar { height: 6px; border-radius: 999px; background: #1e293b; margin: .6rem 0 .35rem; overflow: hidden; }
.lx-side-card .bar span { display: block; height: 100%; background: var(--accent); border-radius: 999px; }
.lx-side-card .f { font-size: .72rem; color: var(--dim); }

/* ---------- panels ---------- */
[data-testid="stVerticalBlockBorderWrapper"] { background: var(--panel) !important; border: 1px solid var(--line) !important;
  border-radius: 10px !important; backdrop-filter: none !important; box-shadow: none !important; }
.lx-ph { display: flex; flex-direction: column; gap: .3rem; margin-bottom: .5rem; }
.lx-ph .pc-badges { justify-content: flex-start; }
.lx-ph .t { font-size: .8rem; font-weight: 800; letter-spacing: .06em; text-transform: uppercase; color: var(--text); }
.lx-ph .s { font-size: .74rem; color: var(--muted); margin-top: .15rem; }
.pc-panel-head h4 { font-size: .8rem !important; font-weight: 800 !important; letter-spacing: .06em; text-transform: uppercase; }
.pc-panel-head p { font-size: .74rem !important; }
[data-testid="stImage"] img { border-radius: 6px !important; border: none !important; }
.pc-layer { border-radius: 6px !important; font-size: .62rem !important; padding: .15rem .45rem !important; }
.pc-layer.agent { background: var(--grad) !important; box-shadow: none !important; }

/* ---------- header bar ---------- */
.st-key-hdr { background: var(--panel) !important; border: 1px solid var(--line) !important; border-radius: 10px !important;
  padding: .7rem 1rem !important; margin-bottom: .2rem; }
.lx-title { font-size: 1.35rem; font-weight: 850; letter-spacing: .02em; text-transform: uppercase; color: var(--text); line-height: 1.15; }
.lx-sub { font-size: .78rem; color: var(--muted); margin-top: .15rem; }
.lx-sub b { color: var(--accent-2); font-weight: 700; }
.st-key-hdr .pc-globe-link svg { width: 58px; height: 58px; }
.st-key-hdr .pc-globe-link .lbl { font-size: .62rem; }

/* ---------- buttons ---------- */
[data-testid="stButton"] button[kind="primary"], button[data-testid="stBaseButton-primary"],
button[data-testid="stBaseButton-primaryFormSubmit"] {
  border-radius: 8px !important; border: 1px solid rgba(255,255,255,.25) !important;
  background: linear-gradient(180deg, rgba(255,255,255,.28) 0%, rgba(255,255,255,.06) 48%, rgba(255,255,255,0) 52%),
              linear-gradient(90deg, #ea580c, #f97316 50%, #fb923c) !important;
  box-shadow: 0 4px 18px rgba(249,115,22,.40), inset 0 1px 1px rgba(255,255,255,.55) !important; min-height: 2.6rem !important; }
[data-testid="stButton"] button[kind="primary"]:hover, button[data-testid="stBaseButton-primary"]:hover,
button[data-testid="stBaseButton-primaryFormSubmit"]:hover { transform: translateY(-1px) !important;
  box-shadow: 0 6px 24px rgba(249,115,22,.55), inset 0 1px 1px rgba(255,255,255,.65) !important; filter: none !important; }
[data-testid="stButton"] button[kind="secondary"], button[data-testid="stBaseButton-secondary"] {
  border-radius: 8px !important; border: 1px solid var(--line-2) !important; background: var(--panel-2) !important;
  box-shadow: none !important; min-height: 2.6rem !important; color: var(--text) !important; }
[data-testid="stButton"] button[kind="secondary"]:hover, button[data-testid="stBaseButton-secondary"]:hover {
  border-color: var(--accent) !important; background: #18233d !important; transform: none !important;
  box-shadow: 0 0 0 1px rgba(249,115,22,.25) !important; color: #fff !important; }
[data-testid="stButtonGroup"] button { border-radius: 7px !important; min-height: 2.1rem !important; padding: .2rem .75rem !important;
  background: var(--panel-2) !important; border: 1px solid var(--line-2) !important; color: var(--muted) !important; font-weight: 650; }
[data-testid="stButtonGroup"] button[aria-checked="true"], [data-testid="stButtonGroup"] button[kind*="Active"] {
  background: var(--accent) !important; color: #fff !important; border-color: var(--accent) !important;
  box-shadow: 0 2px 12px rgba(249,115,22,.4) !important; }
[data-testid="stTextArea"] textarea, [data-testid="stTextInput"] input { background: #0b1222 !important; }
[data-testid="stExpander"] details { background: var(--panel) !important; border: 1px solid var(--line) !important; border-radius: 10px !important; }
[data-testid="stChatInput"] { border-color: rgba(249,115,22,.5) !important; box-shadow: 0 0 24px rgba(249,115,22,.15) !important; }
[data-testid="stChatMessage"] { background: var(--panel) !important; border: 1px solid var(--line) !important; border-radius: 12px !important; }
[data-testid="stChatMessage"]:has([data-testid="stChatMessageAvatarUser"]) {
  background: linear-gradient(100deg, rgba(249,115,22,.18), rgba(251,191,36,.08)) !important; border-color: rgba(249,115,22,.35) !important; }
[data-testid="stChatMessageAvatarUser"] { background: var(--grad) !important; }
[data-testid="stDialog"] { background: #0c1324 !important; border: 1px solid var(--line-2) !important; border-radius: 14px !important;
  box-shadow: 0 30px 80px rgba(0,0,0,.6) !important; }
.st-key-ask { border-radius: 14px !important; border: 1px solid var(--line-2) !important; box-shadow: none !important;
  background: var(--panel) !important; }

/* older components, toned to the new look */
.pc-eyebrow { border-color: rgba(249,115,22,.35) !important; background: var(--accent-soft) !important; color: #fdba74 !important; }
.pc-dot { background: var(--accent) !important; box-shadow: 0 0 10px var(--accent) !important; }
.pc-card, .pc-kcard, .pc-ctx, .pc-passage, .pc-lcard { border-radius: 10px !important; }
.pc-card .ic, .pc-passage .rk { background: var(--grad) !important; box-shadow: none !important; }
.pc-bar > span, .pc-score > span { background: var(--accent) !important; }
.pc-src { background: rgba(249,115,22,.10) !important; border-color: rgba(249,115,22,.3) !important; color: #fed7aa !important; }
.pc-fresh { border-radius: 8px !important; background: var(--panel) !important; border-color: var(--line) !important; }
.pc-label-row h3 { font-size: .85rem !important; font-weight: 800 !important; letter-spacing: .08em; text-transform: uppercase; }
.pc-ctx .fact .now { background: var(--accent) !important; }
.pc-kcard::after, .pc-ctx { background: var(--panel) !important; }
.pc-kcard .ic { background: var(--panel-2) !important; box-shadow: none !important; border-color: var(--line-2) !important; }

/* ---------- KPI strip ---------- */
.lx-kpis { display: grid; grid-template-columns: repeat(5, minmax(0, 1fr)); gap: .75rem; margin: .7rem 0 .9rem; }
@media (max-width: 1100px) { .lx-kpis { grid-template-columns: repeat(2, minmax(0, 1fr)); } }
.lx-kpi { background: var(--panel); border: 1px solid var(--line); border-radius: 10px; padding: .75rem .85rem .7rem; min-width: 0; }
.lx-kpi .lab { font-size: .68rem; font-weight: 800; letter-spacing: .06em; text-transform: uppercase; color: var(--muted);
  line-height: 1.3; min-height: 2.6em; }
.lx-kpi .mid { display: flex; align-items: center; gap: .7rem; margin: .5rem 0 .35rem; }
.lx-kpi .ring { flex: 0 0 58px; width: 58px; height: 58px; }
.lx-kpi .val { font-size: 1.65rem; font-weight: 850; color: var(--text); letter-spacing: -.02em; line-height: 1; }
.lx-kpi .val small { font-size: .85rem; color: var(--muted); font-weight: 700; margin-left: .1rem; }
.lx-kpi .na { font-size: .9rem; color: var(--dim); font-weight: 700; }
.lx-kpi .spark { width: 100%; height: 26px; display: block; }
.lx-kpi .lohi { font-size: .7rem; color: var(--dim); margin-top: .25rem; white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }
.lx-kpi .lohi span { text-transform: uppercase; letter-spacing: .06em; font-weight: 800; margin-right: .2rem; }
.lx-kpi .lohi b { color: var(--muted); font-weight: 700; }
.lx-kpi .dl { font-size: .74rem; font-weight: 700; margin-top: .3rem; line-height: 1.35; }
.lx-kpi .dl.good { color: var(--good); } .lx-kpi .dl.bad { color: var(--bad); } .lx-kpi .dl.neutral { color: var(--muted); }

/* ---------- insights & alerts ---------- */
.lx-alert { border: 1px solid var(--line); border-left: 3px solid var(--info); border-radius: 8px; padding: .6rem .75rem;
  background: var(--panel-2); margin-bottom: .55rem; }
.lx-alert.bad { border-left-color: var(--bad); background: linear-gradient(90deg, rgba(239,68,68,.10), var(--panel-2) 40%); }
.lx-alert.good { border-left-color: var(--good); background: linear-gradient(90deg, rgba(34,197,94,.08), var(--panel-2) 40%); }
.lx-alert.warn { border-left-color: var(--warn); background: linear-gradient(90deg, rgba(245,158,11,.10), var(--panel-2) 40%); }
.lx-alert.info { border-left-color: var(--info); background: linear-gradient(90deg, rgba(59,130,246,.10), var(--panel-2) 40%); }
.lx-alert .hd { display: flex; justify-content: space-between; align-items: center; gap: .5rem; }
.lx-alert .ttl { font-size: .82rem; font-weight: 800; color: var(--text); }
.lx-alert.bad .ttl { color: #fca5a5; } .lx-alert.good .ttl { color: #86efac; } .lx-alert.warn .ttl { color: #fcd34d; }
.lx-alert.info .ttl { color: #93c5fd; }
.lx-alert .tag { font-size: .6rem; font-weight: 800; letter-spacing: .1em; color: var(--dim); }
.lx-alert .fact { font-size: .86rem; color: var(--text); font-weight: 650; margin: .2rem 0 .25rem; }
.lx-alert .note { font-size: .76rem; color: var(--muted); line-height: 1.45; }
.lx-alert .src { font-size: .68rem; color: #fdba74; margin-top: .3rem; white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }

/* compact sidebar nav */
[data-testid="stSidebarNav"] a { padding: .45rem .75rem !important; }
[data-testid="stSidebarNav"] a span { font-size: .95rem !important; }
/* header controls */
.st-key-hdr [data-testid="stButtonGroup"] button { padding: .15rem .5rem !important; min-height: 2rem !important; font-size: .85rem; }
.st-key-hdr [data-testid="stButton"] button { white-space: nowrap; padding-left: .6rem !important; padding-right: .6rem !important; }
.st-key-hdr [data-testid="stButton"] button p { white-space: nowrap; }
/* narrower inner widgets inside panels */
.pc-file { grid-template-columns: minmax(0,1fr) 70px 1.6rem !important; }
.pc-file .pc-bar { width: 70px !important; }
.pc-row .pc-bar { width: 90px !important; flex: 0 0 90px; }
.pc-row .tx .t1 { white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }

/* sidebar sections: Analysis in orange */
[data-testid="stNavSectionHeader"] { color: var(--accent) !important; font-size: .72rem !important; font-weight: 800 !important;
  letter-spacing: .14em !important; text-transform: uppercase; margin-top: .9rem !important; }
[data-testid="stNavSectionHeader"] span { color: var(--accent) !important; }
[data-testid="stSidebarNav"] a[href*="precedent-finder"] span, [data-testid="stSidebarNav"] a[href*="cycle-comparison"] span,
[data-testid="stSidebarNav"] a[href*="recession-signals"] span, [data-testid="stSidebarNav"] a[href*="lead-lag-lab"] span {
  color: #fb923c !important; }
[data-testid="stSidebarNav"] a[aria-current="page"] span { color: #fff !important; }
.ex-line { font-size: .95rem; line-height: 1.6; color: var(--text); margin: .55rem 0; }
.ex-ref { color: #fb923c; font-weight: 700; font-size: .62rem; margin-left: 1px; cursor: help; }
.ex-src { font-size: .72rem; color: #64748b; margin-top: .6rem; line-height: 1.5; max-height: 9rem; overflow-y: auto; }
.ex-src b { color: #94a3b8; display: block; margin-bottom: .15rem; }
.ex-cite { display: inline-block; font-size: .68rem; color: #94a3b8; background: #1e293b; border: 1px solid #334155;
  border-radius: 6px; padding: 0 .35rem; margin: 0 .1rem; white-space: nowrap; vertical-align: 1px; }
</style>
"""


def _esc(t) -> str:
    return str(t).replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;").replace('"', "&quot;")


def inject():
    st.markdown(CSS, unsafe_allow_html=True)


def html(markup: str):
    st.markdown(markup, unsafe_allow_html=True)


def panel_title(title: str, subtitle: str = "", layers=()):
    from ui.theme import layer_badges
    html(f'<div class="lx-ph"><div><div class="t">{_esc(title)}</div>'
         + (f'<div class="s">{_esc(subtitle)}</div>' if subtitle else "") + f"</div>{layer_badges(layers)}</div>")


RING_COLORS = ["#3b82f6", "#22c55e", "#f97316", "#a855f7", "#06b6d4"]


def _ring(frac: float | None, color: str, span: str = "selected range") -> str:
    if frac is None:
        return ""
    frac = max(0.0, min(1.0, frac))
    r, c = 23, 2 * 3.14159 * 23
    return (f'<svg class="ring" viewBox="0 0 58 58"><title>Latest value sits at {frac:.0%} of the way from the low to '
            f'the high of the {span} (0% = at the low, 100% = at the high)</title>'
            f'<circle cx="29" cy="29" r="{r}" fill="none" stroke="#1e293b" stroke-width="6"/>'
            f'<circle cx="29" cy="29" r="{r}" fill="none" stroke="{color}" stroke-width="6" stroke-linecap="round" '
            f'stroke-dasharray="{c * frac:.1f} {c:.1f}" transform="rotate(-90 29 29)"/>'
            f'<text x="29" y="33" text-anchor="middle" font-size="12" font-weight="800" fill="#e2e8f0">{frac:.0%}</text></svg>')


def _spark(values: list, color: str) -> str:
    if len(values) < 2:
        return ""
    lo, hi = min(values), max(values)
    span = (hi - lo) or 1.0
    n = len(values) - 1
    pts = " ".join(f"{i / n * 100:.2f},{24 - (v - lo) / span * 20:.2f}" for i, v in enumerate(values))
    return (f'<svg class="spark" viewBox="0 0 100 26" preserveAspectRatio="none"><polyline points="{pts}" fill="none" '
            f'stroke="{color}" stroke-width="1.6" vector-effect="non-scaling-stroke" stroke-linejoin="round"/></svg>')


def kpi_strip(kpis):
    arrows = {"up": "▲", "down": "▼", "flat": "●"}
    cards = []
    for i, k in enumerate(kpis):
        color = RING_COLORS[i % len(RING_COLORS)]
        if k.value == "—":
            mid = f'<div class="mid"><div class="na">{_esc(k.delta)}</div></div>'
            dl = ""
        else:
            span = getattr(k, "span", "") or "selected range"
            lohi = (f'<div class="lohi" title="Lowest and highest value over the {_esc(span)}"><span>{_esc(span)}</span> '
                    f'<b>{_esc(k.lo)}</b> – <b>{_esc(k.hi)}</b></div>' if getattr(k, "lo", "") else "")
            mid = (f'<div class="mid">{_ring(getattr(k, "ring", None), color, span)}'
                   f'<div class="val">{_esc(k.value)}<small>{_esc(k.unit)}</small></div></div>'
                   f'{_spark(getattr(k, "spark", []) or [], color)}{lohi}')
            dl = f'<div class="dl {k.tone}">{arrows[k.arrow]} {_esc(k.delta)}</div>'
        cards.append(f'<div class="lx-kpi" title="{_esc(k.cite)}"><div class="lab">{k.icon} {_esc(k.label)}</div>{mid}{dl}</div>')
    html(f'<div class="lx-kpis">{"".join(cards)}</div>')


def alerts(items):
    out = []
    for c in items:
        src = f'<div class="src">📚 {_esc(c["source"])} › {_esc(c["heading"])}</div>' if c.get("source") else ""
        note = f'<div class="note">{_esc(c["snippet"])}</div>' if c.get("snippet") else ""
        out.append(f'<div class="lx-alert {c.get("tone", "info")}" title="{_esc(c.get("cite", ""))}">'
                   f'<div class="hd"><span class="ttl">{c["icon"]} {_esc(c["label"])}</span><span class="tag">TODAY</span></div>'
                   f'<div class="fact">{_esc(c.get("fact", ""))}</div>{note}{src}</div>')
    html("".join(out))
