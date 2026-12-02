"""One country's dashboard: the same cards, ranges and charts as Economic Lens, from FRED via ContextFabric."""
from __future__ import annotations

import pandas as pd
import streamlit as st

from agent.prism_quick import RANGES
from ui import common, dashboard_data as dd, theme
from world import catalog, views

theme.inject()
common.sidebar_setup()
C = catalog.countries()
iso3 = (st.query_params.get("c") or "").upper()
if iso3 == "USA":
    st.switch_page("ui/dashboard.py")
if iso3 not in C:
    st.info("Pick a country on the world map.")
    st.page_link("ui/world.py", label="← World map", icon="🌐")
    st.stop()
country = C[iso3]

top_l, top_r = st.columns([4, 1.2], vertical_alignment="center")
with top_l:
    theme.html(f'<div class="pc-dash-title">{catalog.flag(country.iso2)} {country.name}</div>')
with top_r:
    st.page_link("ui/world.py", label="World map", icon="🌐", width="stretch")

first_visit = not catalog.stored(iso3)
if first_visit:
    with st.status(f"First visit: looking up {country.name} on FRED through {theme.LAYER_NAMES['mcp']}…",
                   expanded=True) as status:
        data = catalog.load(country, progress=lambda what: status.write(f"Searching FRED: {what}"))
        status.update(label=f"{country.name} is ready, and will open instantly next time", state="complete",
                      expanded=False)
else:
    with st.spinner(f"Loading {country.name}…"):
        data = catalog.load(country)

found = sum(1 for k in ("unemp", "growth", "infl", "short", "long") if data.catalog.get(k, {}).get("series_id"))
theme.freshness_pill(f"Latest observation {views.latest_summary(data)} · {found} of 5 indicators available on FRED · "
                     "values refresh daily for countries you have opened")

if found == 0:
    st.warning(f"FRED does not carry the dashboard's indicators for {country.name}: {views.NA}.")
    st.page_link("ui/world.py", label="← Back to the world map", icon="🌐")
    st.stop()


@st.fragment
def range_section():
    theme.html('<div style="height:.9rem"></div>')
    rng = st.segmented_control("Range", list(RANGES), default="5Y", key=f"range_{iso3}",
                               label_visibility="collapsed") or "5Y"
    left, right = st.columns([1, 2.75], gap="medium")
    with left:
        theme.label_row("Numbers")
        theme.kpi_cards(views.kpis(data, rng), vertical=True)
        theme.html('<div class="pc-asof">Latest value with its date · change over the selected range · hover a '
                   'card for its FRED citation</div>')
    with right:
        theme.label_row("Charts", ["mcp"])
        paths = views.charts(data, rng)
        panels = [("labor", "Labor market", "Unemployment rate"),
                  ("inflation", "Inflation", "Headline and core CPI, 12-month % change"),
                  ("rates", "Interest rates", "Short-term rate and 10-year bond yield"),
                  ("growth", "Growth", "Real GDP growth")]
        for row in (panels[:2], panels[2:]):
            cols = st.columns(2, gap="small")
            for col, (key, title, sub) in zip(cols, row):
                with col, st.container(border=True, key=f"cpanel_{key}"):
                    theme.panel_head(title, sub)
                    if key in paths:
                        st.image(paths[key], width="stretch")
                    else:
                        theme.html(f'<div class="pc-na">{views.NA}</div>')


range_section()

theme.label_row("Sources", ["mcp"])
st.dataframe(pd.DataFrame(views.sources(data)), hide_index=True, width="stretch")
theme.html('<div class="pc-asof">Context notes (Knowledge-Grounded Generation) cover the United States so far; '
           'other countries show FRED data only.</div>')
