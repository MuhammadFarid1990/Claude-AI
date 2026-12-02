"""Precedent: Streamlit UI.

    streamlit run app.py

Pages: Economic Lens, the dashboard (key indicators from FRED via MCP, no model), Analyze (one
question, chart and cited answer) and Chat (a conversation with follow-ups and
instant /chart graphs). Analyze and Chat run the same agent and checks.
"""
from pathlib import Path

import streamlit as st

st.set_page_config(page_title="Precedent", layout="wide")
st.logo(str(Path(__file__).parent / "ui" / "assets" / "logo.svg"), size="large")

nav = st.navigation({
    "": [
        st.Page("ui/dashboard.py", title="Economic Lens", default=True),
        st.Page("ui/world.py", title="World", url_path="world"),
        st.Page("ui/country.py", title="Country", url_path="country", visibility="hidden"),
        st.Page("ui/analyze.py", title="Analyze", url_path="analyze"),
        st.Page("ui/chat.py", title="Chat", url_path="chat"),
    ],
    "Analysis": [
        st.Page("ui/an_precedent.py", title="Precedent finder", url_path="precedent-finder"),
        st.Page("ui/an_cycles.py", title="Cycle comparison", url_path="cycle-comparison"),
        st.Page("ui/an_signals.py", title="Recession signals", url_path="recession-signals"),
        st.Page("ui/an_leadlag.py", title="Lead-lag lab", url_path="lead-lag-lab"),
    ],
})
nav.run()
