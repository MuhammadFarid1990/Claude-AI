"""Precedent's look: deep black-violet canvas, magenta/violet glow, glass cards.

Pure CSS injected into the page (no external fonts, images or scripts), so the
app stays fully local.
"""
from __future__ import annotations

import streamlit as st

CSS = """
<style>
:root {
  --bg: #07060d;
  --panel: rgba(22, 17, 40, 0.72);
  --panel-solid: #120f1f;
  --line: rgba(168, 85, 247, 0.22);
  --line-soft: rgba(255, 255, 255, 0.07);
  --text: #ece8fa;
  --muted: #a49cc4;
  --violet: #a855f7;
  --magenta: #d946ef;
  --pink: #ec4899;
  --cyan: #22d3ee;
  --grad: linear-gradient(100deg, #7c3aed 0%, #c026d3 55%, #ec4899 100%);
}
html, body, [data-testid="stApp"] {
  font-family: "Segoe UI", "Inter", "Helvetica Neue", Arial, sans-serif;
}
[data-testid="stApp"] {
  background:
    radial-gradient(900px 520px at 8% -8%, rgba(124, 58, 237, 0.30), transparent 60%),
    radial-gradient(700px 520px at 100% 0%, rgba(217, 70, 239, 0.16), transparent 60%),
    radial-gradient(900px 700px at 60% 120%, rgba(236, 72, 153, 0.12), transparent 60%),
    var(--bg);
  background-attachment: fixed;
}
[data-testid="stHeader"] { background: transparent; }
.block-container { padding-top: 2.2rem; max-width: 1240px; }

/* ---------- sidebar ---------- */
[data-testid="stSidebar"] {
  background: linear-gradient(180deg, rgba(20, 14, 38, 0.96), rgba(9, 7, 18, 0.98));
  border-right: 1px solid var(--line);
}
[data-testid="stSidebarNav"] a { border-radius: 10px; }
[data-testid="stSidebarNav"] a[aria-current="page"] {
  background: rgba(168, 85, 247, 0.16); box-shadow: inset 2px 0 0 var(--violet);
}

/* ---------- type ---------- */
h1, h2, h3 { letter-spacing: -0.02em; }
.pc-eyebrow {
  display: inline-flex; gap: .5rem; align-items: center; font-size: .78rem; font-weight: 600;
  letter-spacing: .14em; text-transform: uppercase; color: #d8b4fe;
  padding: .35rem .8rem; border: 1px solid var(--line); border-radius: 999px; background: rgba(168,85,247,.08);
}
.pc-dot { width: 7px; height: 7px; border-radius: 50%; background: var(--magenta); box-shadow: 0 0 10px var(--magenta); }
.pc-grad {
  background: var(--grad); -webkit-background-clip: text; background-clip: text; color: transparent;
}
.pc-muted { color: var(--muted); }

/* ---------- hero ---------- */
.pc-hero { display: flex; align-items: center; gap: 2rem; margin: .4rem 0 1.6rem; }
.pc-hero-text { flex: 1.25; }
.pc-hero h1 { font-size: 3.1rem; line-height: 1.08; font-weight: 750; margin: 1rem 0 .9rem; color: var(--text); }
.pc-hero p { font-size: 1.05rem; line-height: 1.6; color: var(--muted); max-width: 40rem; }
.pc-chips { display: flex; flex-wrap: wrap; gap: .55rem; margin-top: 1.2rem; }
.pc-chip {
  font-size: .82rem; color: var(--text); padding: .42rem .85rem; border-radius: 999px;
  background: rgba(255,255,255,.04); border: 1px solid var(--line-soft);
}
.pc-chip b { color: #e9d5ff; }
.pc-orb-wrap { flex: .9; display: flex; justify-content: center; align-items: center; min-height: 300px; position: relative; }
.pc-orb {
  width: 250px; height: 250px; border-radius: 50%; position: relative;
  background:
    radial-gradient(circle at 32% 28%, rgba(255,255,255,.85), rgba(255,255,255,0) 18%),
    radial-gradient(circle at 70% 75%, rgba(34,211,238,.55), rgba(34,211,238,0) 45%),
    conic-gradient(from 210deg, #4c1d95, #7c3aed, #c026d3, #ec4899, #22d3ee, #4c1d95);
  box-shadow: 0 0 80px rgba(192, 38, 211, .45), 0 0 160px rgba(124, 58, 237, .35), inset 0 0 60px rgba(0,0,0,.35);
  animation: pc-float 7s ease-in-out infinite, pc-hue 14s linear infinite;
}
.pc-ring {
  position: absolute; width: 360px; height: 120px; border-radius: 50%;
  border: 2px solid rgba(232, 121, 249, .55); transform: rotate(-18deg);
  box-shadow: 0 0 24px rgba(232,121,249,.35), inset 0 0 18px rgba(34,211,238,.25);
  animation: pc-spin 18s linear infinite;
}
.pc-ring.two { width: 300px; height: 300px; border-color: rgba(34,211,238,.25); transform: none; animation-duration: 30s; }
@keyframes pc-float { 0%,100% { transform: translateY(0) } 50% { transform: translateY(-14px) } }
@keyframes pc-hue { from { filter: hue-rotate(0deg) } to { filter: hue-rotate(40deg) } }
@keyframes pc-spin { from { transform: rotate(-18deg) } to { transform: rotate(342deg) } }
@media (max-width: 900px) { .pc-orb-wrap { display: none } .pc-hero h1 { font-size: 2.3rem } }

/* ---------- section headings & feature cards ---------- */
.pc-section { margin: 2.2rem 0 .9rem; }
.pc-section h2 { font-size: 1.7rem; font-weight: 700; margin: 0; color: var(--text); }
.pc-section p { color: var(--muted); margin: .35rem 0 0; }
.pc-cards { display: grid; grid-template-columns: repeat(3, 1fr); gap: 1rem; }
.pc-card {
  background: var(--panel); border: 1px solid var(--line-soft); border-radius: 18px; padding: 1.2rem 1.25rem;
  backdrop-filter: blur(12px); transition: border-color .2s, transform .2s, box-shadow .2s;
}
.pc-card:hover { border-color: var(--line); transform: translateY(-2px); box-shadow: 0 10px 40px rgba(124,58,237,.18); }
.pc-card .ic {
  width: 38px; height: 38px; border-radius: 11px; display: grid; place-items: center; font-size: 1.1rem;
  background: var(--grad); box-shadow: 0 0 18px rgba(192,38,211,.45); margin-bottom: .8rem;
}
.pc-card h4 { margin: 0 0 .35rem; font-size: 1.02rem; color: var(--text); }
.pc-card p { margin: 0; font-size: .9rem; line-height: 1.5; color: var(--muted); }
@media (max-width: 900px) { .pc-cards { grid-template-columns: 1fr } }

/* ---------- Streamlit widgets ---------- */
[data-testid="stButton"] button, [data-testid="stFormSubmitButton"] button {
  border-radius: 14px; border: 1px solid var(--line-soft); background: rgba(255,255,255,.035);
  color: var(--text); transition: all .2s; min-height: 3rem;
}
[data-testid="stButton"] button:hover {
  border-color: rgba(217,70,239,.6); background: rgba(168,85,247,.10); color: #fff;
  box-shadow: 0 0 22px rgba(168,85,247,.25);
}
[data-testid="stButton"] button[kind="primary"], button[data-testid="stBaseButton-primary"] {
  background: var(--grad); border: none; color: #fff; font-weight: 650; border-radius: 999px;
  padding: .55rem 1.8rem; box-shadow: 0 6px 28px rgba(192,38,211,.45);
}
[data-testid="stButton"] button[kind="primary"]:hover, button[data-testid="stBaseButton-primary"]:hover {
  filter: brightness(1.1); box-shadow: 0 8px 36px rgba(217,70,239,.6);
}
[data-testid="stTextArea"] textarea, [data-testid="stTextInput"] input {
  background: rgba(12, 9, 24, .8) !important; border-radius: 14px !important; color: var(--text) !important;
}
[data-testid="stTextArea"] > div > div, [data-testid="stTextInput"] > div > div { border-radius: 14px; border-color: var(--line); }
[data-testid="stExpander"] details {
  background: var(--panel); border: 1px solid var(--line-soft); border-radius: 14px;
}
[data-testid="stExpander"] summary:hover { color: #f0abfc; }
[data-testid="stImage"] img { border-radius: 16px; border: 1px solid var(--line-soft); }
[data-testid="stDataFrame"] { border-radius: 12px; overflow: hidden; }
[data-testid="stAlert"] { border-radius: 14px; }
[data-testid="stCode"] pre, .stCodeBlock pre { border-radius: 12px; }

/* bordered containers become glass panels */
[data-testid="stVerticalBlockBorderWrapper"] {
  background: var(--panel); border-color: var(--line) !important; border-radius: 20px !important; backdrop-filter: blur(12px);
}

/* ---------- chat ---------- */
[data-testid="stChatMessage"] {
  background: var(--panel); border: 1px solid var(--line-soft); border-radius: 18px; padding: 1rem 1.1rem;
}
[data-testid="stChatMessage"]:has([data-testid="stChatMessageAvatarUser"]) {
  background: linear-gradient(100deg, rgba(124,58,237,.30), rgba(192,38,211,.22));
  border-color: rgba(217,70,239,.35);
}
[data-testid="stChatMessageAvatarUser"] { background: var(--grad); }
[data-testid="stChatMessageAvatarAssistant"] { background: linear-gradient(135deg, #22d3ee, #7c3aed); }
[data-testid="stChatInput"] {
  border-radius: 18px; border: 1px solid rgba(217,70,239,.45);
  box-shadow: 0 0 30px rgba(168,85,247,.22); background: rgba(14, 10, 28, .95);
}
[data-testid="stBottom"] > div { background: transparent; }
[data-testid="stBottomBlockContainer"] { background: linear-gradient(180deg, rgba(7,6,13,0), rgba(7,6,13,.95) 40%); }

.pc-kpis { display: flex; gap: .7rem; flex-wrap: wrap; margin: .2rem 0 .9rem; }
.pc-kpi { padding: .55rem .9rem; border-radius: 12px; background: rgba(255,255,255,.04); border: 1px solid var(--line-soft); }
.pc-kpi .v { font-size: 1.05rem; font-weight: 700; color: var(--text); }
.pc-kpi .l { font-size: .72rem; text-transform: uppercase; letter-spacing: .1em; color: var(--muted); }
.pc-badge { display: inline-block; padding: .35rem .8rem; border-radius: 999px; font-weight: 650; font-size: .85rem; }
.pc-badge.ok { color: #86efac; background: rgba(34,197,94,.12); border: 1px solid rgba(34,197,94,.35); }
.pc-badge.warn { color: #fcd34d; background: rgba(245,158,11,.12); border: 1px solid rgba(245,158,11,.35); }
</style>
"""


def inject():
    st.markdown(CSS, unsafe_allow_html=True)


def html(markup: str):
    st.markdown(markup, unsafe_allow_html=True)


def hero(eyebrow: str, title_html: str, body: str, chips: list[str]):
    chips_html = "".join(f'<span class="pc-chip">{c}</span>' for c in chips)
    html(f"""
<div class="pc-hero">
  <div class="pc-hero-text">
    <span class="pc-eyebrow"><span class="pc-dot"></span>{eyebrow}</span>
    <h1>{title_html}</h1>
    <p>{body}</p>
    <div class="pc-chips">{chips_html}</div>
  </div>
  <div class="pc-orb-wrap"><div class="pc-ring two"></div><div class="pc-orb"></div><div class="pc-ring"></div></div>
</div>""")


def section(title_html: str, subtitle: str = ""):
    html(f'<div class="pc-section"><h2>{title_html}</h2>' + (f"<p>{subtitle}</p>" if subtitle else "") + "</div>")


def cards(items: list[tuple[str, str, str]]):
    body = "".join(f'<div class="pc-card"><div class="ic">{icon}</div><h4>{t}</h4><p>{d}</p></div>'
                   for icon, t, d in items)
    html(f'<div class="pc-cards">{body}</div>')


def kpis(items: list[tuple[str, str]]):
    html('<div class="pc-kpis">' + "".join(f'<div class="pc-kpi"><div class="v">{v}</div><div class="l">{l}</div></div>'
                                            for v, l in items) + "</div>")


def badge(ok: bool, text: str):
    html(f'<span class="pc-badge {"ok" if ok else "warn"}">{text}</span>')
