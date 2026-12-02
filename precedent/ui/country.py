"""One country's dashboard: the same cards, ranges and charts as Economic Lens, from FRED via ContextFabric."""
from __future__ import annotations

import pandas as pd
import streamlit as st

from agent.prism_quick import RANGES
from ui import common, theme, theme_v3 as v3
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

with st.container(key="hdr"):
    c_t, c_r, c_f, c_w = st.columns([2.6, 4.1, .55, 1.2], vertical_alignment="center")
    with c_t:
        theme.html(f'<div class="lx-title">{catalog.flag(country.iso2)} {country.name}</div>'
                   f'<div class="lx-sub">latest <b>{views.latest_summary(data)}</b> · {found} of 5 indicators on FRED</div>')
    with c_r:
        rng = common.range_pills(f"range_{iso3}", list(RANGES), "5Y")
    with c_f:
        if st.button("↻", key=f"refresh_{iso3}", help=f"Fetch the latest values for {country.name} from FRED"):
            with st.spinner("Refreshing from FRED…"):
                catalog.refresh(country)
            st.rerun()
    with c_w:
        st.page_link("ui/world.py", label="World map", icon="🌐", width="stretch")

if found == 0:
    st.warning(f"FRED does not carry the dashboard's indicators for {country.name}: {views.NA}.")
    st.stop()

v3.kpi_strip(views.kpis_with_rings(data, rng))
paths = views.charts(data, rng)
panels = [("labor", "Labor market", "Unemployment rate"),
          ("inflation", "Inflation", "Headline and core CPI · 12-month % change"),
          ("rates", "Interest rates", "Short-term rate and 10-year government bond yield"),
          ("growth", "Growth", "Real GDP growth")]
for row in (panels[:2], panels[2:]):
    cols = st.columns(2, gap="small")
    for col, (key, title, sub) in zip(cols, row):
        with col, st.container(border=True, key=f"cpanel_{key}"):
            v3.panel_title(title, sub, ["mcp"])
            if key in paths:
                st.image(paths[key], width="stretch")
            else:
                theme.html(f'<div class="pc-na">{views.NA}</div>')

with st.container(border=True, key="cpanel_sources"):
    v3.panel_title("Sources", "Each indicator's FRED series and how it was found", ["mcp"])
    st.dataframe(pd.DataFrame(views.sources(data)), hide_index=True, width="stretch")
theme.html('<div class="pc-asof">Hover a number for its FRED citation · the big number is the latest value; the ring, '
           'trend line and low–high follow the selected range · context notes (Knowledge-Grounded Generation) cover '
           'the United States so far.</div>')
