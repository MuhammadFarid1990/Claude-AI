"""Lead-lag lab: how many months one series leads another, and how strongly."""
from __future__ import annotations

import streamlit as st

from analysis import data as A
from analysis import engine as E
from ui import common, theme, theme_v3 as v3
from ui.dashboard_data import Kpi

theme.inject()
common.sidebar_setup()

CHOICES = {"Fed funds rate": "FEDFUNDS", "Unemployment rate": "UNRATE", "Nonfarm payrolls": "PAYEMS",
           "Core PCE price index": "PCEPILFE", "Core CPI": "CPILFESL", "10y–2y spread": "T10Y2Y"}
TRANSFORMS = {"12-month change": "change12", "12-month % change": "yoy", "Level": "level"}
PRESETS = [("Rate hikes → unemployment", "Fed funds rate", "Unemployment rate", "12-month change"),
           ("Yield curve → unemployment", "10y–2y spread", "Unemployment rate", "Level"),
           ("Payroll growth → core inflation", "Nonfarm payrolls", "Core PCE price index", "12-month % change")]


@st.cache_data(show_spinner=False, max_entries=64)
def compute(version: float, a: str, b: str, tf: str, max_lag: int):
    series, _, problems = A.load((a, b))
    if a not in series or b not in series:
        return None, problems
    return E.lead_lag(series[a], series[b], max_lag, tf), problems


with st.container(key="hdr"):
    theme.html('<div class="lx-title">Lead-lag lab</div><div class="lx-sub">Does one series move before another? '
               'Correlation of the leader today with the follower N months later · FRED data</div>')
pc = st.columns(len(PRESETS))
for col, (lab, x, y, t) in zip(pc, PRESETS):
    if col.button(lab, width="stretch", key=f"ll_{lab}"):
        st.session_state.ll_a, st.session_state.ll_b, st.session_state.ll_t = x, y, t
st.session_state.setdefault("ll_a", PRESETS[0][1])
st.session_state.setdefault("ll_b", PRESETS[0][2])
st.session_state.setdefault("ll_t", PRESETS[0][3])
c1, c2, c3, c4 = st.columns([1.4, 1.4, 1.3, 1], vertical_alignment="bottom")
a = c1.selectbox("Leader", list(CHOICES), key="ll_a")
b = c2.selectbox("Follower", list(CHOICES), key="ll_b")
t = c3.selectbox("Compare", list(TRANSFORMS), key="ll_t")
max_lag = c4.number_input("Max lead (months)", 6, 60, 36, key="ll_max")
if a == b:
    st.info("Pick two different series.")
    st.stop()
r, problems = compute(A.version(), CHOICES[a], CHOICES[b], TRANSFORMS[t], int(max_lag))
if r is None:
    st.warning("Data not available yet. Open Economic Lens and press ↻, then come back.")
    st.stop()

strength = abs(r.best_corr)
word = "strong" if strength >= .6 else "moderate" if strength >= .3 else "weak"
v3.kpi_strip([
    Kpi("lag", "Peak lead", f"{r.best_lag}", "months", f"{a} → {b}", "neutral", "flat",
        f"lag with the largest absolute correlation, 0 to {max_lag} months", ""),
    Kpi("corr", "Correlation at that lead", f"{r.best_corr:+.2f}", "", f"{word}; "
        + ("same direction" if r.best_corr > 0 else "opposite direction"), "neutral", "flat",
        "Pearson correlation of the two transformed series", ""),
    Kpi("n", "Months compared", f"{r.n_obs:,}", "", f"{r.sample[0]:%b %Y} – {r.sample[1]:%b %Y}", "neutral", "flat",
        "overlapping months used", ""),
])
with st.container(border=True, key="ll_chart"):
    v3.panel_title(f"{t} of {a} vs {t.lower()} of {b} N months later", "Bar height = correlation at each lead; "
                   "orange = the peak", ["mcp"])
    from agent.chart_style import REFERENCE, apply_style
    apply_style()
    import matplotlib.pyplot as plt
    fig, ax = plt.subplots(figsize=(9, 3.4))
    colors = ["#f97316" if L == r.best_lag else "#3b82f6" for L in r.lags]
    ax.bar(r.lags, r.corr, color=colors, edgecolor="#0f1729", linewidth=1.5)
    ax.axhline(0, color=REFERENCE, linewidth=.8)
    ax.set_xlabel(f"Months that {a} leads {b}")
    ax.set_ylabel("Correlation")
    ax.set_ylim(-1, 1)
    st.pyplot(fig, width="stretch")
    plt.close(fig)
st.markdown(f"Over {r.sample[0]:%Y}–{r.sample[1]:%Y}, the {t.lower()} of **{a}** lines up best with the "
            f"{t.lower()} of **{b}** **{r.best_lag} months later** (correlation {r.best_corr:+.2f}, {word}).")
with st.expander("Method and caveats"):
    st.markdown("""
- Both series are converted to monthly values and transformed (12-month change, 12-month % change or level). The
  correlation is computed between the leader at month *t* and the follower at month *t + lead*, for every lead.
- **Correlation is not causation.** Both series can respond to a third force, and relationships shift between
  decades. Overlapping 12-month changes make neighbouring months similar, so even strong-looking values carry
  wide uncertainty.
- Revised series use today's vintage.
""")
if problems:
    st.caption(" · ".join(problems))
