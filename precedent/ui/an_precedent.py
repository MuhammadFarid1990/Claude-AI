"""Precedent finder: the past months whose economy looked most like today, and what happened next."""
from __future__ import annotations

import numpy as np
import pandas as pd
import streamlit as st

from analysis import data as A
from analysis import engine as E
from ui import common, theme, theme_v3 as v3
from ui.dashboard_data import Kpi

theme.inject()
common.sidebar_setup()

FEATURES = {
    "Unemployment rate": ("UNRATE", "level", "%"),
    "Unemployment, 12-month change": ("UNRATE", "change12", "pp"),
    "Core PCE inflation": ("PCEPILFE", "yoy", "%"),
    "Fed funds rate": ("FEDFUNDS", "level", "%"),
    "10y–2y spread": ("T10Y2Y", "level", "pp"),
    "Payroll growth, 3-month average": ("PAYEMS", "mom3", "k/month"),
}
OUTCOMES = {"Unemployment rate": ("UNRATE", "level"), "Core PCE inflation": ("PCEPILFE", "yoy"),
            "Fed funds rate": ("FEDFUNDS", "level")}


def build(series: dict, sid: str, how: str) -> pd.Series:
    m = E.monthly(series[sid])
    return {"level": m, "change12": m.diff(12), "yoy": E.yoy(m), "mom3": m.diff().rolling(3).mean()}[how].dropna()


@st.cache_data(show_spinner=False, max_entries=16)
def compute(version: float, k: int):
    series, meta, problems = A.load()
    need = {"UNRATE", "PCEPILFE", "FEDFUNDS", "T10Y2Y", "PAYEMS"}
    if not need <= set(series):
        return None, sorted(need - set(series)), problems
    feats = {name: build(series, sid, how) for name, (sid, how, _) in FEATURES.items()}
    outs = {name: build(series, sid, how) for name, (sid, how) in OUTCOMES.items()}
    res = E.precedent_finder(feats, outs, E.monthly(series["USREC"]) if "USREC" in series else None, k=k)
    paths = {}
    u = build(series, "UNRATE", "level")
    for a in res.analogs:
        idx = [a.date + pd.DateOffset(months=t) for t in range(0, 25)]
        paths[a.date] = pd.Series([u.get(d, np.nan) - u.get(a.date, np.nan) for d in idx], index=range(0, 25))
    return res, paths, problems


with st.container(key="hdr"):
    theme.html('<div class="lx-title">Precedent finder</div><div class="lx-sub">Which past months looked most like '
               'today, and what happened next · FRED data via <b>ContextFabric</b></div>')
c1, c2, _ = st.columns([2.2, 2.6, 1.2], vertical_alignment="center")
with c1:
    k = st.segmented_control("Matches", [3, 5, 8], default=5, key="pf_k", label_visibility="collapsed",
                             format_func=lambda x: f"{x} matches") or 5
with c2:
    h = st.segmented_control("Horizon", [6, 12, 24], default=12, key="pf_h", label_visibility="collapsed",
                             format_func=lambda x: f"+{x} months") or 12

with st.spinner("Searching history…"):
    res, paths, problems = compute(A.version(), k)
if res is None:
    st.warning(f"Missing data for {', '.join(paths)}. Open Economic Lens and press ↻, then come back.")
    st.stop()

fmt = lambda v, u: f"{v:+,.0f}" if u == "k/month" else f"{v:.2f}" if u == "pp" else f"{v:.1f}"  # noqa: E731

# ---- headline cards: what happened next ----
cards = []
for name in OUTCOMES:
    lo, med, hi = res.summary[h][name]
    cards.append(Kpi(name, f"{name}, change by +{h}m", f"{med:+.1f}", "pp",
                     f"range {lo:+.1f} to {hi:+.1f} across {len(res.analogs)} matches", "neutral",
                     "up" if med > 0 else "down" if med < 0 else "flat",
                     f"median change after the {len(res.analogs)} closest months · FRED {OUTCOMES[name][0]}", ""))
share = res.recession_share.get(h, 0)
cards.append(Kpi("rec", f"Recession within {h} months", f"{share:.0%}", "",
                 f"{sum(a.recession_within[h] for a in res.analogs)} of {len(res.analogs)} matches · FRED USREC",
                 "bad" if share >= .5 else "neutral", "flat",
                 "share of matching months followed by an NBER recession (FRED USREC)", ""))
v3.kpi_strip(cards)

left, right = st.columns([1, 1.45], gap="small")
with left:
    with st.container(border=True, key="pf_today"):
        v3.panel_title("Today", f"Latest month with every indicator: {res.today:%b %Y}", ["mcp"])
        rows = [{"Indicator": n, "Today": fmt(res.today_state[n], FEATURES[n][2]), "Units": FEATURES[n][2],
                 "FRED": FEATURES[n][0]} for n in res.features]
        st.dataframe(pd.DataFrame(rows), hide_index=True, width="stretch")
    with st.container(border=True, key="pf_matches"):
        v3.panel_title("Closest matches", "Most similar months, at least 18 months apart and 2+ years ago")
        rows = []
        for a in res.analogs:
            r = {"Month": f"{a.date:%b %Y}", "Similarity": round(a.similarity * 100)}
            for n in res.features:
                r[n.split(",")[0][:16]] = fmt(a.state[n], FEATURES[n][2])
            r[f"Recession ≤{h}m"] = "yes" if a.recession_within.get(h) else "no"
            rows.append(r)
        st.dataframe(pd.DataFrame(rows), hide_index=True, width="stretch",
                     column_config={"Similarity": st.column_config.ProgressColumn("Similarity", min_value=0,
                                                                                    max_value=100, format="%d%%")})
with right:
    with st.container(border=True, key="pf_paths"):
        v3.panel_title("What happened next to unemployment", "Change from each matching month, percentage points")
        from agent.chart_style import REFERENCE, SERIES as COLORS, apply_style, label_line_ends
        apply_style()
        import matplotlib.pyplot as plt
        fig, ax = plt.subplots(figsize=(6.4, 3.8))
        for i, (d, p) in enumerate(paths.items()):
            ax.plot(p.index, p.values, color=COLORS[i % len(COLORS)], linewidth=1.6, label=f"{d:%b %Y}")
        med = pd.DataFrame(paths).median(axis=1)
        ax.plot(med.index, med.values, color="#f8fafc", linewidth=2.6, linestyle="--", label="median")
        ax.axhline(0, color=REFERENCE, linewidth=.8)
        ax.axvline(h, color="#f97316", linewidth=1, linestyle=":")
        ax.set_xlabel("Months after the matching month")
        ax.set_ylabel("Change in Percent (percentage points)")
        ax.legend(loc="upper center", bbox_to_anchor=(0.5, -0.2), ncol=min(6, len(paths) + 1), fontsize=9)
        st.pyplot(fig, width="stretch")
        plt.close(fig)
    with st.container(border=True, key="pf_out"):
        v3.panel_title(f"Outcomes by match, +{h} months", "Change from the matching month")
        rows = [{"Month": f"{a.date:%b %Y}", **{n: f"{a.outcomes[h][n]:+.2f}" for n in OUTCOMES}} for a in res.analogs]
        st.dataframe(pd.DataFrame(rows), hide_index=True, width="stretch")

with st.expander("Method and caveats"):
    st.markdown(f"""
- **Indicators:** {", ".join(res.features)}. Each is standardised over its whole history (z-scores), so no single
  indicator dominates. Similarity is the Euclidean distance to today, rescaled so 100% means identical.
- **Search window:** {res.sample[0]:%b %Y} to {res.sample[1]:%b %Y}. Months in the last two years are excluded, matches
  must be at least 18 months apart, and only months with 24 months of history after them are used.
- **Outcomes** are the actual changes FRED recorded after each matching month. Recessions come from FRED's NBER
  indicator (USREC).
- **Caveats:** a handful of past months is a small sample, and economies change. This shows precedents, not a
  forecast. Revised series (payrolls, PCE prices) use today's vintage, not what was known at the time.
""")
if problems:
    st.caption(" · ".join(problems))
