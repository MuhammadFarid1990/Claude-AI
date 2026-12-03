"""One-page technical architecture brief (Word)."""
import sys

from docx import Document
from docx.enum.table import WD_TABLE_ALIGNMENT
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Cm, Pt, RGBColor

OUT, IMG = sys.argv[1], sys.argv[2]
ORANGE, NAVY, MUTED = RGBColor(0xEA, 0x58, 0x0C), RGBColor(0x0F, 0x17, 0x29), RGBColor(0x47, 0x55, 0x69)
FONT = "Aptos"

d = Document()
sec = d.sections[0]
sec.page_width, sec.page_height = Cm(21.0), Cm(29.7)
for side in ("left_margin", "right_margin"):
    setattr(sec, side, Cm(1.5))
sec.top_margin, sec.bottom_margin = Cm(1.2), Cm(1.1)
st = d.styles["Normal"]
st.font.name, st.font.size = FONT, Pt(8.9)
st.element.rPr.rFonts.set(qn("w:eastAsia"), FONT)
st.paragraph_format.space_after = Pt(0)
st.paragraph_format.line_spacing = 1.0


def para(text_runs, size=8.9, space_after=1.5, align=None, color=None, bold=False):
    p = d.add_paragraph()
    p.paragraph_format.space_after = Pt(space_after)
    if align:
        p.alignment = align
    runs = text_runs if isinstance(text_runs, list) else [(text_runs, {})]
    for t, o in runs:
        r = p.add_run(t)
        r.font.name, r.font.size = FONT, Pt(o.get("size", size))
        r.bold = o.get("bold", bold)
        r.italic = o.get("italic", False)
        c = o.get("color", color)
        if c is not None:
            r.font.color.rgb = c
    return p


def heading(t):
    p = para([(t.upper(), {"bold": True, "color": ORANGE, "size": 9.4})], space_after=1)
    p.paragraph_format.space_before = Pt(3.5)
    pPr = p._p.get_or_add_pPr()
    bdr = OxmlElement("w:pBdr")
    b = OxmlElement("w:bottom")
    for k, v in (("w:val", "single"), ("w:sz", "4"), ("w:space", "1"), ("w:color", "F97316")):
        b.set(qn(k), v)
    bdr.append(b)
    pPr.append(bdr)


def bullet(label, body):
    para([("• ", {"color": ORANGE, "bold": True}), (label, {"bold": True, "color": NAVY}), (body, {})], space_after=1)


title = para([("Precedent", {"bold": True, "size": 18, "color": NAVY}),
              ("   Technical architecture · one-page brief", {"size": 10, "color": MUTED})], space_after=0)
para([("A local macro research agent: a question in, a chart and a cited answer out, from FRED data. "
       "Runs on one machine with a free FRED key and a local model; no hosted inference.", {"color": MUTED})],
     space_after=3)
d.add_picture(IMG, width=Cm(18.0))
d.paragraphs[-1].alignment = WD_ALIGN_PARAGRAPH.CENTER
d.paragraphs[-1].paragraph_format.space_after = Pt(1)

heading("1 · Prism, the agent layer  (agent/)")
bullet("Loop: ", "smolagents CodeAgent. Each step the model (qwen2.5-coder:7b via a stdlib Ollama adapter, /api/chat, "
       "16k context) writes Python; the SandboxedExecutor (AST interpreter, imports limited to pandas, numpy, matplotlib) "
       "runs it with the tools as functions; output goes back as the next observation. Cap: MAX_STEPS = 12.")
bullet("Tools: ", "recall(), the five MCP wrappers, load(handle), save_chart(), cite(), cite_change(). Data tools refuse "
       "to run before recall() when the question names a past period; tool errors (coverage, frequency) drive retries.")
bullet("Verifier (deterministic code, not an LLM): ", "chart y-label vs series_info units · data covers the window · "
       "every number carries [series, units, date] and is recomputed from FRED · under 200 words. On failure: one "
       "revision (4 steps), then re-check. Answers cached per (question, model), discarded when their data refreshes.")

heading("2 · ContextFabric, the MCP layer  (mcp_server/)")
bullet("Server: ", "FastMCP over stdio (JSON-RPC); the agent is an MCP client (smolagents MCPClient). Tools: "
       "search_series, series_info, get_observations, align_series (refuses to upsample), event_window (paths aligned on t=0).")
bullet("Context discipline: ", "data is stored under a handle in SQLite; tools return only a summary (handle, units, "
       "frequency, rows, range, first/last). The model's code loads frames by handle.")
bullet("FredClient: ", "responses cached by call signature with a timestamp (TTL 6 h for data, 7 days for metadata); "
       "0.6 s between network calls; HTTP 429 retried after 1, 2, 4, 8, 16 s; stale copy served if the network is down; "
       "missing key → exit with the sign-up link.")

heading("3 · Knowledge-Grounded Generation, the RAG layer  (knowledge/)")
bullet("Index: ", "5 markdown notes split by section (23 passages) plus 25 glossary series entries, embedded with "
       "nomic-embed-text (search_document / search_query prefixes), L2-normalised, stored as BLOBs in SQLite; rebuilt "
       "automatically when the corpus hash changes.")
bullet("Use: ", "recall(q) returns the top 3 passages by cosine similarity with source files; find_series ranks the "
       "glossary; history.py extracts recession and Fed-cycle dates. verify_corpus.py checks every date and series "
       "detail against FRED (DFEDTAR/DFEDTARU, USREC, metadata).")

heading("4 · APIs, data flow and storage")
bullet("FRED REST: ", "api.stlouisfed.org/fred (series/search, series, series/observations), key from .env. "
       "Ollama HTTP: localhost:11434 /api/chat and /api/embed. MCP: stdio between the agent and server processes.")
bullet("Passive vs active: ", "passive/collect.py refreshes the watchlist and opened countries (Task Scheduler 07:30; "
       "dashboard background refresh when data is over a day old), no inference. The active layer runs on demand.")
bullet("SQLite (data/precedent.db): ", "fred_cache, fred_call_log, handles, kb_passages, kb_series, answers, world_catalog.")
bullet("Fast paths without the model: ", "Economic Lens (local snapshot), Ask Prism Dashboard tab (RAG picks series "
       "and dates, MCP fetches), World pages, Analysis pages (analysis/engine.py: nearest-neighbour precedents, cycle "
       "paths, Sahm rule, inversions, lead-lag).")

heading("5 · Testing and status")
para([("69 offline tests (synthetic FRED, scripted model); 155/155 displayed numbers re-derived from raw data; "
       "47/47 checks that every number follows a new release; 5/5 invented-number attempts rejected. ", {}),
      ("Live: ", {"bold": True, "color": NAVY}),
      ("one real run on a Windows laptop passed verification in 4 steps (16.5 min on CPU). ", {}),
      ("Pending: ", {"bold": True, "color": NAVY}),
      ("live retry test (U-6 around 1990), the 5 evals, verify_corpus against FRED. Stack: smolagents 1.26, mcp 1.30, "
       "pandas, matplotlib, Streamlit, SQLite, Docker.", {})], space_after=0)
d.save(OUT)
print("saved", OUT)
