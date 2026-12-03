"""One slide: the tool flow of RAG and MCP, side by side (same design as the deck).

    python docs/build/build_flow_slide.py docs/Precedent_tool_flow_slide.pptx
"""
from pathlib import Path

src = (Path(__file__).parent / "build_ppt.py").read_text(encoding="utf-8")
exec(src[:src.index("# ---------------- 1. Title")])  # helpers, colours, prs  # noqa: S102

s = prs.slides.add_slide(BLANK)  # noqa: F821
header(s, "Tool flow", "How RAG and MCP work, step by step", 1)  # noqa: F821
for sh in list(s.shapes):
    if sh.has_text_frame and sh.text_frame.text.strip() == "1 / 9":
        sh._element.getparent().remove(sh._element)

rag = [("Embed", "Our 5 notes are split into passages; nomic-embed-text turns each\ninto a vector through Ollama /api/embed."),
       ("Store", "The vectors are saved in SQLite."),
       ("Retrieve", "The recall tool turns the question into a vector and uses numpy\nto find the 3 best-matching passages."),
       ("Generate", "Those passages go to the AI with the question,\nso it uses real dates, not guesses.")]
mcp = [("Connect", "The agent connects to our server with the MCP Python SDK:\nMCPClient on the agent, FastMCP on the server."),
       ("Call tools", "It asks for data through the 5 MCP tools: search a series, check it,\nfetch it, align series, line up past episodes."),
       ("Cache, then FRED", "The server checks SQLite first and calls the FRED API\nonly if the data is not already saved."),
       ("Return", "pandas shapes the data; the agent gets a short summary\nand a name to open it with.")]


def column(x, w, title, color, steps, tools, step_h):
    box(s, x, 1.45, w, 5.45, line=color, lw=1.4)  # noqa: F821
    text(s, x + 0.25, 1.58, w - 0.5, 0.35, title, size=14, bold=True, color=color)  # noqa: F821
    y = 2.05
    for i, (t, d) in enumerate(steps):
        box(s, x + 0.25, y, w - 0.5, step_h, fill=PANEL2)  # noqa: F821
        pill(s, x + 0.4, y + 0.16, 0.36, str(i + 1), fill=color, size=12)  # noqa: F821
        text(s, x + 0.9, y + 0.1, w - 1.3, 0.32, t.upper(), size=12, bold=True, color=color)  # noqa: F821
        text(s, x + 0.9, y + 0.42, w - 1.3, step_h - 0.45, d.split("\n"), size=10.5, color=TEXT, spacing=1.1)  # noqa: F821
        if i < len(steps) - 1:
            arrow(s, x + w / 2, y + step_h, x + w / 2, y + step_h + 0.14, color=color, width=1.4)  # noqa: F821
        y += step_h + 0.14
    box(s, x + 0.25, 6.1, w - 0.5, 0.65, fill="0B1222", line=LINE)  # noqa: F821
    text(s, x + 0.4, 6.12, w - 0.8, 0.62, [[("Tools used: ", {"bold": True, "color": color}), (tools, {})]],  # noqa: F821
         size=10.5, color=MUTED, anchor=MSO_ANCHOR.MIDDLE)  # noqa: F821


column(0.6, 5.9, "RAG · KNOWLEDGE-GROUNDED GENERATION", VIOLET, rag,  # noqa: F821
       "nomic-embed-text · Ollama /api/embed · SQLite · numpy · recall tool", 0.87)
column(6.85, 5.9, "MCP · CONTEXTFABRIC", CYAN, mcp,  # noqa: F821
       "MCP Python SDK (FastMCP + MCPClient) · FRED API · SQLite · pandas · 5 MCP tools", 0.87)
notes(s, "Left: RAG finds which past episodes matter (indexing once, retrieval per question, then generation). "  # noqa: F821
         "Right: MCP fetches the data: the agent's client calls our server, which checks its cache, calls FRED if "
         "needed, and returns a summary plus a handle that the agent's code loads.")
prs.save(OUT)  # noqa: F821
print("saved", OUT)  # noqa: F821
