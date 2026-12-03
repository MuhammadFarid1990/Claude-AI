import sys
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.patches import FancyBboxPatch, FancyArrowPatch

OUT = sys.argv[1]
fig, ax = plt.subplots(figsize=(7.4, 3.3), dpi=220)
ax.set_xlim(0, 100); ax.set_ylim(0, 46); ax.axis("off")
F = "DejaVu Sans"


def box(x, y, w, h, title, lines, color, fill="#ffffff"):
    ax.add_patch(FancyBboxPatch((x, y), w, h, boxstyle="round,pad=0.25,rounding_size=1.2", linewidth=1.3,
                                edgecolor=color, facecolor=fill))
    ax.text(x + 1, y + h - 1.4, title, fontsize=6.2, fontweight="bold", color=color, va="top", family=F)
    ax.text(x + 1, y + h - (7.4 if "\n" in title else 4.6), "\n".join(lines), fontsize=5.0, color="#334155", va="top", linespacing=1.3, family=F)


def arrow(x1, y1, x2, y2, color="#64748b", text=None, dx=0.6, dy=0.4):
    ax.add_patch(FancyArrowPatch((x1, y1), (x2, y2), arrowstyle="-|>", mutation_scale=7, color=color, linewidth=1))
    if text:
        ax.text((x1 + x2) / 2 + dx, (y1 + y2) / 2 + dy, text, fontsize=5, color=color, fontweight="bold", family=F)


O, C, V, G = "#ea580c", "#0891b2", "#7c3aed", "#475569"
box(0, 38, 100, 7.5, "STREAMLIT UI  (app.py, ui/)",
    ["Economic Lens · Ask Prism pop-up · World + country pages · Analysis: Precedent finder, Cycle comparison, "
     "Recession signals,", "Lead-lag lab · Analyze · Chat (/chart)"], O, "#fff7ed")
box(35, 15, 30, 20, "PRISM (AGENT)\nagent/",
    ["smolagents CodeAgent, MAX_STEPS 12 (+4)", "OllamaModel → qwen2.5-coder:7b",
     "SandboxedExecutor: pandas/numpy/matplotlib", "tools: recall, MCP wrappers, load,", "save_chart, cite, cite_change",
     "Verifier → one revision → answer cache"], O)
box(0, 15, 30, 20, "KNOWLEDGE-GROUNDED GEN. (RAG)\nknowledge/",
    ["5 markdown notes → 23 passages", "+ 25 glossary series entries", "nomic-embed-text (Ollama /api/embed)",
     "vectors in SQLite: kb_passages, kb_series", "recall(q) → cosine top 3 + sources", "history.py · verify_corpus.py"], V)
box(70, 15, 30, 20, "CONTEXTFABRIC (MCP)\nmcp_server/",
    ["FastMCP server over stdio", "search_series · series_info",
     "get_observations · align_series", "event_window", "HandleStore: summaries, not rows",
     "FredClient: SQLite cache, 0.6 s spacing,", "429 backoff 1→16 s, stale fallback"], C)
box(0, 0, 30, 12, "OLLAMA  localhost:11434", ["/api/chat  → qwen2.5-coder:7b", "/api/embed → nomic-embed-text",
                                                 "local: no hosted inference"], G, "#f8fafc")
box(35, 0, 30, 12, "SQLITE  data/precedent.db", ["fred_cache · fred_call_log · handles", "kb_passages · kb_series · answers",
                                                    "world_catalog"], G, "#f8fafc")
box(70, 0, 30, 12, "FRED API  +  passive collector", ["api.stlouisfed.org/fred (free key)",
                                                         "passive/collect.py: daily 07:30,", "background refresh > 1 day"], G, "#f8fafc")
arrow(50, 38, 50, 35.6, O)
arrow(35, 25, 30.6, 25, V, "recall", -2.4, 1.2)
arrow(65, 25, 69.4, 25, C, "MCP", -1.6, 1.2)
arrow(15, 15, 15, 12.4)
arrow(50, 15, 50, 12.4)
arrow(85, 15, 85, 12.4)
arrow(40, 15, 30.4, 10, "#94a3b8")
fig.savefig(OUT, bbox_inches="tight", facecolor="white")
