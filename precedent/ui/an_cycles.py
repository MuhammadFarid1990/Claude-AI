"""Cycle comparison: past hiking cycles, cutting cycles or recessions side by side, with the average path."""
from __future__ import annotations

import pandas as pd
import streamlit as st

from analysis import data as A
from analysis import engine as E
from ui import common, theme, theme_v3 as v3

theme.inject()
common.sidebar_setup()

SERIES = {"Unemployment rate": ("UNRATE", "level", "Percent"),
          "Payrolls (index, t=0 = 100)": ("PAYEMS", "index", "Index (t=0 = 100)"),
          "Core PCE inflation": ("PCEPILFE", "yoy", "Percent change from year ago"),
          "Fed funds rate": ("FEDFUNDS", "level", "Percent"),
          "10y–2y spread": ("T10Y2Y", "level", "Percent")}
KINDS = {"Fed hiking cycles": ("hikes", "first hike"), "Fed cutting cycles": ("cuts", "first cut"),
         "Recessions": ("recessions", "recession start")}


@st.cache_data(show_spinner=False, ttl=24 * 3600)
def history():
    from ui import dashboard_data as dd
    return dd.rag_bundle()["history"]


@st.cache_data(show_spinner=False, max_entries=64)
def compute(version: float, sid: str, how: str, events: tuple, before: int, after: int):
    series, _, problems = A.load((sid,))
    if sid not in series:
        return None, problems
    m = E.monthly(series[sid])
    s = E.yoy(m) if how == "yoy" else m
    df = E.cycle_paths(s, list(events), before, after)
    if how == "index":
        df = df / df.loc[0] * 100
    return df, problems


with st.container(key="hdr"):
    c1, c2, c3 = st.columns([2.6, 2.2, 2.2], vertical_alignment="center")
    with c1:
        theme.html('<div class="lx-title">Cycle comparison</div><div class="lx-sub">Past episodes side by side, the '
                   'average path and its spread · dates from <b>Knowledge-Grounded Generation</b></div>')
    with c2:
        kind = st.selectbox("Episodes", list(KINDS), key="cy_kind", label_visibility="collapsed")
    with c3:
        sname = st.selectbox("Series", list(SERIES), key="cy_series", label_visibility="collapsed")

hist = history()
key, label = KINDS[kind]
events_all = [e[0] for e in hist.get(key, [])]
events_all = [e if len(e) == 10 else e + "-01" for e in events_all]
if not events_all:
    st.warning("No episode dates found in the notes for this choice.")
    st.stop()
c1, c2, c3 = st.columns([4, 1.4, 1.4], vertical_alignment="bottom")
with c1:
    chosen = st.multiselect("Episodes to compare", events_all, default=events_all[-4:], key="cy_events",
                            format_func=lambda e: f"{label} {e[:7]}")
with c2:
    before = st.number_input("Months before", 0, 36, 12, key="cy_before")
with c3:
    after = st.number_input("Months after", 6, 60, 36, key="cy_after")
if not chosen:
    st.info("Pick at least one episode.")
    st.stop()

sid, how, units = SERIES[sname]
df, problems = compute(A.version(), sid, how, tuple(sorted(chosen)), int(before), int(after))
if df is None:
    st.warning("This series is not available yet. Open Economic Lens and press ↻, then come back.")
    st.stop()
latest = sorted(chosen)[-1]
in_progress = df[latest].dropna().index.max() < after if latest in df else False
avg = E.average_path(df, exclude=[latest] if in_progress else [])
stats = E.cycle_stats(df, latest if in_progress else None)

left, right = st.columns([1.6, 1], gap="small")
with left:
    with st.container(border=True, key="cy_chart"):
        v3.panel_title(f"{sname} around each {label}", f"t = months from the {label} month · shaded band = range "
                       f"across completed episodes · dashed = their average", ["rag", "mcp"])
        from agent.chart_style import REFERENCE, SERIES as COLORS, apply_style, label_line_ends
        apply_style()
        import matplotlib.pyplot as plt
        fig, ax = plt.subplots(figsize=(7.4, 4.2))
        if avg["n"].max() >= 2:
            ax.fill_between(avg.index, avg["low"], avg["high"], color="#94a3b8", alpha=.12, linewidth=0)
            ax.plot(avg.index, avg["mean"], color="#e2e8f0", linewidth=2, linestyle="--", label="average")
        for i, col in enumerate(df.columns):
            is_now = in_progress and col == latest
            ax.plot(df.index, df[col], color="#f97316" if is_now else COLORS[i % len(COLORS)],
                    linewidth=3 if is_now else 1.6, label=f"{col[:7]}{' (in progress)' if is_now else ''}")
        ax.axvline(0, color=REFERENCE, linestyle="--", linewidth=1)
        ax.set_xlabel(f"Months from the {label}")
        ax.set_ylabel(units)
        ax.legend(loc="upper center", bbox_to_anchor=(.5, -.18), ncol=min(5, len(df.columns) + 1), fontsize=9)
        st.pyplot(fig, width="stretch")
        plt.close(fig)
with right:
    with st.container(border=True, key="cy_stats"):
        v3.panel_title("Episode statistics", f"{sname}, from FRED {sid}")
        show = stats.copy()
        show["in progress"] = show["in progress"].map({True: "yes", False: "no"})
        for c in show.columns:
            if show[c].dtype.kind == "f":
                show[c] = show[c].round(2)
        show.index = [f"{i[:7]}" for i in show.index]
        st.dataframe(show.T, width="stretch")
    with st.container(border=True, key="cy_read"):
        v3.panel_title("Reading it", "")
        done = stats[~stats["in progress"]]
        if len(done) and "change by +24" in done:
            ch = done["change by +24"].dropna()
            if len(ch):
                st.markdown(f"Across the {len(ch)} completed episodes, {sname.lower()} changed by between "
                            f"**{ch.min():+.2f}** and **{ch.max():+.2f}** in the 24 months after the {label} "
                            f"(average **{ch.mean():+.2f}**).")
        if in_progress:
            obs = int(stats.loc[latest, "months observed"])
            st.markdown(f"The {latest[:7]} episode is **in progress**: {obs} months observed so far, highlighted in "
                        "orange and left out of the average.")
        st.caption("Episode dates come from the knowledge notes (fed_hiking_cycles.md, fed_cutting_cycles.md, "
                   "nber_recessions.md); values from FRED. Run python -m knowledge.verify_corpus to check the dates.")
if problems:
    st.caption(" · ".join(problems))
