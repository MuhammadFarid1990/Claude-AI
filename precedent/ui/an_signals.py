"""Recession signals: Sahm rule, yield-curve inversion, real policy rate, payroll momentum, with track records."""
from __future__ import annotations

import pandas as pd
import streamlit as st

from analysis import data as A
from analysis import engine as E
from ui import common, theme, theme_v3 as v3
from ui.dashboard_data import Kpi

theme.inject()
common.sidebar_setup()


@st.cache_data(show_spinner=False, max_entries=8)
def compute(version: float):
    series, meta, problems = A.load()
    out = {"problems": problems}
    usrec = E.monthly(series["USREC"]) if "USREC" in series else None
    rec = E.recessions_from_usrec(usrec) if usrec is not None else []
    out["recessions"] = rec
    if "UNRATE" in series:
        sahm = E.sahm_rule(series["UNRATE"])
        out["sahm"] = sahm
        out["sahm_track"] = E.track_record(E.first_crossings(sahm, 0.5), rec, window_before=12, window_after=6)
    if "T10Y2Y" in series:
        spells = E.inversion_spells(series["T10Y2Y"])
        out["spread"] = E.monthly(series["T10Y2Y"])
        out["spread_daily_last"] = (series["T10Y2Y"].index[-1], float(series["T10Y2Y"].iloc[-1]))
        out["spells"] = spells
        out["spread_track"] = E.track_record([s["start"] for s in spells], rec, window_before=30, window_after=0)
    if "FEDFUNDS" in series and "PCEPILFE" in series:
        rr = E.real_rate(series["FEDFUNDS"], series["PCEPILFE"])
        out["real"] = rr
        out["real_pct"] = E.percentile_of_latest(rr)
    if "PAYEMS" in series:
        out["pay"] = E.payroll_momentum(series["PAYEMS"])
    return out


def chart(s_list, title_units, threshold=None, recessions=(), zero=False, height=3.0):
    from agent.chart_style import REFERENCE, SERIES as COLORS, apply_style, label_line_ends
    apply_style()
    import matplotlib.pyplot as plt
    fig, ax = plt.subplots(figsize=(6.2, height))
    lo = min(s.index.min() for s, _ in s_list)
    for a, b in recessions:
        if b >= lo:
            ax.axvspan(a, b, color="#ffffff", alpha=.08, linewidth=0)
    for i, (s, lab) in enumerate(s_list):
        ax.plot(s.index, s.values, color=COLORS[i % len(COLORS)], linewidth=1.4, label=lab)
    if threshold is not None:
        ax.axhline(threshold, color="#f97316", linestyle="--", linewidth=1.2)
    if zero:
        ax.axhline(0, color=REFERENCE, linewidth=.8)
    ax.set_ylabel(title_units)
    if len(s_list) > 1:
        ax.legend(loc="upper left", fontsize=9)
    st.pyplot(fig, width="stretch")
    plt.close(fig)


with st.container(key="hdr"):
    theme.html('<div class="lx-title">Recession signals</div><div class="lx-sub">Standard warning signals computed '
               'from FRED, each with its threshold and its track record · shaded = NBER recessions (FRED USREC)</div>')

with st.spinner("Computing signals…"):
    R = compute(A.version())
rec = R["recessions"]
cards = []
if "sahm" in R:
    s = R["sahm"]
    cards.append(Kpi("sahm", "Sahm rule", f"{s.iloc[-1]:.2f}", "pp", "signal at 0.50 · " +
                     ("ON" if s.iloc[-1] >= .5 else "off"), "bad" if s.iloc[-1] >= .5 else "good",
                     "up" if s.iloc[-1] > s.iloc[-2] else "down", f"computed from FRED UNRATE to {s.index[-1]:%b %Y}", ""))
if "spread" in R:
    d, v = R["spread_daily_last"]
    sp = R["spells"]
    ongoing = sp and sp[-1].get("ongoing")
    cards.append(Kpi("curve", "10y–2y spread", f"{v:.2f}", "pp",
                     (f"inverted for {sp[-1]['months']} months" if ongoing else
                      f"last inversion ended {sp[-1]['end']:%b %Y}" if sp else "no inversion on record"),
                     "bad" if v < 0 else "neutral", "flat", f"[T10Y2Y, Percent, as of {d.date()}]", ""))
if "real" in R:
    r = R["real"]
    cards.append(Kpi("real", "Real policy rate", f"{r.iloc[-1]:.1f}", "%",
                     f"higher than {R['real_pct']:.0%} of months since {r.index[0]:%Y}", "neutral", "flat",
                     f"FEDFUNDS minus PCEPILFE 12-month change, {r.index[-1]:%b %Y}", ""))
if "pay" in R:
    p = R["pay"]
    cards.append(Kpi("pay", "Payroll momentum", f"{p['3m avg'].iloc[-1]:+,.0f}", "k/mo",
                     f"vs 12-month avg {p['12m avg'].iloc[-1]:+,.0f}k", "bad" if p['3m avg'].iloc[-1] < 0 else
                     "good" if p['3m avg'].iloc[-1] > p['12m avg'].iloc[-1] else "neutral", "flat",
                     f"monthly change in FRED PAYEMS to {p.index[-1]:%b %Y}", ""))
v3.kpi_strip(cards)


def track_table(rows, what):
    if not rows:
        st.caption("No signals on record.")
        return
    t = pd.DataFrame([{what: f"{r['signal']:%b %Y}",
                       "Next recession": f"{r['recession start']:%b %Y}" if r["recession start"] is not None else "none followed",
                       "Lead (months)": r["lead (months)"] if r["lead (months)"] is not None else "—"} for r in rows])
    st.dataframe(t.iloc[::-1], hide_index=True, width="stretch", height=min(260, 38 + 35 * len(t)))


a, b = st.columns(2, gap="small")
with a:
    with st.container(border=True, key="sg_sahm"):
        v3.panel_title("Sahm rule", "3-month average unemployment minus its low over the prior 12 months; "
                       "signals at 0.50 (orange line)", ["mcp"])
        if "sahm" in R:
            chart([(R["sahm"][R["sahm"].index >= "1970-01-01"], "Sahm rule")], "Percentage points", 0.5, rec)
            track_table(R["sahm_track"], "Crossed 0.50")
with b:
    with st.container(border=True, key="sg_curve"):
        v3.panel_title("Yield curve", "10-year minus 2-year Treasury, monthly average; below zero = inverted", ["mcp"])
        if "spread" in R:
            chart([(R["spread"], "10y–2y")], "Percent", None, rec, zero=True)
            track_table(R["spread_track"], "Inversion began")
c, d = st.columns(2, gap="small")
with c:
    with st.container(border=True, key="sg_real"):
        v3.panel_title("Real policy rate", "Fed funds rate minus 12-month core PCE inflation", ["mcp"])
        if "real" in R:
            chart([(R["real"], "real rate")], "Percent", None, rec, zero=True)
with d:
    with st.container(border=True, key="sg_pay"):
        v3.panel_title("Payroll momentum", "Monthly payroll change: 3-month vs 12-month average", ["mcp"])
        if "pay" in R:
            p = R["pay"][R["pay"].index >= "1990-01-01"].clip(-1500, 1500)
            chart([(p["3m avg"], "3-month avg"), (p["12m avg"], "12-month avg")], "Thousands of Persons per month",
                  None, rec, zero=True)
            st.caption("Clipped at ±1,500k/month so the 2020 swings do not flatten the rest of the chart.")

with st.expander("Method and caveats"):
    st.markdown("""
- **Sahm rule** (Claudia Sahm): the 3-month average unemployment rate minus its lowest 3-month average over the prior
  12 months. A reading of 0.50 or more has historically arrived early in recessions. Computed here from today's
  revised UNRATE, which can differ slightly from the real-time version (FRED SAHMREALTIME).
- **Yield curve:** the table lists each inversion's start and the next recession (if one began within 30 months).
  Lead times vary widely, and inversions are not forecasts with dates.
- **Real policy rate** uses realised core PCE inflation as a simple stand-in for expected inflation.
- **Track records** count only the recessions in FRED's USREC series. A signal with "none followed" is a false or
  early alarm.
""")
if R["problems"]:
    st.caption(" · ".join(R["problems"]))
