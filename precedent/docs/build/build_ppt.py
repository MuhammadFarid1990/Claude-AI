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
     ("the retry loop. Tests show the too-short-series error, the new search, the switch to another series, the "
      "blocked import, the failed check and the revision. The live test (U-6 around 1990) was still running at the "
      "time of writing.", {})]], size=12.5, spacing=1.25)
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
header(s, "How MCP works · ContextFabric", "The MCP process: how Prism gets FRED data", 5)
text(s, 0.6, 1.4, 12.2, 0.55, [[("MCP (Model Context Protocol)", {"bold": True, "color": TEXT}),
     (" is an open standard for giving an AI agent tools. ContextFabric is our MCP server; Prism is its client. "
      "Prism never calls FRED itself.", {})]], size=13, color=MUTED)
steps = [("1", "Connect", "Prism starts ContextFabric as a separate process and opens an MCP session over stdio "
          "(JSON-RPC). The server lists its 5 tools with their inputs.",
          "Why: a standard interface; any MCP client can reuse the same tools."),
         ("2", "Call", "Prism's code calls a tool, e.g. event_window(\"UNRATE\", [2004, 2015, 2022 dates], 12, 36). The "
          "call travels as an MCP call_tool request.", "Why: the agent works through tools it is allowed to use, not raw web access."),
         ("3", "Cache first", "The server builds a key from the call and checks SQLite. Fresh copy (data < 6 h, "
          "metadata < 7 days): answered with no network call.", "Why: repeat questions are instant and cost nothing."),
         ("4", "Fetch politely", "Otherwise it calls api.stlouisfed.org with the free key: 0.6 s between calls, "
          "429 retried after 1, 2, 4, 8, 16 s; network down → last stored copy.", "Why: FRED allows 120 calls a minute; demos survive a dead network."),
         ("5", "Store, summarise", "The data frame is saved under a handle (e.g. unrate_ew_3). Only a summary "
          "goes back: units, frequency, rows, dates, first/last values.", "Why: a 7B model writes code well but reads long tables badly."),
         ("6", "Use", "Prism's code calls load(\"unrate_ew_3\") inside the sandbox, analyses it with pandas and "
          "cites values with cite().", "Why: numbers come from data in code, not from the model's memory.")]
for i, (n, t, d, why) in enumerate(steps):
    x = 0.6 + (i % 3) * 4.1
    y = 2.1 + (i // 3) * 2.45
    box(s, x, y, 3.9, 2.25, line=CYAN if i in (1, 4) else LINE)
    pill(s, x + 0.18, y + 0.18, 0.38, n, fill=CYAN, size=12)
    text(s, x + 0.68, y + 0.17, 3.1, 0.4, t.upper(), size=13, bold=True, color=CYAN)
    text(s, x + 0.2, y + 0.65, 3.55, 1.05, d, size=11, color=TEXT, spacing=1.12)
    text(s, x + 0.2, y + 1.68, 3.55, 0.55, why, size=10, color=GREEN, spacing=1.05)
    if i % 3 < 2:
        arrow(s, x + 3.9, y + 1.1, x + 4.1, y + 1.1, color=CYAN, width=1.4)
text(s, 0.6, 7.0, 6, 0.3, "", size=1)
notes(s, "Walk through the six steps with the hiking-cycle question. Key points: MCP is the only door to the data, "
         "the cache makes it fast and free, and handles keep the model's context small so it writes code instead of "
         "reading numbers.")

# ---------------- 6. RAG ----------------
s = prs.slides.add_slide(BLANK)
header(s, "How RAG works · Knowledge-Grounded Generation", "The RAG process: retrieve first, then generate", 6)
text(s, 0.6, 1.4, 12.2, 0.55, [[("RAG (Retrieval-Augmented Generation)", {"bold": True, "color": TEXT}),
     (" means the model reads relevant notes before it answers, instead of relying on what it remembers. "
      "Everything runs locally.", {})]], size=13, color=MUTED)
steps = [("1", "Write notes", "5 short markdown files: Fed hiking and cutting cycles, NBER recessions, a series "
          "glossary, interpretation notes. Uncertain facts marked TODO.", "Why: FRED has the data, not which dates matter."),
         ("2", "Index", "Split by section → 23 passages + 25 glossary entries. nomic-embed-text (Ollama /api/embed) "
          "turns each into a vector, stored in SQLite.", "Why: meaning-based search, local and free; rebuilt when notes change."),
         ("3", "Retrieve", "Before Prism starts, the question is embedded and compared by cosine similarity; the "
          "top 3 passages come back with their source files.", "Why: one step saved, and the agent starts with facts."),
         ("4", "Ground", "The passages go into Prism's task: “last three hiking cycles” → 2004-06-30, 2015-12-16, "
          "2022-03-16 from fed_hiking_cycles.md.", "Why: dates come from notes, not the model's memory."),
         ("5", "Guard", "If a question names a past period and no notes were retrieved, the data tools refuse to run "
          "until recall() is called.", "Why: it cannot skip the lookup."),
         ("6", "Verify the notes", "python -m knowledge.verify_corpus checks every date and series detail in the "
          "notes against FRED itself (DFEDTAR/DFEDTARU, USREC, metadata).", "Why: the notes are checked against the source too.")]
for i, (n, t, d, why) in enumerate(steps):
    x = 0.6 + (i % 3) * 4.1
    y = 2.1 + (i // 3) * 2.45
    box(s, x, y, 3.9, 2.25, line=VIOLET if i in (2, 3) else LINE)
    pill(s, x + 0.18, y + 0.18, 0.38, n, fill=VIOLET, size=12)
    text(s, x + 0.68, y + 0.17, 3.1, 0.4, t.upper(), size=13, bold=True, color=VIOLET)
    text(s, x + 0.2, y + 0.65, 3.55, 1.05, d, size=11, color=TEXT, spacing=1.12)
    text(s, x + 0.2, y + 1.68, 3.55, 0.55, why, size=10, color=GREEN, spacing=1.05)
    if i % 3 < 2:
        arrow(s, x + 3.9, y + 1.1, x + 4.1, y + 1.1, color=VIOLET, width=1.4)
notes(s, "RAG decides what to ask for; MCP then fetches it. The same retrieval powers the dashboard's insights "
         "(today's reading becomes the question), chart shading (recession and cycle dates) and Ask Prism's series choice.")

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
seq = ["UI shows an instant view in ~2 s (RAG + MCP, no model)", "Ollama /api/embed + SQLite: notes retrieved first",
       "Ollama /api/chat: the model plans and writes code", "MCP call_tool → ContextFabric → cache or FRED",
       "Sandbox runs pandas, saves the chart", "Verifier re-fetches values (cache hits), checks",
       "Answer + chart + citations shown, cached"]
for i, t in enumerate(seq):
    col, row = i % 4, i // 4
    x, y = 0.8 + col * 3.0, 4.8 + row * 0.95
    pill(s, x, y + 0.05, 0.34, str(i + 1), fill=ORANGE, size=11)
    text(s, x + 0.45, y, 2.45, 0.8, t, size=11.5, color=TEXT, spacing=1.1)
notes(s, "FRED is the only external network call, and repeat questions are served from the local cache. The daily "
         "collector (Windows Task Scheduler, 07:30) and the dashboard's background refresh keep the snapshot current.")

# ---------------- 8. Justification ----------------
s = prs.slides.add_slide(BLANK)
header(s, "Why it is built this way", "Every design choice has a reason", 8)
rows = [("Agent, not a script", "Questions vary; an agent chooses series and tools, recovers from errors, and "
         "writes the analysis in code. A script handles one question shape.", ORANGE),
        ("Code-writing agent (smolagents)", "Writing pandas is more reliable than asking a 7B model to do arithmetic "
         "in text; every computation is visible and re-runnable.", ORANGE),
        ("MCP for data", "One standard door to FRED: the agent, Ask Prism, World and Analysis share the same "
         "tools, cache and rate limits.", CYAN),
        ("Handles, not rows", "Keeps the model's context small and fast; it reads summaries and computes on the data.", CYAN),
        ("RAG for context", "Dates and series choices come from checked notes, not model memory, the main source of "
         "invented facts.", VIOLET),
        ("Deterministic verifier", "Code, not another model: it recomputes every cited number from FRED and rejects "
         "wrong units, wrong dates and uncited numbers.", GREEN),
        ("Local model (Ollama)", "No hosted inference: $0 per question, data stays on the PC, works offline from cache.", AMBER),
        ("SQLite + daily collector", "One file, no server. Passive refresh costs no inference; the active layer runs only when asked.", AMBER)]
for i, (t, d, c) in enumerate(rows):
    x = 0.6 + (i % 2) * 6.15
    y = 1.5 + (i // 2) * 1.35
    card(s, x, y, 6.0, 1.22, t, d, accent=c, title_size=12.5, body_size=11)
notes(s, "Use this slide to answer 'why not just call an LLM API?': cost, privacy, and above all trust, because "
         "every number is recomputed from FRED before it is shown.")

# ---------------- 9. Proof ----------------
s = prs.slides.add_slide(BLANK)
header(s, "Proof", "Tested on the laptop, against real FRED data", 9)
live = [("Answers the hike-cycle question", "UNRATE found, data pulled with event_window, 4 code steps, chart, 63 words", "PROVEN", GREEN),
        ("Verifies units and dates", "Units, coverage and all 6 figures recomputed from FRED: passed", "PROVEN", GREEN),
        ("Rejects bad answers (real data)", "Wrong unit label, wrong date (FRED: 5.4, not 5.6) and invented 7.9%", "PROVEN", GREEN),
        ("Tools: data fetch + Python", "event_window and sandboxed pandas used live", "PROVEN", GREEN),
        ("Tool: FRED series search", "In the live run the notes led straight to UNRATE; search is tested and now always used first", "PARTLY", AMBER),
        ("Loop: switches series", "U-6 (starts 1994) for 1990: proven in tests; live run was in progress at the time of writing", "PENDING", AMBER),
        ("FRED API, free key", "api.stlouisfed.org answered through ContextFabric", "PROVEN", GREEN),
        ("Local model, $0", "qwen2.5-coder:7b + nomic-embed-text on localhost; no hosted keys", "PROVEN", GREEN),
        ("Stack + Docker", "smolagents, pandas, Streamlit; image built and ran (health OK, non-root)", "PROVEN", GREEN)]
box(s, 0.6, 1.45, 8.3, 5.45)
for i, (t, ev, st_, c) in enumerate(live):
    y = 1.58 + i * 0.585
    pill(s, 0.75, y + 0.05, 1.05, st_, fill=c, size=9.5, h=0.3)
    text(s, 1.95, y, 6.8, 0.3, t, size=12, bold=True)
    text(s, 1.95, y + 0.26, 6.8, 0.3, ev, size=9.8, color=MUTED)
for i, (v, l) in enumerate([("70", "automated tests pass"), ("155 / 155", "displayed numbers re-derived from raw FRED"),
                            ("2.4 s", "instant view while the agent works"), ("5 / 5", "invented-number attempts caught")]):
    y = 1.45 + i * 1.12
    box(s, 9.15, y, 3.6, 1.0)
    text(s, 9.35, y + 0.06, 3.3, 0.5, v, size=24, bold=True, color=GREEN)
    text(s, 9.35, y + 0.58, 3.3, 0.4, l, size=10.5, color=MUTED)
box(s, 9.15, 5.95, 3.6, 0.95, fill=PANEL2, line=AMBER)
text(s, 9.3, 6.0, 3.35, 0.9, [[("Limits: ", {"bold": True, "color": AMBER}),
                              ("a 7B model on a laptop CPU takes minutes per step; precedents are not forecasts.", {})]],
     size=10.5, color=MUTED)
notes(s, "Every line marked PROVEN was observed live on the Windows laptop with real FRED data, except the Docker "
         "build, which was built and run in a Linux container. PARTLY and PENDING are stated as they are.")

prs.save(OUT)
print("saved", OUT)
