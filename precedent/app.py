"""Precedent: Streamlit UI.

    streamlit run app.py

Two pages: Analyze (one question, chart and cited answer) and Chat (a
conversation with follow-ups). Both run the same agent and checks.
"""
import streamlit as st

st.set_page_config(page_title="Precedent", layout="wide")

nav = st.navigation([
    st.Page("ui/analyze.py", title="Analyze", icon="📈", default=True),
    st.Page("ui/chat.py", title="Chat", icon="💬"),
])
nav.run()
