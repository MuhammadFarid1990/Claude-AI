"""World: a map of every country. Click one (or search) to open its dashboard.

Countries are coloured by how much of the dashboard FRED can supply, once they
have been looked up. Looking a country up goes through ContextFabric and is
remembered, so each country is slow only the first time.
"""
from __future__ import annotations

import json
import threading
import time

import altair as alt
import streamlit as st

from ui import common, theme
from world import catalog

theme.inject()
common.sidebar_setup()

C = catalog.countries()
TOPO = json.loads((catalog.HERE / "assets" / "countries-110m.json").read_text())
STATUS = ["Economic Lens (USA)", "Rich data (4–5 of 5)", "Some data (1–3 of 5)", "Not available on FRED",
          "Not checked yet"]
COLORS = ["#f97316", "#3b82f6", "#06b6d4", "#334155", "#172036"]


@st.cache_resource
def _survey() -> dict:
    return {"thread": None, "done": 0, "total": 0, "current": ""}


def _start_survey():
    state = _survey()
    if state["thread"] is not None and state["thread"].is_alive():
        return
    todo = [c for c in C.values() if c.on_map and c.iso3 != "USA" and c.iso3 not in catalog.coverage()]
    state.update(done=0, total=len(todo), current="")

    def work():
        for c in todo:
            state["current"] = c.name
            try:
                catalog.resolve(c)
            except BaseException:  # keep going; FredKeyMissing is a SystemExit
                pass
            state["done"] += 1
        state["current"] = ""

    state["thread"] = threading.Thread(target=work, daemon=True)
    state["thread"].start()


def _status(iso3: str, cov: dict) -> str:
    if iso3 == "USA":
        return STATUS[0]
    if iso3 not in cov:
        return STATUS[4]
    n = cov[iso3]
    return STATUS[1] if n >= 4 else STATUS[2] if n >= 1 else STATUS[3]


def go(iso3: str):
    if iso3 == "USA":
        st.switch_page("ui/dashboard.py")
    st.switch_page("ui/country.py", query_params={"c": iso3})


# ---------------- header ----------------
with st.container(key="hdr"):
    h1, h2 = st.columns([.6, 6], vertical_alignment="center")
    with h1:
        theme.html(f'<div style="width:64px">{theme.GLOBE_SVG}</div>')
    with h2:
        theme.html('<div class="lx-title">Global economy</div><div class="lx-sub">Click a country on the map, or search '
                   f'for it · data from FRED through <b>{theme.LAYER_NAMES["mcp"]}</b> · anything FRED does not carry '
                   'says "Not available on FRED"</div>')

cov = catalog.coverage()
names = sorted(C.values(), key=lambda c: c.name)
pick = st.selectbox("Search for a country", [None] + [c.iso3 for c in names],
                    format_func=lambda i: "Search for a country…" if i is None else f"{catalog.flag(C[i].iso2)}  {C[i].name}",
                    label_visibility="collapsed", key="world_search")
if pick:
    go(pick)

# ---------------- map ----------------
records = [{"numeric": c.numeric, "iso3": c.iso3, "name": c.name, "status": _status(c.iso3, cov)}
           for c in C.values() if c.on_map]
geo = alt.Data(values=TOPO, format=alt.DataFormat(feature="countries", type="topojson"))
lookup = alt.LookupData(data=alt.Data(values=records), key="numeric", fields=["iso3", "name", "status"])
sel = alt.selection_point(fields=["iso3"], name="pick", on="click")
base = alt.Chart(alt.Data(values=TOPO, format=alt.DataFormat(feature="countries", type="topojson"))).mark_geoshape(
    fill="#111a2e", stroke="#1e2a45", strokeWidth=0.4)
countries_layer = (
    alt.Chart(geo)
    .mark_geoshape(stroke="#475569", strokeWidth=0.5, cursor="pointer")
    .transform_lookup(lookup="id", from_=lookup)
    .transform_filter("isValid(datum.iso3)")
    .encode(
        color=alt.Color("status:N", scale=alt.Scale(domain=STATUS, range=COLORS),
                        legend=alt.Legend(title=None, orient="bottom", labelColor="#cbd5e1", symbolType="circle",
                                          labelFontSize=12, columns=5)),
        opacity=alt.condition(sel, alt.value(1.0), alt.value(0.88)),
        strokeWidth=alt.condition(sel, alt.value(1.6), alt.value(0.5)),
        tooltip=[alt.Tooltip("name:N", title="Country"), alt.Tooltip("status:N", title="Data")],
    )
    .add_params(sel)
)
chart = (alt.layer(base, countries_layer)
         .project(type="equalEarth")
         .properties(height=540, background="transparent")
         .configure_view(stroke=None))
with st.container(border=True, key="panel_map"):
    event = st.altair_chart(chart, on_select="rerun", selection_mode="pick", key="worldmap", width="stretch",
                            theme=None)
picked = (event.selection.get("pick") or []) if event else []
if picked and picked[0].get("iso3"):
    go(picked[0]["iso3"])

# ---------------- coverage + background check ----------------
checked = len([i for i in cov if i != "USA"])
total = len([c for c in C.values() if c.on_map and c.iso3 != "USA"])
state = _survey()
busy = state["thread"] is not None and state["thread"].is_alive()
c1, c2 = st.columns([3, 1.4], vertical_alignment="center")
with c1:
    theme.html(f'<div class="pc-asof">{checked} of {total} countries checked so far · a country is checked the first '
               'time you open it (about 10–20 seconds), then it opens instantly.</div>')
with c2:
    if st.button("✦ Check every country", disabled=busy, width="stretch",
                 help="Looks up all countries in the background through ContextFabric (rate-limited, about 30–40 "
                      "minutes). The map fills in as it goes."):
        _start_survey()
        st.rerun()
if busy:
    @st.fragment(run_every="5s")
    def _progress():
        s = _survey()
        if s["thread"] is None or not s["thread"].is_alive():
            st.rerun()
        theme.freshness_pill(f"Checking {s['current'] or '…'} · {s['done']} of {s['total']} done · refresh the "
                             "page to recolour the map", busy=True)
    _progress()
