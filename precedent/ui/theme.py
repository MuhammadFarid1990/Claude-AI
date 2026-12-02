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
/* Fonts already on the machine (no downloads): Aptos ships with Microsoft Office,
   Segoe UI Variable with Windows 11; the rest are fallbacks for other systems. */
:root {
  --font-body: "Aptos", "Segoe UI Variable Text", "Segoe UI Variable", "Segoe UI", "Inter", system-ui,
               -apple-system, "Helvetica Neue", Arial, sans-serif;
  --font-display: "Aptos Display", "Aptos", "Segoe UI Variable Display", "Segoe UI Variable", "Segoe UI", "Inter",
                  system-ui, -apple-system, "Helvetica Neue", Arial, sans-serif;
}
html { font-size: 17px; }
html, body, [data-testid="stApp"], [data-testid="stSidebar"], [data-testid="stMarkdownContainer"],
[data-testid="stWidgetLabel"], [data-testid="stCaptionContainer"], button, input, textarea,
.pc-hero, .pc-card, .pc-kcard, .pc-ctx, .pc-row, .pc-passage, .pc-lcard {
  font-family: var(--font-body);
}
h1, h2, h3, h4, .pc-dash-title, .pc-hero h1, .pc-section h2, .pc-label-row h3, .pc-kcard .val, .pc-lcard .nm {
  font-family: var(--font-display);
}
[data-testid="stMarkdownContainer"] p, [data-testid="stMarkdownContainer"] li { font-size: 1.02rem; line-height: 1.6; }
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
  display: inline-flex; gap: .5rem; align-items: center; font-size: .86rem; font-weight: 600;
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
  font-size: .9rem; color: var(--text); padding: .42rem .85rem; border-radius: 999px;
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
.pc-card p { margin: 0; font-size: .97rem; line-height: 1.5; color: var(--muted); }
@media (max-width: 900px) { .pc-cards { grid-template-columns: 1fr } }

/* ---------- Streamlit widgets ---------- */
/* secondary buttons: bubbly glass pills with a gradient rim */
[data-testid="stButton"] button[kind="secondary"], button[data-testid="stBaseButton-secondary"] {
  border-radius: 999px; min-height: 3.1rem; padding: .55rem 1.3rem; color: var(--text); font-weight: 550;
  border: 1px solid transparent;
  background:
    linear-gradient(180deg, rgba(255,255,255,.07), rgba(255,255,255,0) 60%) padding-box,
    linear-gradient(#110c20, #110c20) padding-box,
    linear-gradient(90deg, rgba(61,107,255,.55), rgba(168,85,247,.55), rgba(255,95,158,.55)) border-box;
  box-shadow: 0 4px 18px rgba(0,0,0,.35), inset 0 1px 0 rgba(255,255,255,.08);
  transition: transform .18s ease, box-shadow .18s ease, background .18s ease;
}
[data-testid="stButton"] button[kind="secondary"]:hover, button[data-testid="stBaseButton-secondary"]:hover {
  transform: translateY(-2px); color: #fff;
  background:
    linear-gradient(180deg, rgba(255,255,255,.12), rgba(255,255,255,0) 60%) padding-box,
    linear-gradient(90deg, rgba(61,107,255,.22), rgba(168,85,247,.22), rgba(255,95,158,.22)) padding-box,
    linear-gradient(90deg, #3d6bff, #a855f7, #ff5f9e) border-box;
  box-shadow: 0 0 22px rgba(168,85,247,.45), 0 0 34px rgba(255,95,158,.25);
}
/* primary buttons: glossy gradient "AI" pill */
[data-testid="stButton"] button[kind="primary"], button[data-testid="stBaseButton-primary"],
button[data-testid="stBaseButton-primaryFormSubmit"] {
  border-radius: 999px; min-height: 3rem; padding: .6rem 1.9rem; color: #fff; font-weight: 700;
  letter-spacing: .01em; text-shadow: 0 1px 2px rgba(30,0,60,.45);
  border: 1px solid rgba(255,255,255,.38);
  background:
    linear-gradient(180deg, rgba(255,255,255,.42) 0%, rgba(255,255,255,.10) 46%, rgba(255,255,255,0) 54%),
    linear-gradient(90deg, #3d6bff 0%, #7b3dff 38%, #d63dff 66%, #ff5f9e 86%, #ff9a3d 100%);
  box-shadow:
    0 0 20px rgba(214,61,255,.55), 0 6px 26px rgba(61,107,255,.40), 0 10px 34px rgba(255,95,158,.28),
    inset 0 -8px 14px rgba(40,0,90,.35), inset 0 1px 1px rgba(255,255,255,.75);
  transition: transform .18s ease, box-shadow .18s ease, filter .18s ease;
}
[data-testid="stButton"] button[kind="primary"]:hover, button[data-testid="stBaseButton-primary"]:hover,
button[data-testid="stBaseButton-primaryFormSubmit"]:hover {
  transform: translateY(-2px) scale(1.02); filter: saturate(1.15) brightness(1.06);
  box-shadow:
    0 0 30px rgba(214,61,255,.75), 0 8px 34px rgba(61,107,255,.55), 0 12px 40px rgba(255,95,158,.38),
    inset 0 -8px 14px rgba(40,0,90,.35), inset 0 1px 1px rgba(255,255,255,.85);
}
[data-testid="stButton"] button:disabled { opacity: .45; filter: grayscale(.3); transform: none; }

/* the question bubble on Analyze */
.st-key-ask {
  border-radius: 30px !important; padding: 1.1rem 1.2rem .9rem !important;
  border: 1px solid transparent !important;
  background:
    radial-gradient(600px 160px at 15% 0%, rgba(124,58,237,.20), transparent 70%) padding-box,
    linear-gradient(#0f0b1d, #0f0b1d) padding-box,
    linear-gradient(110deg, rgba(61,107,255,.7), rgba(168,85,247,.7), rgba(255,95,158,.7)) border-box !important;
  box-shadow: 0 0 40px rgba(168,85,247,.18), 0 20px 50px rgba(0,0,0,.45);
}
.st-key-ask textarea { border-radius: 22px !important; font-size: 1.02rem !important; padding: .9rem 1.1rem !important; }
.st-key-ask [data-testid="stTextArea"] > div > div { border-radius: 22px !important; }
.st-key-ask [data-testid="stTextArea"] > div > div:focus-within {
  border-color: #c084fc !important; box-shadow: 0 0 0 3px rgba(192,132,252,.18), 0 0 26px rgba(168,85,247,.3);
}
.st-key-presets [data-testid="stButton"] button { justify-content: flex-start; text-align: left; }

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
.pc-kpi .l { font-size: .8rem; text-transform: uppercase; letter-spacing: .1em; color: var(--muted); }
.pc-badge { display: inline-block; padding: .35rem .8rem; border-radius: 999px; font-weight: 650; font-size: .85rem; }
.pc-badge.ok { color: #86efac; background: rgba(34,197,94,.12); border: 1px solid rgba(34,197,94,.35); }
.pc-badge.warn { color: #fcd34d; background: rgba(245,158,11,.12); border: 1px solid rgba(245,158,11,.35); }

/* ---------- dashboard ---------- */
.pc-dash-title { font-size: 2rem; font-weight: 750; letter-spacing: -.02em; color: var(--text); }
.pc-asof { color: var(--muted); font-size: .88rem; margin: .4rem 0 1.2rem; }
.pc-kpi-grid { display: grid; grid-template-columns: repeat(5, minmax(0, 1fr)); gap: 1rem; margin-top: 1.2rem; }
@media (max-width: 1100px) { .pc-kpi-grid { grid-template-columns: repeat(2, 1fr) } }
.pc-kcard {
  position: relative; padding: 1.05rem 1.1rem 1rem; border-radius: 20px; background: var(--panel);
  border: 1px solid var(--line-soft); backdrop-filter: blur(12px); overflow: hidden;
  transition: transform .18s, border-color .18s, box-shadow .18s;
}
.pc-kcard:hover { transform: translateY(-3px); border-color: var(--line); box-shadow: 0 12px 40px rgba(124,58,237,.22); }
.pc-kcard::after {
  content: ""; position: absolute; right: -40px; top: -40px; width: 120px; height: 120px; border-radius: 50%;
  background: radial-gradient(circle, rgba(168,85,247,.22), transparent 70%);
}
.pc-kcard .lab { font-size: .86rem; color: var(--muted); line-height: 1.3; min-height: 2.2em; word-break: normal; overflow-wrap: normal; hyphens: none; }
.pc-kcard .val { font-size: 1.85rem; font-weight: 750; color: var(--text); margin: .35rem 0 .45rem; letter-spacing: -.02em; }
.pc-kcard .val small { font-size: .95rem; color: var(--muted); font-weight: 600; margin-left: .15rem; }
.pc-kcard .ic {
  position: absolute; right: .8rem; top: 3.05rem; width: 34px; height: 34px; border-radius: 11px; font-size: 1rem;
  display: grid; place-items: center; font-size: 1.15rem; z-index: 1;
  background: linear-gradient(145deg, rgba(61,107,255,.35), rgba(214,61,255,.35));
  border: 1px solid rgba(255,255,255,.12); box-shadow: inset 0 1px 0 rgba(255,255,255,.2), 0 0 16px rgba(168,85,247,.3);
}
.pc-kcard .dl { font-size: .86rem; font-weight: 600; display: flex; gap: .3rem; align-items: center; }
.pc-kcard .dl.good { color: #4ade80; } .pc-kcard .dl.bad { color: #fb7185; } .pc-kcard .dl.neutral { color: var(--muted); }
.pc-panel-head h4 { margin: 0; font-size: 1.02rem; color: var(--text); }
.pc-panel-head p { margin: .2rem 0 .6rem; font-size: .88rem; color: var(--muted); }
.pc-row { display: flex; align-items: center; gap: .85rem; padding: .7rem 0; border-bottom: 1px solid var(--line-soft); }
.pc-row:last-child { border-bottom: none; }
.pc-row .av {
  width: 36px; height: 36px; flex: 0 0 36px; border-radius: 12px; display: grid; place-items: center; font-weight: 800;
  background: rgba(255,255,255,.05); border: 1px solid var(--line-soft);
}
.pc-row .av.good { color: #4ade80; background: rgba(34,197,94,.10); border-color: rgba(34,197,94,.3); }
.pc-row .av.bad { color: #fbbf24; background: rgba(245,158,11,.10); border-color: rgba(245,158,11,.3); }
.pc-row .tx { flex: 1; min-width: 0; }
.pc-row .t1 { color: var(--text); font-size: .97rem; white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }
.pc-row .t2 { color: var(--muted); font-size: .84rem; }
.pc-row .rt { color: var(--muted); font-size: .84rem; white-space: nowrap; }
.pc-bar { height: 7px; border-radius: 999px; background: rgba(255,255,255,.07); width: 140px; overflow: hidden; }
.pc-bar > span { display: block; height: 100%; border-radius: 999px; background: linear-gradient(90deg, #3d6bff, #a855f7, #ff5f9e); }

/* ---------- layers ---------- */
.pc-layer { display: inline-flex; align-items: center; gap: .3rem; font-size: .72rem; font-weight: 750;
  letter-spacing: .09em; text-transform: uppercase; padding: .2rem .6rem; border-radius: 999px; white-space: nowrap; }
.pc-layer.mcp { color: #67e8f9; background: rgba(34,211,238,.10); border: 1px solid rgba(34,211,238,.35); }
.pc-layer.rag { color: #d8b4fe; background: rgba(168,85,247,.12); border: 1px solid rgba(168,85,247,.40); }
.pc-layer.agent { color: #fff; border: 1px solid rgba(255,255,255,.3);
  background: linear-gradient(90deg, #3d6bff, #a855f7, #ff5f9e); box-shadow: 0 0 12px rgba(214,61,255,.4); }
.pc-head-row { display: flex; justify-content: space-between; align-items: flex-start; gap: .6rem; }
.pc-badges { display: flex; gap: .35rem; flex-wrap: wrap; justify-content: flex-end; }
.pc-label-row { display: flex; align-items: center; gap: .7rem; margin: 1.6rem 0 .7rem; }
.pc-label-row h3 { margin: 0; font-size: 1.15rem; color: var(--text); font-weight: 700; }
.pc-label-row .ln { flex: 1; height: 1px; background: linear-gradient(90deg, var(--line), transparent); }

.pc-strip { display: grid; grid-template-columns: repeat(3, 1fr); gap: 1rem; margin-top: 1.1rem; }
@media (max-width: 1000px) { .pc-strip { grid-template-columns: 1fr } }
.pc-lcard { position: relative; display: flex; gap: .9rem; align-items: center; padding: .95rem 1.1rem; border-radius: 22px;
  border: 1px solid transparent; overflow: hidden;
  background: linear-gradient(rgba(16,12,30,.92), rgba(16,12,30,.92)) padding-box, var(--rim) border-box; }
.pc-lcard.mcp { --rim: linear-gradient(120deg, rgba(34,211,238,.65), rgba(34,211,238,.08)); }
.pc-lcard.rag { --rim: linear-gradient(120deg, rgba(168,85,247,.75), rgba(168,85,247,.08)); }
.pc-lcard.agent { --rim: linear-gradient(120deg, #3d6bff, #d63dff, #ff5f9e); }
.pc-lcard .orb { width: 46px; height: 46px; flex: 0 0 46px; border-radius: 50%; display: grid; place-items: center; font-size: 1.25rem;
  box-shadow: inset 0 2px 6px rgba(255,255,255,.35), inset 0 -6px 12px rgba(0,0,0,.35); }
.pc-lcard.mcp .orb { background: radial-gradient(circle at 35% 30%, #a5f3fc, #0891b2 70%); box-shadow: 0 0 18px rgba(34,211,238,.45), inset 0 2px 6px rgba(255,255,255,.4); }
.pc-lcard.rag .orb { background: radial-gradient(circle at 35% 30%, #e9d5ff, #7c3aed 70%); box-shadow: 0 0 18px rgba(168,85,247,.5), inset 0 2px 6px rgba(255,255,255,.4); }
.pc-lcard.agent .orb { background: radial-gradient(circle at 35% 30%, #fbcfe8, #c026d3 55%, #3d6bff 100%); box-shadow: 0 0 20px rgba(214,61,255,.55), inset 0 2px 6px rgba(255,255,255,.4); }
.pc-lcard .nm { font-weight: 700; color: var(--text); font-size: .98rem; display: flex; align-items: center; gap: .45rem; }
.pc-lcard .ds { color: var(--muted); font-size: .88rem; margin-top: .15rem; line-height: 1.4; }
.pc-status { width: 8px; height: 8px; border-radius: 50%; display: inline-block; }
.pc-status.on { background: #4ade80; box-shadow: 0 0 8px #4ade80; } .pc-status.off { background: #fbbf24; box-shadow: 0 0 8px #fbbf24; }

.pc-ctx-grid { display: grid; grid-template-columns: repeat(auto-fit, minmax(290px, 1fr)); gap: 1rem; }

.pc-ctx { min-width: 0; display: flex; flex-direction: column; gap: .55rem; padding: 1rem 1.05rem; border-radius: 20px;
  background: linear-gradient(180deg, rgba(124,58,237,.12), rgba(16,12,30,.85) 45%); border: 1px solid rgba(168,85,247,.22);
  transition: transform .18s, box-shadow .18s, border-color .18s; }
.pc-ctx:hover { transform: translateY(-3px); border-color: rgba(168,85,247,.55); box-shadow: 0 12px 36px rgba(124,58,237,.25); }
.pc-ctx .hd { display: flex; align-items: center; gap: .5rem; font-weight: 700; color: var(--text); font-size: .95rem; }
.pc-ctx .q { font-size: .8rem; color: #c4b5fd; font-style: italic; line-height: 1.35; }
.pc-ctx .tx { font-size: .9rem; color: #d6d1ea; line-height: 1.5; flex: 1; }
.pc-src { display: inline-flex; align-items: center; gap: .35rem; max-width: 100%; font-size: .77rem; color: #e9d5ff;
  padding: .25rem .6rem; border-radius: 999px; background: rgba(168,85,247,.14); border: 1px solid rgba(168,85,247,.3);
  white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }
.pc-score { height: 4px; border-radius: 999px; background: rgba(255,255,255,.07); overflow: hidden; }
.pc-score > span { display: block; height: 100%; background: linear-gradient(90deg, #7c3aed, #d946ef); border-radius: 999px; }

.pc-file { display: grid; grid-template-columns: 1fr 120px 2.2rem; align-items: center; gap: .7rem; padding: .45rem 0; font-size: .92rem; }
.pc-file .fn { color: var(--text); white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }
.pc-file .n { color: var(--muted); text-align: right; font-size: .86rem; }
.pc-passage { padding: .85rem 1rem; border-radius: 18px; margin-top: .7rem; background: rgba(255,255,255,.03);
  border: 1px solid var(--line-soft); }
.pc-passage .top { display: flex; align-items: center; gap: .55rem; margin-bottom: .45rem; }
.pc-passage .rk { width: 24px; height: 24px; border-radius: 50%; display: grid; place-items: center; font-size: .8rem; font-weight: 800;
  color: #fff; background: linear-gradient(135deg, #3d6bff, #d63dff); flex: 0 0 24px; }
.pc-passage .sc { margin-left: auto; font-size: .8rem; color: var(--muted); }
.pc-passage .tx { font-size: .94rem; color: #d6d1ea; line-height: 1.55; }
.st-key-asknotes [data-testid="stForm"] { border: none; padding: 0; }
.st-key-asknotes input { border-radius: 999px !important; padding-left: 1.1rem !important; }
.st-key-asknotes button { padding: .55rem .9rem !important; min-height: 2.7rem !important; }

/* ---------- Ask Prism pop-up ---------- */
[data-testid="stDialog"] {
  background: linear-gradient(180deg, rgba(22,16,42,.98), rgba(10,8,20,.98)) !important;
  border: 1px solid rgba(168,85,247,.35) !important; border-radius: 26px !important;
  box-shadow: 0 0 60px rgba(124,58,237,.35), 0 30px 80px rgba(0,0,0,.6) !important;
}
.pc-trace { display: flex; align-items: center; gap: .45rem; flex-wrap: wrap; margin: .2rem 0 .4rem; }
.pc-arrow { color: var(--muted); font-size: .85rem; }
.pc-took { margin-left: auto; color: var(--muted); font-size: .86rem; }
.st-key-prism_ask input { border-radius: 999px !important; padding-left: 1.1rem !important; font-size: 1rem !important; }
.st-key-prism_ask button { padding: .55rem .9rem !important; }
[data-testid="stSegmentedControl"] button, [data-testid="stButtonGroup"] button {
  border-radius: 999px !important; min-height: 2.3rem; padding: .3rem 1rem;
}
[data-testid="stButtonGroup"] button[aria-checked="true"], [data-testid="stButtonGroup"] button[kind*="Active"] {
  background: linear-gradient(90deg, #3d6bff, #a855f7, #ff5f9e) !important; color: #fff !important; border: none !important;
  box-shadow: 0 0 16px rgba(214,61,255,.45);
}

.pc-ctx .fact { font-size: .92rem; color: #fff; font-weight: 650; line-height: 1.4; padding: .5rem .65rem;
  border-radius: 12px; background: rgba(255,255,255,.05); border: 1px solid rgba(255,255,255,.08); }
.pc-ctx .fact .now { display: inline-block; font-size: .68rem; letter-spacing: .1em; text-transform: uppercase;
  font-weight: 800; color: #fff; padding: .08rem .45rem; margin-right: .4rem; border-radius: 999px;
  background: linear-gradient(90deg, #3d6bff, #d63dff); vertical-align: 1px; }
.pc-fresh { display: inline-flex; align-items: center; gap: .5rem; font-size: .86rem; color: var(--muted);
  padding: .35rem .8rem; border-radius: 999px; background: rgba(255,255,255,.04); border: 1px solid var(--line-soft); }
.pc-fresh.busy { color: #fde68a; border-color: rgba(245,158,11,.35); }

/* ---------- glowing globe link ---------- */
.pc-globe-link { display: flex; flex-direction: column; align-items: center; gap: .1rem; text-decoration: none !important;
  color: var(--text) !important; cursor: pointer; }
.pc-globe-link svg { width: 104px; height: 104px; overflow: visible;
  filter: drop-shadow(0 0 6px rgba(34,211,238,.85)) drop-shadow(0 0 18px rgba(34,211,238,.45)) drop-shadow(0 0 26px rgba(217,70,239,.35));
  transition: transform .25s ease, filter .25s ease; animation: pc-globe-float 5s ease-in-out infinite; }
.pc-globe-link:hover svg { transform: scale(1.08);
  filter: drop-shadow(0 0 8px rgba(34,211,238,1)) drop-shadow(0 0 26px rgba(34,211,238,.6)) drop-shadow(0 0 36px rgba(217,70,239,.55)); }
.pc-globe-link .lbl { font-size: .78rem; font-weight: 750; letter-spacing: .14em; text-transform: uppercase;
  background: linear-gradient(90deg, #67e8f9, #e879f9); -webkit-background-clip: text; background-clip: text; color: transparent; }
@keyframes pc-globe-float { 0%,100% { transform: translateY(0) } 50% { transform: translateY(-3px) } }
.pc-globe-link:hover svg { animation-play-state: paused; }
.pc-world-title { font-size: 2rem; font-weight: 750; letter-spacing: -.02em; }
.pc-na { display: grid; place-items: center; min-height: 220px; color: var(--muted); font-size: .95rem;
  border: 1px dashed var(--line-soft); border-radius: 14px; }
.pc-kpi-grid.pc-kpi-col { grid-template-columns: 1fr; gap: .75rem; margin-top: .2rem; }
.pc-kpi-col .pc-kcard { padding: .85rem 1rem .8rem; }
.pc-kpi-col .pc-kcard .lab { min-height: 0; }
.pc-kpi-col .pc-kcard .val { margin: .25rem 0 .3rem; }
.pc-kpi-col .pc-kcard .ic { top: 1.9rem; }
.st-key-presets [data-testid="stButton"] button { height: auto; min-height: 3.1rem; }
.st-key-presets [data-testid="stButton"] button p { white-space: normal; text-align: left; line-height: 1.35; }
</style>
"""


def inject():
    from ui import theme_v3
    st.markdown(CSS, unsafe_allow_html=True)
    theme_v3.inject()  # navy + orange design on top of the base styles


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


def kpi_cards(kpis, vertical: bool = False):
    arrows = {"up": "▲", "down": "▼", "flat": "●"}
    cards = "".join(
        f'<div class="pc-kcard" title="{k.cite}"><div class="ic">{k.icon}</div><div class="lab">{k.label}</div>'
        f'<div class="val">{k.value}<small>{k.unit}</small></div>'
        f'<div class="dl {k.tone}">{arrows[k.arrow]} {k.delta}</div></div>'
        for k in kpis)
    html(f'<div class="pc-kpi-grid{" pc-kpi-col" if vertical else ""}">{cards}</div>')


# Display names of the three layers (code keeps the technical names mcp / rag / agent).
LAYER_NAMES = {"mcp": "ContextFabric", "rag": "Knowledge-Grounded Generation", "agent": "Prism"}
LAYER_TEXT = {"mcp": "ContextFabric", "rag": "Knowledge-Grounded Generation", "agent": "✦ Prism"}


def layer_badges(layers) -> str:
    return '<div class="pc-badges">' + "".join(f'<span class="pc-layer {l}">{LAYER_TEXT[l]}</span>'
                                               for l in layers) + "</div>"


def panel_head(title: str, subtitle: str = "", layers=()):
    html(f'<div class="pc-panel-head"><div class="pc-head-row"><h4>{title}</h4>{layer_badges(layers)}</div>'
         + (f"<p>{subtitle}</p>" if subtitle else "") + "</div>")


def label_row(title: str, layers=()):
    html(f'<div class="pc-label-row"><h3>{title}</h3>{layer_badges(layers)}<div class="ln"></div></div>')


def layer_strip(items):
    """items: (kind, icon, name, description, online)."""
    html('<div class="pc-strip">' + "".join(
        f'<div class="pc-lcard {k}"><div class="orb">{ic}</div><div><div class="nm">{nm}'
        f'<span class="pc-status {"on" if on else "off"}" title="{"online" if on else "offline"}"></span></div>'
        f'<div class="ds">{ds}</div></div></div>' for k, ic, nm, ds, on in items) + "</div>")


def context_cards(items):
    def card(c):
        src = (f'<span class="pc-src" title="{_esc(c["source"])} › {_esc(c["heading"])}">📚 {_esc(c["source"])} › '
               f'{_esc(c["heading"])}</span><div class="pc-score" title="similarity {c["score"]}"><span style="width:'
               f'{max(0, min(1, c["score"])) * 100:.0f}%"></span></div>') if c.get("source") else ""
        body = f'<div class="tx">{_esc(c["snippet"])}</div>' if c.get("snippet") else '<div class="tx"></div>'
        return (f'<div class="pc-ctx"><div class="hd">{c["icon"]} {_esc(c["label"])}</div>'
                f'<div class="fact" title="{_esc(c.get("cite", ""))}"><span class="now">Today</span>'
                f'{_esc(c.get("fact", ""))}</div>'
                f'<div class="q">“{_esc(c["query"])}”</div>{body}{src}</div>')
    html(f'<div class="pc-ctx-grid">{"".join(card(c) for c in items)}</div>')


def freshness_pill(text: str, busy: bool = False):
    html(f'<div class="pc-fresh{" busy" if busy else ""}"><span class="pc-status {"off" if busy else "on"}"></span>'
         f'{_esc(text)}</div>')


def file_bars(files: dict):
    top = max(files.values()) if files else 1
    html("".join(f'<div class="pc-file"><div class="fn">📄 {_esc(f)}</div>'
                 f'<div class="pc-bar" style="width:120px"><span style="width:{n / top * 100:.0f}%"></span></div>'
                 f'<div class="n">{n}</div></div>' for f, n in files.items()))


def passage_cards(hits):
    html("".join(f'<div class="pc-passage"><div class="top"><div class="rk">{i}</div>'
                 f'<span class="pc-src">📚 {_esc(h["source"])} › {_esc(h["heading"])}</span>'
                 f'<span class="sc">similarity {h["score"]:.2f}</span></div>'
                 f'<div class="tx">{_esc(h["snippet"])}</div></div>' for i, h in enumerate(hits, 1)))


def _esc(t: str) -> str:
    return str(t).replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")


def list_rows(rows):
    """rows: (avatar, title, subtitle, right_text, tone)."""
    html("".join(f'<div class="pc-row"><div class="av {tone}">{av}</div><div class="tx"><div class="t1">{_esc(t1)}</div>'
                 f'<div class="t2">{_esc(t2)}</div></div><div class="rt">{_esc(rt)}</div></div>'
                 for av, t1, t2, rt, tone in rows))


def progress_rows(rows):
    """rows: (icon, title, subtitle, fraction 0..1)."""
    html("".join(f'<div class="pc-row"><div class="av">{ic}</div><div class="tx"><div class="t1">{_esc(t1)}</div>'
                 f'<div class="t2">{_esc(t2)}</div></div><div class="rt">{frac:.0%}</div>'
                 f'<div class="pc-bar"><span style="width:{max(0, min(1, frac)) * 100:.0f}%"></span></div></div>'
                 for ic, t1, t2, frac in rows))


GLOBE_SVG = """
<svg viewBox="0 0 120 120" xmlns="http://www.w3.org/2000/svg" aria-hidden="true">
  <defs>
    <radialGradient id="pcg-core" cx="42%" cy="38%" r="65%">
      <stop offset="0" stop-color="#a5f3fc" stop-opacity=".55"/>
      <stop offset=".55" stop-color="#0891b2" stop-opacity=".28"/>
      <stop offset="1" stop-color="#1e1b4b" stop-opacity=".15"/>
    </radialGradient>
    <linearGradient id="pcg-orbit" x1="0" x2="1">
      <stop offset="0" stop-color="#22d3ee"/><stop offset=".5" stop-color="#e879f9"/><stop offset="1" stop-color="#22d3ee"/>
    </linearGradient>
    <pattern id="pcg-dots" width="3.2" height="3.2" patternUnits="userSpaceOnUse">
      <circle cx="1.6" cy="1.6" r=".75" fill="#67e8f9"/>
    </pattern>
    <clipPath id="pcg-clip"><circle cx="60" cy="54" r="33"/></clipPath>
  </defs>
  <!-- holographic platform -->
  <ellipse cx="60" cy="104" rx="44" ry="7" fill="none" stroke="#22d3ee" stroke-opacity=".9" stroke-width="1.6"/>
  <ellipse cx="60" cy="104" rx="33" ry="5" fill="none" stroke="#67e8f9" stroke-opacity=".6" stroke-width="1"/>
  <ellipse cx="60" cy="104" rx="22" ry="3.2" fill="#22d3ee" fill-opacity=".25"/>
  <path d="M38 104 L52 88 M82 104 L68 88" stroke="#22d3ee" stroke-opacity=".25" stroke-width="1"/>
  <!-- sphere -->
  <circle cx="60" cy="54" r="33" fill="url(#pcg-core)" stroke="#67e8f9" stroke-opacity=".85" stroke-width="1.2"/>
  <g clip-path="url(#pcg-clip)">
    <!-- dotted land masses (stylised, drifting) -->
    <g fill="url(#pcg-dots)" opacity=".9">
      <g>
        <animateTransform attributeName="transform" type="translate" from="-34 0" to="34 0" dur="14s" repeatCount="indefinite"/>
        <path d="M30 34 q10 -8 22 -2 q6 6 0 12 q-8 4 -6 12 q2 8 -6 10 q-6 -10 -12 -14 q-6 -8 2 -18z"/>
        <path d="M50 66 q8 2 10 10 q0 10 -8 16 q-4 -12 -4 -16 q-2 -6 2 -10z"/>
        <path d="M70 32 q10 -4 18 2 q4 8 -4 12 q-6 2 -4 8 q-6 0 -10 -6 q-4 -8 0 -16z"/>
        <path d="M72 56 q8 0 10 8 q-2 10 -8 12 q-4 -8 -4 -12 q0 -6 2 -8z"/>
        <path d="M-4 34 q10 -8 22 -2 q6 6 0 12 q-8 4 -6 12 q2 8 -6 10 q-6 -10 -12 -14 q-6 -8 2 -18z"/>
        <path d="M2 32 q10 -4 18 2 q4 8 -4 12 q-6 2 -4 8 q-6 0 -10 -6 q-4 -8 0 -16z" transform="translate(-34 0)"/>
      </g>
    </g>
    <!-- latitudes -->
    <g fill="none" stroke="#67e8f9" stroke-opacity=".45" stroke-width=".7">
      <ellipse cx="60" cy="54" rx="33" ry="9"/>
      <ellipse cx="60" cy="40" rx="29" ry="7"/>
      <ellipse cx="60" cy="68" rx="29" ry="7"/>
    </g>
    <!-- turning meridians -->
    <g fill="none" stroke="#67e8f9" stroke-opacity=".55" stroke-width=".7">
      <ellipse cx="60" cy="54" ry="33" rx="33"><animate attributeName="rx" values="33;0;33" dur="7s" repeatCount="indefinite"/></ellipse>
      <ellipse cx="60" cy="54" ry="33" rx="22"><animate attributeName="rx" values="22;33;0;22" dur="7s" repeatCount="indefinite"/></ellipse>
      <ellipse cx="60" cy="54" ry="33" rx="8"><animate attributeName="rx" values="8;0;33;8" dur="7s" repeatCount="indefinite"/></ellipse>
    </g>
  </g>
  <!-- specular highlight -->
  <ellipse cx="49" cy="40" rx="10" ry="6" fill="#ffffff" fill-opacity=".18" transform="rotate(-25 49 40)"/>
  <!-- orbits with a travelling light -->
  <g fill="none" stroke-linecap="round">
    <ellipse cx="60" cy="54" rx="50" ry="14" transform="rotate(-18 60 54)" stroke="url(#pcg-orbit)" stroke-opacity=".75" stroke-width="1.3"/>
    <ellipse cx="60" cy="54" rx="50" ry="14" transform="rotate(-18 60 54)" stroke="#ffffff" stroke-width="2.4"
             stroke-dasharray="10 300" stroke-opacity=".95">
      <animate attributeName="stroke-dashoffset" from="0" to="-310" dur="3.5s" repeatCount="indefinite"/>
    </ellipse>
    <ellipse cx="60" cy="54" rx="44" ry="20" transform="rotate(28 60 54)" stroke="#e879f9" stroke-opacity=".5" stroke-width=".9"
             stroke-dasharray="2 4"/>
  </g>
  <circle cx="108" cy="40" r="1.6" fill="#f0abfc"><animate attributeName="opacity" values="1;.2;1" dur="2s" repeatCount="indefinite"/></circle>
  <circle cx="16" cy="70" r="1.3" fill="#67e8f9"><animate attributeName="opacity" values=".2;1;.2" dur="2.6s" repeatCount="indefinite"/></circle>
</svg>"""


def globe_link(href: str = "world", label: str = "World"):
    html(f'<a class="pc-globe-link" href="{href}" target="_self" title="Open the world map">{GLOBE_SVG}'
         f'<span class="lbl">{label}</span></a>')
