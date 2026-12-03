"""One slide: the tools Precedent uses and their roles (same design as the deck).

    python docs/build/build_tools_slide.py docs/Precedent_tools_slide.pptx
"""
import sys
from pathlib import Path

src = (Path(__file__).parent / "build_ppt.py").read_text(encoding="utf-8")
helpers = src[:src.index("# ---------------- 1. Title")].replace("OUT = sys.argv[1]", "OUT = sys.argv[1]  # noqa")
exec(helpers)  # brings in prs, colours and the box/text/pill helpers  # noqa: S102

s = prs.slides.add_slide(BLANK)  # noqa: F821
header(s, "Tools and their roles", "What Precedent is built with, and what the agent can call", 1)  # noqa: F821
# remove the "1 / 9" page counter from header()
for sh in list(s.shapes):
    if sh.has_text_frame and sh.text_frame.text.strip() == "1 / 9":
        sh._element.getparent().remove(sh._element)

stack = [("smolagents", "Agent framework: Prism writes and runs code", ORANGE),
         ("Ollama", "Runs the AI models locally on the laptop", AMBER),
         ("qwen2.5-coder:7b", "The model that plans and writes the analysis code", AMBER),
         ("nomic-embed-text", "Turns notes and questions into vectors for RAG", VIOLET),
         ("MCP (Python SDK)", "Connects the agent (client) to ContextFabric (server)", CYAN),
         ("FRED API", "The data: Federal Reserve economic data, free key", CYAN),
         ("pandas · numpy", "Time-series analysis: changes, averages, alignment", GREEN),
         ("matplotlib", "Draws the charts", GREEN),
         ("SQLite", "FRED cache, data handles, note vectors, answers", MUTED),
         ("Streamlit", "Web app: dashboard, Analyze, Chat, World", ORANGE),
         ("Docker", "Packages the app to run anywhere", MUTED)]
agent = [("recall", "RAG: the 3 most relevant notes", VIOLET),
         ("search_series", "Find FRED series by keywords", CYAN),
         ("series_info", "Units, frequency, date range", CYAN),
         ("get_observations", "Fetch a series' data", CYAN),
         ("align_series", "Put series on one frequency", CYAN),
         ("event_window", "Line up past episodes at t = 0", CYAN),
         ("load", "Open stored data inside the code", ORANGE),
         ("save_chart", "Save chart, record axis units", ORANGE),
         ("cite · cite_change", "Write each number with its source", GREEN),
         ("Python sandbox", "Runs code; only pandas, numpy, matplotlib", GREEN)]


def table(x, y, w, title, rows, name_w, row_h):
    box(s, x, y, w, 0.42 + len(rows) * row_h + 0.12)  # noqa: F821
    text(s, x + 0.2, y + 0.1, w - 0.4, 0.3, title, size=12, bold=True, color=ORANGE)  # noqa: F821
    for i, (name, role, c) in enumerate(rows):
        ry = y + 0.48 + i * row_h
        box(s, x + 0.2, ry + 0.07, 0.06, row_h - 0.14, fill=c, line=None, radius=0.5)  # noqa: F821
        text(s, x + 0.36, ry + 0.02, name_w, row_h, name, size=11.5, bold=True, anchor=MSO_ANCHOR.MIDDLE)  # noqa: F821
        text(s, x + 0.36 + name_w, ry + 0.02, w - name_w - 0.6, row_h, role, size=11, color=MUTED,  # noqa: F821
             anchor=MSO_ANCHOR.MIDDLE)  # noqa: F821


table(0.6, 1.45, 6.55, "TECHNOLOGY STACK", stack, 1.95, 0.445)
table(7.35, 1.45, 5.4, "AGENT TOOLS PRISM CAN CALL", agent, 1.85, 0.465)
legend = [("MCP / data", CYAN), ("RAG", VIOLET), ("Model", AMBER), ("Agent + app", ORANGE), ("Analysis + checks", GREEN)]
x = 7.35
for lab, c in legend:
    box(s, x, 6.86, 0.14, 0.14, fill=c, line=None, radius=0.5)  # noqa: F821
    text(s, x + 0.2, 6.77, 1.3, 0.3, lab, size=9.5, color=DIM)  # noqa: F821
    x += 1.08
notes(s, "Left: what the system is built with. Right: the tools the agent itself calls while answering. Blue tools go "  # noqa: F821
         "through MCP to FRED, purple is RAG, green produces and checks the numbers.")
prs.save(OUT)  # noqa: F821
print("saved", OUT)  # noqa: F821
