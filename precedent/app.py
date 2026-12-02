"""Precedent: Streamlit UI.

    streamlit run app.py

Pages: Economic Lens, the dashboard (key indicators from FRED via MCP, no model), Analyze (one
question, chart and cited answer) and Chat (a conversation with follow-ups and
instant /chart graphs). Analyze and Chat run the same agent and checks.
"""
from pathlib import Path

import streamlit as st

st.set_page_config(page_title="Precedent", page_icon="✦", layout="wide")
st.logo(str(Path(__file__).parent / "ui" / "assets" / "logo.svg"), size="large")

nav = st.navigation([
    st.Page("ui/dashboard.py", title="Economic Lens", icon="🏠", default=True),
    st.Page("ui/world.py", title="World", icon="🌐", url_path="world"),
    st.Page("ui/country.py", title="Country", icon="🏳️", url_path="country", visibility="hidden"),
    st.Page("ui/analyze.py", title="Analyze", icon="📈"),
    st.Page("ui/chat.py", title="Chat", icon="💬"),
])
nav.run()
