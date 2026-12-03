"""Build the Precedent presentation (9 slides, 16:9, navy + orange)."""
import sys

from pptx import Presentation
from pptx.dml.color import RGBColor
from pptx.enum.shapes import MSO_CONNECTOR, MSO_SHAPE
from pptx.enum.text import MSO_ANCHOR, PP_ALIGN
from pptx.oxml.ns import qn
from pptx.util import Emu, Inches, Pt

OUT = sys.argv[1]
FONT = "Aptos"
NAVY, PANEL, PANEL2, LINE = "070B16", "0F1729", "131D33", "26344F"
TEXT, MUTED, DIM = "E2E8F0", "94A3B8", "64748B"
ORANGE, ORANGE2 = "F97316", "FB923C"
BLUE, CYAN, GREEN, RED, VIOLET, AMBER = "3B82F6", "06B6D4", "22C55E", "EF4444", "A855F7", "F59E0B"

prs = Presentation()
prs.slide_width, prs.slide_height = Inches(13.333), Inches(7.5)
BLANK = prs.slide_layouts[6]


def rgb(h):
    return RGBColor.from_string(h)


def bg(slide):
    f = slide.background.fill
    f.solid()
    f.fore_color.rgb = rgb(NAVY)


def text(slide, x, y, w, h, runs, size=14, color=TEXT, bold=False, align=PP_ALIGN.LEFT, anchor=MSO_ANCHOR.TOP,
         spacing=1.1):
    """runs: str, or list of paragraphs; a paragraph is a str or list of (text, {opts})."""
    tb = slide.shapes.add_textbox(Inches(x), Inches(y), Inches(w), Inches(h))
    tf = tb.text_frame
    tf.word_wrap = True
    tf.margin_left = tf.margin_right = Inches(0.02)
    tf.margin_top = tf.margin_bottom = Inches(0.02)
    tf.vertical_anchor = anchor
    paras = runs if isinstance(runs, list) else [runs]
    for i, para in enumerate(paras):
        p = tf.paragraphs[0] if i == 0 else tf.add_paragraph()
        p.alignment = align
        p.line_spacing = spacing
        parts = para if isinstance(para, list) else [(para, {})]
        parts = [(x, {}) if isinstance(x, str) else x for x in parts]
        for t, o in parts:
            r = p.add_run()
            r.text = t
            r.font.name = FONT
            r.font.size = Pt(o.get("size", size))
            r.font.bold = o.get("bold", bold)
            r.font.italic = o.get("italic", False)
            r.font.color.rgb = rgb(o.get("color", color))
    return tb


def box(slide, x, y, w, h, fill=PANEL, line=LINE, radius=0.06, lw=1.0, shape=MSO_SHAPE.ROUNDED_RECTANGLE):
    s = slide.shapes.add_shape(shape, Inches(x), Inches(y), Inches(w), Inches(h))
    if shape == MSO_SHAPE.ROUNDED_RECTANGLE:
        s.adjustments[0] = radius
    s.fill.solid()
    s.fill.fore_color.rgb = rgb(fill)
    if line:
        s.line.color.rgb = rgb(line)
        s.line.width = Pt(lw)
    else:
        s.line.fill.background()
    s.shadow.inherit = False
    s.text_frame.text = ""
    return s


def card(slide, x, y, w, h, title, body, accent=ORANGE, title_size=13, body_size=11.5, fill=PANEL):
    box(slide, x, y, w, h, fill=fill)
    bar = box(slide, x, y + 0.12, 0.06, h - 0.24, fill=accent, line=None, radius=0.5)
    text(slide, x + 0.22, y + 0.12, w - 0.35, 0.4, title.upper(), size=title_size, bold=True, color=TEXT)
    text(slide, x + 0.22, y + 0.5, w - 0.35, h - 0.6, body, size=body_size, color=MUTED, spacing=1.15)
    return bar


def pill(slide, x, y, w, label, fill=ORANGE, color="FFFFFF", size=11, h=0.34):
    s = box(slide, x, y, w, h, fill=fill, line=None, radius=0.5)
    text(slide, x, y, w, h, label, size=size, bold=True, color=color, align=PP_ALIGN.CENTER, anchor=MSO_ANCHOR.MIDDLE)
    return s


def arrow(slide, x1, y1, x2, y2, color=ORANGE, width=2.0):
    c = slide.shapes.add_connector(MSO_CONNECTOR.STRAIGHT, Inches(x1), Inches(y1), Inches(x2), Inches(y2))
    c.line.color.rgb = rgb(color)
    c.line.width = Pt(width)
    ln = c.line._get_or_add_ln()
    tail = ln.makeelement(qn("a:tailEnd"), {"type": "triangle", "w": "med", "len": "med"})
    ln.append(tail)
    return c


def header(slide, kicker, title, n):
    bg(slide)
    box(slide, 0, 0, 13.333, 0.08, fill=ORANGE, line=None, shape=MSO_SHAPE.RECTANGLE)
    text(slide, 0.6, 0.35, 9, 0.3, kicker.upper(), size=12, bold=True, color=ORANGE)
    text(slide, 0.6, 0.62, 12, 0.7, title, size=30, bold=True, color=TEXT)
    text(slide, 11.9, 7.05, 0.9, 0.3, f"{n} / 9", size=10, color=DIM, align=PP_ALIGN.RIGHT)
    text(slide, 0.6, 7.05, 6, 0.3, "PRECEDENT · macro research agent", size=10, color=DIM, bold=True)


def notes(slide, t):
    slide.notes_slide.notes_text_frame.text = t


# ---------------- 1. Title ----------------
s = prs.slides.add_slide(BLANK)
bg(s)
box(s, 0, 0, 13.333, 0.08, fill=ORANGE, line=None, shape=MSO_SHAPE.RECTANGLE)
glow = s.shapes.add_shape(MSO_SHAPE.OVAL, Inches(9.55), Inches(0.85), Inches(3.3), Inches(3.3))
glow.fill.solid(); glow.fill.fore_color.rgb = rgb("1A2440"); glow.line.color.rgb = rgb(ORANGE); glow.line.width = Pt(2.5)
glow.shadow.inherit = False
inner = s.shapes.add_shape(MSO_SHAPE.OVAL, Inches(10.1), Inches(1.4), Inches(2.2), Inches(2.2))
inner.fill.solid(); inner.fill.fore_color.rgb = rgb(PANEL); inner.line.color.rgb = rgb(CYAN); inner.line.width = Pt(1.5)
inner.shadow.inherit = False
text(s, 10.1, 1.95, 2.2, 1.1, [[("MCP", {"color": CYAN, "bold": True})], [("RAG", {"color": VIOLET, "bold": True})],
                              [("AGENT", {"color": ORANGE, "bold": True})]], size=20, align=PP_ALIGN.CENTER,
     anchor=MSO_ANCHOR.MIDDLE)
text(s, 0.7, 1.55, 8, 0.4, "MACRO RESEARCH AGENT", size=16, bold=True, color=ORANGE)
text(s, 0.7, 1.95, 8, 1.2, "Precedent", size=66, bold=True)
text(s, 0.7, 3.25, 7.6, 1.2, "Every macro question has a precedent. Precedent finds the past episodes that match "
     "your question in FRED data, lines them up against today, and answers with a chart and a short, cited "
     "explanation in which every number is checked against the source.", size=17, color=MUTED, spacing=1.2)
x = 0.7
for lab, w, f in [("FRED data", 1.4, ORANGE), ("Local model · Ollama", 2.3, PANEL2), ("MCP + RAG + verified agent", 3.0, PANEL2),
                  ("$0 per question", 1.8, PANEL2)]:
    pill(s, x, 4.75, w, lab, fill=f, color="FFFFFF" if f == ORANGE else TEXT, size=12, h=0.42)
    x += w + 0.15
text(s, 0.7, 5.6, 8, 0.4, [[("Layers in the app:  ", {"color": DIM}), ("ContextFabric", {"color": CYAN, "bold": True}),
                           ("  (MCP) · ", {"color": DIM}), ("Knowledge-Grounded Generation", {"color": VIOLET, "bold": True}),
                           ("  (RAG) · ", {"color": DIM}), ("Prism", {"color": ORANGE, "bold": True}), ("  (agent)", {"color": DIM})]],
     size=13)
text(s, 0.7, 6.95, 8, 0.3, "Stack: smolagents · Ollama (qwen2.5-coder:7b, nomic-embed-text) · pandas · matplotlib · "
     "Streamlit · SQLite · Docker · FRED", size=11, color=DIM)
notes(s, "Precedent answers macro questions by finding comparable past episodes in FRED data. It runs entirely on a "
         "laptop: a free FRED key, a local model through Ollama, no hosted inference, so each question costs nothing.")

# ---------------- 2. What it does ----------------
s = prs.slides.add_slide(BLANK)
header(s, "What it does", "A question in, a cited answer and a chart out", 2)
box(s, 0.6, 1.6, 4.1, 1.15, fill=PANEL2, line=ORANGE)
text(s, 0.8, 1.7, 3.8, 0.3, "THE QUESTION", size=11, bold=True, color=ORANGE)
text(s, 0.8, 2.0, 3.8, 0.7, "“How did unemployment respond to the last three rate-hike cycles?”", size=15, bold=True)
arrow(s, 2.65, 2.8, 2.65, 3.25)
steps = [("1", "Recall", "notes give the cycle start dates: 2004-06-30, 2015-12-16, 2022-03-16", VIOLET),
         ("2", "Fetch", "event_window(UNRATE, those dates) through ContextFabric", CYAN),
         ("3", "Analyse", "Prism writes and runs pandas code in a sandbox, draws the chart", ORANGE),
         ("4", "Verify", "units, date coverage, every number recomputed from FRED", GREEN)]
for i, (n, t, d, c) in enumerate(steps):
    y = 3.3 + i * 0.86
    box(s, 0.6, y, 4.1, 0.74)
    pill(s, 0.75, y + 0.2, 0.36, n, fill=c, size=12)
    text(s, 1.25, y + 0.08, 3.4, 0.3, t.upper(), size=12, bold=True)
    text(s, 1.25, y + 0.36, 3.4, 0.4, d, size=10.5, color=MUTED)
box(s, 5.0, 1.6, 7.75, 3.3)
text(s, 5.25, 1.72, 7.3, 0.3, "REAL ANSWER FROM THE LAPTOP RUN (qwen2.5-coder:7b)", size=11, bold=True, color=ORANGE)
text(s, 5.25, 2.05, 7.3, 2.0, [
    [("In the 2022 cycle unemployment was 3.7 ", {}), ("[UNRATE, Percent, as of 2022-03-01]", {"color": ORANGE2, "size": 11}),
     (" at the first hike and 4.2 ", {}), ("[UNRATE, Percent, as of 2025-03-01]", {"color": ORANGE2, "size": 11}),
     (" three years later. In the 2015 cycle it changed by -1.1 ", {}),
     ("[UNRATE, percentage points, 2015-12-01 to 2018-12-01]", {"color": ORANGE2, "size": 11}),
     (", ending at 3.9. In the 2004 cycle it changed by -1, ending at 4.6.", {})]], size=13.5, spacing=1.25)
for i, (lab, val, c) in enumerate([("Verification", "PASSED", GREEN), ("Agent steps", "4", TEXT), ("Figures re-checked", "6 of 6", TEXT),
                                   ("Time on laptop CPU", "16.5 min", TEXT)]):
    x = 5.25 + i * 1.85
    box(s, x, 3.95, 1.7, 0.78, fill=PANEL2)
    text(s, x + 0.12, 4.0, 1.5, 0.3, lab.upper(), size=9, bold=True, color=DIM)
    text(s, x + 0.12, 4.25, 1.5, 0.45, val, size=18, bold=True, color=c)
box(s, 5.0, 5.1, 7.75, 1.75)
text(s, 5.25, 5.2, 7.3, 0.3, "THE DATA BEHIND IT (FRED UNRATE, percent, months from the first hike)", size=11, bold=True,
     color=ORANGE)
rows = [("", "−12", "0", "+12", "+24", "+36"), ("2004 cycle", "6.3", "5.6", "5.0", "4.6", "4.6"),
        ("2015 cycle", "5.6", "5.0", "4.7", "4.1", "3.9"), ("2022 cycle", "6.1", "3.7", "3.5", "3.9", "4.2")]
for r, row in enumerate(rows):
    for cidx, v in enumerate(row):
        text(s, 5.3 + cidx * 1.2, 5.55 + r * 0.3, 1.2, 0.3, v, size=11.5, bold=(r == 0 or cidx == 0),
             color=TEXT if r else DIM, align=PP_ALIGN.LEFT if cidx == 0 else PP_ALIGN.CENTER)
notes(s, "This is the real output from the first live run on a Windows laptop. The model chose UNRATE after the "
         "notes supplied the three hike dates, wrote its own pandas code, made the chart and passed all four "
         "verification checks. The table is the real FRED event-window output for the same question.")

# ---------------- 3. Why it is an agent ----------------
s = prs.slides.add_slide(BLANK)
header(s, "Why it is an agent", "It chooses tools, loops on failure, and checks itself", 3)
cols = [("Tools", CYAN, ["FRED series search", "Series info, data fetch", "Event windows, alignment",
                         "Python execution (sandbox)", "recall() over the notes"]),
        ("Loop", ORANGE, ["Wrong frequency or too-short history?", "the tool returns a clear error", "→ search again, pick another series",
                          "Step cap: 12 (+4 for one revision)", "Blocked import → recovers"]),
        ("Check", GREEN, ["Chart axis units = series_info units", "Data covers the requested window",
                          "Every number recomputed from FRED", "Answer under 200 words", "Fails → revise once → re-check"])]
for i, (t, c, items) in enumerate(cols):
    x = 0.6 + i * 2.75
    box(s, x, 1.6, 2.55, 3.55)
    pill(s, x + 0.2, 1.78, 1.2, t.upper(), fill=c, size=12)
    text(s, x + 0.2, 2.3, 2.2, 2.8, [[("• " + it, {})] for it in items], size=12, color=TEXT, spacing=1.25)
# loop diagram
lx = 9.0
loop = [("Question", PANEL2, TEXT), ("recall() notes", PANEL2, VIOLET), ("Write code", PANEL2, ORANGE),
        ("Run tools in sandbox", PANEL2, CYAN), ("Observe result", PANEL2, TEXT), ("final_answer()", PANEL2, ORANGE),
        ("Verify", PANEL2, GREEN)]
for i, (t, f, c) in enumerate(loop):
    y = 1.6 + i * 0.5
    box(s, lx, y, 2.6, 0.38, fill=f, line=c)
    text(s, lx, y, 2.6, 0.38, t, size=11.5, bold=True, color=c, align=PP_ALIGN.CENTER, anchor=MSO_ANCHOR.MIDDLE)
    if i < len(loop) - 1:
        arrow(s, lx + 1.3, y + 0.38, lx + 1.3, y + 0.5, color=DIM, width=1.2)
# retry loop back from Observe to Write code
c1 = arrow(s, lx + 2.6, 1.6 + 4 * 0.5 + 0.19, lx + 3.2, 1.6 + 4 * 0.5 + 0.19, color=RED, width=1.5)
arrow(s, lx + 3.2, 1.6 + 4 * 0.5 + 0.19, lx + 3.2, 1.6 + 2 * 0.5 + 0.19, color=RED, width=1.5)
arrow(s, lx + 3.2, 1.6 + 2 * 0.5 + 0.19, lx + 2.6, 1.6 + 2 * 0.5 + 0.19, color=RED, width=1.5)
text(s, lx + 2.65, 2.15, 1.2, 0.5, "error →\nretry", size=10, color=RED, bold=True)
text(s, lx + 2.65, 4.55, 1.2, 0.5, "fails →\nrevise once", size=10, color=GREEN, bold=True)
box(s, 0.6, 5.4, 12.15, 1.4, fill=PANEL2)
text(s, 0.85, 5.5, 11.7, 1.25, [
    [("Proven live on the laptop: ", {"bold": True, "color": GREEN}),
     ("tools and the check. The real run chose UNRATE, wrote its own code and passed all four checks in 4 steps.", {})],
    [("Proven in tests, live test pending: ", {"bold": True, "color": AMBER}),
     ("the retry loop. A scripted run shows the refusal (recall first), the too-short series error, the search "
      "again, the blocked import, the failed check and the revision. Live proof: ask about U-6 unemployment "
      "around 1990 (the series starts in 1994).", {})]], size=12.5, spacing=1.25)
notes(s, "Three things make it an agent rather than a script: it decides which tools to call, it loops when a tool "
         "fails, and a separate check must pass before the user sees an answer. Be clear that the retry behaviour "
         "is so far proven with a scripted model in tests.")

# ---------------- 4. Architecture ----------------
s = prs.slides.add_slide(BLANK)
header(s, "How it all works", "Architecture: three layers, one local machine", 4)
# UI
box(s, 0.6, 1.45, 12.15, 0.9, fill=PANEL2, line=ORANGE)
text(s, 0.8, 1.55, 3.0, 0.3, "STREAMLIT UI", size=12, bold=True, color=ORANGE)
text(s, 0.8, 1.8, 11.7, 0.5, "Economic Lens  ·  Ask Prism pop-up  ·  World map + country pages  ·  Analysis (Precedent "
     "finder, Cycle comparison, Recession signals, Lead-lag lab)  ·  Chat with /chart", size=12, color=TEXT)
# agent
box(s, 4.25, 2.6, 4.85, 2.15, line=ORANGE, lw=1.5)
text(s, 4.45, 2.68, 4.5, 0.3, "PRISM · AGENT LAYER", size=13, bold=True, color=ORANGE)
text(s, 4.45, 3.0, 4.5, 1.7, [["smolagents CodeAgent"], ["qwen2.5-coder:7b via Ollama (local)"],
                             ["SandboxedExecutor: pandas, numpy, matplotlib only"], ["Verifier + one revision · answer cache"]],
     size=11.5, color=MUTED, spacing=1.2)
# rag
box(s, 0.6, 2.6, 3.3, 2.15, line=VIOLET, lw=1.5)
text(s, 0.8, 2.68, 3.0, 0.5, "KNOWLEDGE-GROUNDED GENERATION · RAG", size=11.5, bold=True, color=VIOLET)
text(s, 0.8, 3.2, 3.0, 1.5, [["5 markdown notes → 23 passages"], ["+ 25 glossary series"], ["nomic-embed-text vectors in SQLite"],
                            ["recall(question) → top 3"]], size=11, color=MUTED, spacing=1.2)
# mcp
box(s, 9.45, 2.6, 3.3, 2.15, line=CYAN, lw=1.5)
text(s, 9.65, 2.68, 3.0, 0.3, "CONTEXTFABRIC · MCP", size=12, bold=True, color=CYAN)
text(s, 9.65, 3.0, 3.0, 1.7, [["MCP server (stdio)"], ["5 FRED tools"], ["Handles, not rows"], ["SQLite cache, 0.6 s spacing,"],
                             ["429 backoff"]], size=11, color=MUTED, spacing=1.15)
arrow(s, 6.68, 2.35, 6.68, 2.6, color=ORANGE)
arrow(s, 4.25, 3.68, 3.9, 3.68, color=VIOLET)
arrow(s, 9.1, 3.68, 9.45, 3.68, color=CYAN)
text(s, 3.55, 3.25, 0.8, 0.3, "recall", size=10, color=VIOLET, bold=True)
text(s, 9.05, 3.25, 0.8, 0.3, "MCP", size=10, color=CYAN, bold=True)
# bottom
box(s, 0.6, 5.1, 3.3, 1.65, fill=PANEL2)
text(s, 0.8, 5.18, 3.0, 0.3, "OLLAMA · LOCALHOST:11434", size=11.5, bold=True, color=TEXT)
text(s, 0.8, 5.5, 3.0, 1.2, [["/api/chat → qwen2.5-coder:7b"], ["/api/embed → nomic-embed-text"], ["Nothing leaves the PC"]],
     size=11, color=MUTED)
box(s, 4.25, 5.1, 4.85, 1.65, fill=PANEL2)
text(s, 4.45, 5.18, 4.5, 0.3, "SQLITE · ONE LOCAL FILE", size=11.5, bold=True, color=TEXT)
text(s, 4.45, 5.5, 4.5, 1.2, [["fred_cache · fred_call_log · handles"], ["kb_passages · kb_series · answers"],
                             ["world_catalog"]], size=11, color=MUTED)
box(s, 9.45, 5.1, 3.3, 1.65, fill=PANEL2)
text(s, 9.65, 5.18, 3.0, 0.3, "FRED API + COLLECTOR", size=11.5, bold=True, color=TEXT)
text(s, 9.65, 5.5, 3.0, 1.2, [["api.stlouisfed.org (free key)"], ["Daily collector 07:30"], ["Background refresh > 1 day"]],
     size=11, color=MUTED)
arrow(s, 2.25, 4.75, 2.25, 5.1, color=DIM, width=1.4)
arrow(s, 6.68, 4.75, 6.68, 5.1, color=DIM, width=1.4)
arrow(s, 11.1, 4.75, 11.1, 5.1, color=DIM, width=1.4)
notes(s, "The UI talks to Prism. Prism reads the notes through recall (RAG) and gets data only through the "
         "ContextFabric MCP server, never from FRED directly. Ollama runs the model and the embeddings on the same "
         "machine. Everything persists in one SQLite file. A passive collector refreshes data daily at no inference cost.")

# ---------------- 5. MCP ----------------
s = prs.slides.add_slide(BLANK)
header(s, "How MCP works · ContextFabric", "The agent never touches FRED: it asks an MCP server", 5)
text(s, 0.6, 1.45, 12, 0.6, "MCP (Model Context Protocol) is a standard way for an AI agent to use outside tools. "
     "ContextFabric is our MCP server: it runs as a separate process, and the agent talks to it as an MCP client "
     "over stdio (JSON-RPC).", size=13.5, color=MUTED, spacing=1.2)
tools = [("search_series(query, limit)", "find series by keywords"), ("series_info(series_id)", "units, frequency, date range"),
         ("get_observations(id, start, end)", "fetch a series"), ("align_series(ids, freq, how)", "one frequency; refuses to invent data"),
         ("event_window(id, dates, before, after)", "episodes aligned on t = 0")]
box(s, 0.6, 2.25, 5.6, 3.05)
text(s, 0.8, 2.33, 5.2, 0.3, "THE 5 TOOLS", size=12, bold=True, color=CYAN)
for i, (t, d) in enumerate(tools):
    text(s, 0.8, 2.7 + i * 0.5, 5.3, 0.5, [[(t, {"bold": True, "color": TEXT, "size": 12})], [(d, {"color": MUTED, "size": 10.5})]],
         spacing=1.0)
box(s, 6.45, 2.25, 6.3, 3.05)
text(s, 6.65, 2.33, 6.0, 0.3, "CONTEXT DISCIPLINE: SUMMARIES, NOT ROWS", size=12, bold=True, color=CYAN)
text(s, 6.65, 2.7, 6.0, 0.5, "A tool stores the data under a named handle and returns only a short summary. The "
     "agent's code loads the data by handle, so a 7B model writes code instead of reading hundreds of numbers.",
     size=11.5, color=MUTED, spacing=1.15)
box(s, 6.65, 3.55, 5.9, 1.6, fill="0B1222", line=LINE)
text(s, 6.8, 3.62, 5.7, 1.5, ['{ "handle": "unrate_ew_3", "series_id": "UNRATE",', '  "units": "Percent", "rows": 49,',
                               '  "columns": ["2004-06-30", "2015-12-16", "2022-03-16"],',
                               '  "paths": [{ "t0_value": 5.6, "complete": true }, …] }'], size=11, color=ORANGE2, spacing=1.1)
# flow
flow = [("Prism code", ORANGE), ("MCP client", CYAN), ("ContextFabric server", CYAN), ("SQLite cache", TEXT), ("FRED API", TEXT)]
for i, (t, c) in enumerate(flow):
    x = 0.6 + i * 2.5
    box(s, x, 5.6, 2.1, 0.55, fill=PANEL2, line=c)
    text(s, x, 5.6, 2.1, 0.55, t, size=12, bold=True, color=c, align=PP_ALIGN.CENTER, anchor=MSO_ANCHOR.MIDDLE)
    if i < len(flow) - 1:
        arrow(s, x + 2.1, 5.875, x + 2.5, 5.875, color=DIM, width=1.4)
text(s, 0.6, 6.3, 12.2, 0.6, "Cache hit → no network call. Network down → the last stored copy is served and flagged. "
     "Network calls are spaced 0.6 s apart (FRED allows 120 a minute); HTTP 429 is retried after 1, 2, 4, 8, 16 s.",
     size=12, color=MUTED, spacing=1.2)
notes(s, "Because data access goes through MCP, the agent could be swapped for any MCP client, and the same tools "
         "power Ask Prism, the World map and the Analysis pages.")

# ---------------- 6. RAG ----------------
s = prs.slides.add_slide(BLANK)
header(s, "How RAG works · Knowledge-Grounded Generation", "The agent looks things up before it acts", 6)
pipe = [("5 notes", "Fed hiking + cutting cycles, NBER recessions, series glossary, interpretation"),
        ("Split", "one passage per section: 23 passages, plus 25 glossary series entries"),
        ("Embed", "nomic-embed-text via Ollama /api/embed (local)"),
        ("Store", "normalised vectors in SQLite"),
        ("recall(q)", "embed the question, cosine similarity, top 3 with source files")]
for i, (t, d) in enumerate(pipe):
    x = 0.6 + i * 2.48
    box(s, x, 1.55, 2.25, 1.75, line=VIOLET if i in (2, 4) else LINE)
    text(s, x + 0.15, 1.65, 2.0, 0.35, t.upper(), size=13, bold=True, color=VIOLET)
    text(s, x + 0.15, 2.05, 2.0, 1.2, d, size=11, color=MUTED, spacing=1.15)
    if i < 4:
        arrow(s, x + 2.25, 2.42, x + 2.48, 2.42, color=VIOLET, width=1.6)
uses = [("Recall first", "For any question about a past period, the data tools refuse to run until recall() has been "
         "called, so dates come from the notes, not from the model's memory."),
        ("Event dates", "“last three hiking cycles” → 2004-06-30, 2015-12-16, 2022-03-16, read from fed_hiking_cycles.md."),
        ("Series choice", "Ask Prism ranks the glossary entries against the question to pick FRED series."),
        ("Today's readings", "Each dashboard insight turns today's value into a question (curve inverted? inflation above "
         "2%?) and retrieves the matching note; chart shading uses recession and cycle dates from the notes.")]
for i, (t, d) in enumerate(uses):
    x = 0.6 + (i % 2) * 6.15
    y = 3.6 + (i // 2) * 1.35
    card(s, x, y, 6.0, 1.2, t, d, accent=VIOLET, body_size=11)
box(s, 0.6, 6.35, 12.15, 0.55, fill=PANEL2)
text(s, 0.8, 6.38, 11.8, 0.5, [[("Trust: ", {"bold": True, "color": GREEN}),
                               ("uncertain facts are marked TODO in the notes, and python -m knowledge.verify_corpus checks every "
                                "date and series detail against FRED itself (DFEDTAR, DFEDTARU, USREC, metadata).", {})]],
     size=11.5, color=MUTED, anchor=MSO_ANCHOR.MIDDLE)
notes(s, "RAG gives the agent context FRED cannot: which past windows matter. Retrieval decides what to ask for; "
         "MCP then fetches it.")

# ---------------- 7. APIs ----------------
s = prs.slides.add_slide(BLANK)
header(s, "How the APIs run", "Three interfaces, all called from the laptop", 7)
apis = [("FRED REST API", ORANGE, ["api.stlouisfed.org/fred/…", "series/search · series · series/observations",
                                    "Free key from .env (FRED_API_KEY)", "JSON responses cached in SQLite",
                                    "Missing key → clear message with the sign-up link"]),
        ("Ollama HTTP API", VIOLET, ["localhost:11434", "/api/chat → qwen2.5-coder:7b (writes the code)",
                                      "/api/embed → nomic-embed-text (vectors)", "No hosted inference, no API cost",
                                      "Context window 16k tokens"]),
        ("MCP (stdio JSON-RPC)", CYAN, ["Agent process ↔ ContextFabric process", "list_tools / call_tool",
                                         "Errors come back as clear tool errors", "One long-lived connection for quick paths",
                                         "Same tools for every client"])]
for i, (t, c, items) in enumerate(apis):
    x = 0.6 + i * 4.1
    box(s, x, 1.55, 3.9, 2.55, line=c, lw=1.4)
    text(s, x + 0.2, 1.65, 3.6, 0.35, t.upper(), size=13, bold=True, color=c)
    text(s, x + 0.2, 2.05, 3.6, 2.0, [[("• " + it, {})] for it in items], size=11, color=MUTED, spacing=1.2)
box(s, 0.6, 4.3, 12.15, 2.55)
text(s, 0.8, 4.38, 11.8, 0.3, "ONE QUESTION, START TO FINISH", size=12, bold=True, color=ORANGE)
seq = ["UI sends the question to Prism", "Ollama /api/chat: the model plans and writes code",
       "Ollama /api/embed + SQLite: recall() returns notes", "MCP call_tool → ContextFabric → cache or FRED",
       "Sandbox runs pandas, saves the chart", "Verifier re-fetches values (cache hits), checks",
       "Answer + chart + citations shown, cached"]
for i, t in enumerate(seq):
    col, row = i % 4, i // 4
    x, y = 0.8 + col * 3.0, 4.8 + row * 0.95
    pill(s, x, y + 0.05, 0.34, str(i + 1), fill=ORANGE, size=11)
    text(s, x + 0.45, y, 2.45, 0.8, t, size=11.5, color=TEXT, spacing=1.1)
notes(s, "FRED is the only external network call, and repeat questions are served from the local cache. The daily "
         "collector (Windows Task Scheduler, 07:30) and the dashboard's background refresh keep the snapshot current.")

# ---------------- 8. Product ----------------
s = prs.slides.add_slide(BLANK)
header(s, "What you can do with it", "One portal: dashboard, world view, analysis, agent", 8)
feats = [("Economic Lens", ORANGE, "US dashboard from local data in about a second. Range 1D–20Y; cards with "
          "10-year rings and trend lines; insights matched to today's readings."),
         ("Ask Prism", ORANGE, "Pop-up. Dashboard tab in seconds (retrieval + MCP); Analysis tab runs the full agent and "
          "verifies every number."),
         ("World", CYAN, "Click any country on the map. Series are found on FRED; anything missing says “Not available "
          "on FRED”; stale series are flagged."),
         ("Precedent finder", VIOLET, "Past months most like today on six indicators, and what happened 6, 12 and 24 "
          "months later, including recessions."),
         ("Cycle comparison", VIOLET, "Hiking cycles, cuts or recessions side by side with the average path and its range."),
         ("Recession signals", VIOLET, "Sahm rule, yield-curve inversions, real policy rate, payroll momentum, each with "
          "its track record."),
         ("Lead-lag lab", VIOLET, "How many months one series leads another, and how strongly. Correlation, not causation."),
         ("Chat", ORANGE, "Follow-up questions, and /chart for instant FRED graphs (add yoy for inflation).")]
for i, (t, c, d) in enumerate(feats):
    x = 0.6 + (i % 4) * 3.07
    y = 1.55 + (i // 4) * 2.65
    card(s, x, y, 2.92, 2.45, t, d, accent=c, title_size=13, body_size=11.5)
notes(s, "The dashboard and analysis pages use no model at all, so they are fast. The agent is used where language "
         "and reasoning are needed: Ask Prism's Analysis tab, Analyze and Chat.")

# ---------------- 9. Trust ----------------
s = prs.slides.add_slide(BLANK)
header(s, "Trust, testing and limits", "Built to show its work and to refuse invented numbers", 9)
stats = [("69", "automated tests pass", GREEN), ("155 / 155", "displayed numbers re-derived from raw FRED", GREEN),
         ("47 / 47", "checks that every number follows a new FRED release", GREEN), ("5 / 5", "invented-number attempts caught", GREEN)]
for i, (v, l, c) in enumerate(stats):
    x = 0.6 + i * 3.07
    box(s, x, 1.55, 2.92, 1.25)
    text(s, x + 0.2, 1.62, 2.6, 0.6, v, size=28, bold=True, color=c)
    text(s, x + 0.2, 2.2, 2.6, 0.55, l, size=11, color=MUTED, spacing=1.1)
card(s, 0.6, 3.05, 6.0, 2.0, "How hallucinations are blocked",
     [[("• Every number must carry [series, units, date] and is recomputed from FRED", {})],
      [("• Dates come from the notes (recall first), not model memory", {})],
      [("• Chart units must match FRED metadata; coverage is checked", {})],
      [("• Answers built on old data are not reused after a refresh", {})]], accent=GREEN, body_size=11.5)
card(s, 6.75, 3.05, 6.0, 2.0, "Honest limits",
     [[("• A 7B model on a laptop CPU takes 10–20 minutes per full answer", {})],
      [("• A number written in words (“five percent”) would slip past the check", {})],
      [("• International FRED series lag the US and some are discontinued", {})],
      [("• Past episodes are precedents, not forecasts", {})]], accent=AMBER, body_size=11.5)
box(s, 0.6, 5.3, 12.15, 1.5, fill=PANEL2, line=ORANGE)
text(s, 0.8, 5.38, 11.8, 0.3, "NEXT STEPS", size=12, bold=True, color=ORANGE)
text(s, 0.8, 5.7, 11.8, 1.1, [
    [("1. ", {"bold": True, "color": ORANGE}), ("Live retry test: U-6 unemployment around the 1990 recession (series starts 1994).", {})],
    [("2. ", {"bold": True, "color": ORANGE}), ("Run the 5 evals with qwen2.5-coder:7b and a larger model, and compare.", {})],
    [("3. ", {"bold": True, "color": ORANGE}), ("Run python -m knowledge.verify_corpus against FRED; give Prism the analysis tools.", {})]],
     size=12.5, spacing=1.2)
notes(s, "Test counts are from the offline suite (synthetic FRED data and a scripted model). The live laptop run "
         "proved the agent end to end on real data once; the evals and the retry test are the next live proofs.")

prs.save(OUT)
print("saved", OUT)
