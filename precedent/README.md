# Precedent

A local macro research agent. Ask a question like *"How did unemployment respond
to the last three rate-hike cycles?"* and it finds the right FRED series, pulls
them, analyzes them in code, and returns a chart with a short, cited explanation.

## The problem

Most macro questions are really asking how a comparable past episode played
out. Answering them by hand means knowing the episode dates, picking the right
series (and not a near substitute with the wrong frequency or too short a
history), lining the episodes up on a common clock, and keeping every number
traceable. Precedent automates that: it locates the past windows, puts them side
by side with now, and checks its own work before answering.

It costs nothing to run: a free FRED key, a local model through Ollama, and no
hosted inference.

## Architecture

In the app the three layers have product names:

| Layer | Name in the app | Folder |
|---|---|---|
| MCP layer | **ContextFabric** | `mcp_server/` |
| RAG layer | **Knowledge-Grounded Generation** | `knowledge/` |
| Agent layer | **Prism** | `agent/` |

The dashboard page is called **Economic Lens**.

```mermaid
flowchart LR
    subgraph UI["UI: app.py (Streamlit)"]
        Q["Analyze page: question + presets<br/>Chat page: conversation with follow-ups"] --> R[Chart, series, verification, steps]
    end

    subgraph AGENT["3. Agent layer: agent/"]
        CA["smolagents CodeAgent<br/>qwen2.5-coder:7b via Ollama<br/>MAX_STEPS = 12"]
        EX["SandboxedExecutor<br/>imports: pandas, numpy, matplotlib only"]
        VER["Verification pass<br/>units · coverage · numbers · length<br/>one revision on failure"]
        CA -- generated code --> EX
        CA -- final answer --> VER
    end

    subgraph RAG["2. RAG layer: knowledge/"]
        REC["recall(question)<br/>top 3 passages + file names"]
        KB[("Markdown corpus<br/>Fed cycles · NBER recessions<br/>series glossary · interpretation")]
        EMB["nomic-embed-text via Ollama<br/>vectors in SQLite"]
        KB --> EMB --> REC
    end

    subgraph MCP["1. MCP layer: mcp_server/"]
        SRV["MCP server (stdio)<br/>search_series · series_info<br/>get_observations · align_series<br/>event_window"]
        CACHE[("SQLite<br/>FRED response cache<br/>data handles")]
        SRV <--> CACHE
    end

    FRED[(FRED API)]
    COL["Passive layer: passive/collect.py<br/>scheduled refresh, no inference"]

    Q --> CA
    EX -- "tool calls (MCP client)" --> SRV
    EX -- "recall()" --> REC
    VER -- "re-fetch via MCP (cache hits)" --> SRV
    SRV -- "0.6 s spacing, 429 backoff" --> FRED
    COL --> CACHE
    VER --> R
```

**Passive vs active.** The passive layer (`passive/collect.py`) refreshes a
watchlist of series into SQLite on a schedule, with no model calls. The active
layer (the agent) runs only when you ask a question, reads mostly from that
cache, and caches its own answers by question and model.

**Context discipline.** Tools never return observation rows to the model. Each
data tool stores its dataframe under a named handle and returns only a summary
(handle, series id, units, frequency, row count, date range, first and last
values). The agent's code calls `load(handle)` to get the dataframe. Printed
output is capped and pandas shows at most 20 rows.

**Traceable numbers.** The agent builds every number in its answer with
`cite()` or `cite_change()`, which produce text like
`3.6 [UNRATE, Percent, as of 2023-07-01]`. The verifier then recomputes each
cited value from the series' observations, so an invented number fails.

## Setup

You need Python 3.11 or later, Git, and about 6 GB of disk for the models.

### 1. Get a free FRED API key

Create an account and request a key at
https://fredaccount.stlouisfed.org/apikeys. It is free and issued immediately.

### 2. Install Ollama and pull the models

Install Ollama from https://ollama.com/download (Windows and macOS installers;
on Linux `curl -fsSL https://ollama.com/install.sh | sh`). Then, in a terminal
(PowerShell on Windows):

```bash
ollama pull qwen2.5-coder:7b
ollama pull nomic-embed-text
ollama list
```

### 3. Get the code and install dependencies

```bash
git clone -b claude/beautiful-planck-m88ybt https://github.com/MuhammadFarid1990/Claude-AI.git
cd Claude-AI/precedent
```

Windows (PowerShell):

```powershell
py -m venv .venv
.venv\Scripts\Activate.ps1
pip install -r requirements.txt
copy .env.example .env
notepad .env
```

macOS / Linux:

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env
```

Put your key after `FRED_API_KEY=` in `.env`. The other three values default
to the local Ollama setup:

```
FRED_API_KEY=your_key_here
OLLAMA_MODEL=qwen2.5-coder:7b
OLLAMA_BASE_URL=http://localhost:11434
OLLAMA_EMBED_MODEL=nomic-embed-text
```

`.env` is in `.gitignore`. Never commit it.

If PowerShell refuses to run `Activate.ps1`, run
`Set-ExecutionPolicy -Scope CurrentUser RemoteSigned` once and try again.

## Run locally

Test each layer in order:

```bash
python -m mcp_server.test_direct                # 1. MCP layer against real FRED
python -m knowledge.rag --build "last three hiking cycles"   # 2. build the index, try recall
python -m agent.cli --steps "How did unemployment respond to the last three rate-hike cycles?"   # 3. agent
streamlit run app.py                            # 4. UI at http://localhost:8501
```

The UI has three pages:

- **Economic Lens** (the dashboard, start page) opens fast because it uses
  only local data, never the network. Under the range bar, the number cards sit
  on the left and the four charts on the right:
  - Numbers come from the **local data snapshot**: the FRED responses that the
    passive collector (or an earlier ContextFabric call) stored in SQLite.
    **↻ Refresh** fetches the six dashboard series again; the
    collector can also do this on a schedule.
  - A range bar (**1D · 1W · 1M · 6M · 1Y · 5Y · 10Y · 20Y**) updates the
    indicator cards (change over the range, cited) and the four charts. Monthly
    series on short ranges compare with the prior release and show the last six
    releases, and say so.
  - **Knowledge-Grounded Generation** supplies the recession and hiking-cycle
    shading, the "What the notes say about today" context cards, and the
    Knowledge base panel with "Ask the notes".
  - In the app this page is presented as the Knowledge-Grounded Generation
    layer. Strictly, retrieval covers the notes; the numbers come from the
    locally stored FRED snapshot.
- **What the notes say about today's readings:** each card reads today's
  value from the local data (cited, for example "4.1%, up 0.4 pp over the past
  year" or "the curve is positive again after an inversion"), turns that reading
  into a question, and retrieves the closest passage. When the data changes, the
  question and the passage change with it.
- **✦ Ask Prism** opens a pop-up, and only this path calls ContextFabric live:
  - **Dashboard tab, in seconds:** Knowledge-Grounded Generation picks the
    series (glossary index plus a small topic map) and the event dates
    (hiking cycles, recessions) from the notes; ContextFabric pulls the data
    (`get_observations` or `event_window`); cited cards, a chart and the
    relevant notes appear. "How Prism got this" lists each step and its timing.
  - **Analysis tab, on demand:** Prism's full agent run writes the short,
    verified answer (10-20 minutes on a laptop CPU). Answers already in the
    cache show instantly.
- **Analyze**: one question (or one of four presets) in, a chart, the FRED
  series used, the verification result and a cited explanation out, with each
  agent step in a collapsible section.
- **Chat**: a conversation, with graphs in the replies. Type `/chart` and
  FRED ids or search words to pull a graph in seconds, straight through the MCP
  tools with no model involved:

  ```
  /chart UNRATE since 2000
  /chart UNRATE, FEDFUNDS since 2007 to 2012
  /chart CPILFESL, PCEPILFE yoy since 2019      # yoy = 12-month percent change
  /chart 10-year treasury vs 2-year treasury since 2018
  ```

  Series with the same units share one axis; different units get stacked
  panels, never two y-scales on one axis. Each graph comes with the latest
  value, cited, and a data table. Any other message is a full agent run through
  the same MCP tools and verification. Follow-ups such as "now do the same for payroll
  employment" see the last three answers and the data handles they produced
  (summaries only, never rows), so the agent can reuse dates and data instead of
  fetching again. A short factual reply may skip the chart; any reply with data
  is checked the same way as on the Analyze page.

Any chat reply from the agent that uses data comes with its chart(s), and the
verifier rejects one that does not.

The look (navy and orange dashboard theme, chart palette) lives in `ui/theme.py`, `ui/theme_v3.py`,
`agent/chart_style.py` and `.streamlit/config.toml`. The chart palette was
checked for colour-blind separation and contrast on the dark background, and
every line is also labelled directly at its end. Usage statistics are switched
off in `.streamlit/config.toml`; the page loads no external fonts or scripts.

Optional, the passive layer (run once, or leave it looping):

```bash
python -m passive.collect
python -m passive.collect --loop --every-hours 6
```

A 7B model on CPU can take several minutes per question. A GPU or Apple Silicon
is much faster. Repeat questions come from the answer cache instantly.

## Analysis (sidebar section)

Four analyses, computed from FRED data on your machine (no model involved). Each
page explains its method and caveats, and cites the series and dates it uses.

- **Precedent finder:** standardises six indicators (unemployment and its
  12-month change, core PCE inflation, the Fed funds rate, the 10y-2y spread,
  3-month payroll growth), finds the past months closest to today (at least two
  years ago and 18 months apart), and shows what actually happened over the next
  6, 12 and 24 months: the median and range of changes, and how many were
  followed by an NBER recession (USREC). A precedent, not a forecast.
- **Cycle comparison:** Fed hiking cycles, cutting cycles or recessions (dates
  from the knowledge notes) side by side for a chosen series, with the average
  path of completed episodes, its range, and per-episode statistics. An episode
  still in progress is highlighted and left out of the average.
- **Recession signals:** the Sahm rule, yield-curve inversions, the real policy
  rate and payroll momentum, each with its threshold, a chart with recessions
  shaded, and a track record of past signals and whether a recession followed.
- **Lead-lag lab:** correlation of one series with another 0-60 months later,
  the lead where it peaks, and how strong it is, with presets such as rate hikes
  to unemployment. Correlation is not causation, and the page says so.

## Global economy

The glowing globe on Economic Lens (or **🌐 World** in the sidebar) opens a
world map. Click a country, or search for it, to open its own dashboard with
the same range bar, cards and charts. Clicking the United States opens
Economic Lens.

- **Indicators per country**, with the closest FRED equivalent of the US set:
  unemployment rate (OECD harmonized), real GDP growth (World Bank, annual),
  CPI inflation and core CPI (OECD), a short-term interest rate (3-month
  interbank, standing in for the policy rate), the 10-year government bond
  yield, and the spread between the two.
- **How series are found:** the first time a country is opened, ContextFabric
  tries the standard FRED ids for it (for example `LRHUTTTTJPM156S`,
  `CPALTT01JPNM659N`, `IR3TIB01JPNM156N`), then a FRED search limited to
  titles that name the country. The result, including "not available", is
  stored in SQLite (`world_catalog`), so the first visit takes 10-20 seconds
  and later visits open instantly. Each card shows the latest value with its
  date; anything FRED does not carry says **Not available on FRED**, and series
  that stopped updating say "no newer data on FRED". The Sources table lists
  every series id and how it was found.
- **The map** is coloured by how many of the five main indicators FRED has
  for each country once it has been checked. **✦ Check every country** looks
  up all of them in the background (rate-limited, about 30-40 minutes).
- **Freshness:** international series on FRED often lag the US by one to
  three months, and some OECD series have been discontinued; the cards show
  the real dates rather than hiding this. The daily collector also refreshes
  every country you have opened.
- **Not yet covered:** the knowledge notes (Fed cycles, NBER recessions) are
  US-only, so country pages show FRED data without context cards. The map
  outlines are Natural Earth via `world-atlas`, bundled in `world/assets/`.

## Keeping the data fresh

Most of these FRED series are published monthly (the yield-curve spread is
daily), so "fresh" means the latest release, not a new number every day.

- **Automatic:** when Economic Lens opens and the local snapshot is more
  than a day old, it shows the stored data at once and fetches the latest
  values in the background, then updates itself. **↻ Refresh** does
  the same on demand.
- **Scheduled, even when the app is closed (Windows):** run this once in
  PowerShell, adjusting the path if the project lives elsewhere. It refreshes
  the whole watchlist every morning and logs to `data\collector.log`:

  ```powershell
  schtasks /Create /SC DAILY /ST 07:30 /TN "Precedent collector" /TR "C:\Users\HP\Claude-AI\precedent\scripts\collect_daily.bat"
  ```

  To remove it: `schtasks /Delete /TN "Precedent collector" /F`.
- **macOS / Linux:** add a cron line such as
  `30 7 * * * cd /path/to/precedent && .venv/bin/python -m passive.collect`.
- **Docker:** `docker compose --profile collector up` runs the collector every
  6 hours.

## Run in Docker

Ollama stays on the host; the container reaches it at
`http://host.docker.internal:11434`.

```bash
docker compose up --build
```

Open http://localhost:8501. To also run the passive collector:

```bash
docker compose --profile collector up --build
```

On Linux, Ollama listens only on localhost by default. Start it with
`OLLAMA_HOST=0.0.0.0 ollama serve` so the container can reach it. Docker
Desktop on Windows and macOS needs nothing extra.

`./data` (SQLite: FRED cache, handles, knowledge index, answer cache) and
`./charts` are mounted as volumes, so the cache survives restarts.

## Evaluation

Five fixed questions with the series the agent should find are in
`evals/questions.json`. Run them with any Ollama model:

```bash
python -m evals.run_evals --model qwen2.5-coder:7b
python -m evals.run_evals --model qwen2.5-coder:14b
```

Each run writes `evals/results/<timestamp>_<model>.md` and `.csv` with, per
question: series chosen, whether they include the expected ones, whether
verification passed, whether it needed the revision, steps taken, FRED calls
served from cache versus the network, and time. The answer cache is bypassed so
the model really runs; the FRED cache is kept.

## Proving the brief

One command checks every point of the project brief live (real FRED, local Ollama) and writes a report with the
evidence to `evals/results/proof_<time>.md`, including the chart and the agent's step-by-step trace:

```bash
python -m evals.prove            # about 30-40 minutes on a laptop CPU (two full agent runs)
python -m evals.prove --docker   # also builds the Docker image
```

It proves: the main question is answered with the right series, data, code, chart and a short explanation; the
search, fetch and Python tools are used; the retry loop (a U-6 question for 1990, a series that starts in 1994);
the units and dates check, including that a wrong label, a wrong date and an invented number are rejected on real
data; FRED with a free key; Ollama on localhost with no hosted API keys; the stack; the Streamlit page showing the
question box, chart and FRED series; and the Docker build. Anything not observed is reported as NOT PROVEN.

## Fact-checking the knowledge notes

The notes in `knowledge/corpus/` were written from established public facts,
but anything written from memory can be wrong. FRED itself can check them:

```bash
python -m knowledge.verify_corpus
```

It compares every Fed hiking and cutting date (and stated counts of moves)
with the federal funds target series (DFEDTAR, DFEDTARU; since 2008 the target
takes effect the day after the decision), every recession peak and trough with
FRED's NBER indicator (USREC), and each glossary entry's units, frequency and
start year with FRED's metadata. It prints one line per claim and exits with an
error if any claim is wrong. Approximate entries marked TODO are skipped.

## Tests

Offline tests use a synthetic stand-in for the FRED API and a scripted stand-in
for the model, so they need neither a key nor Ollama:

```bash
python -m unittest discover -s tests -t .
```

They cover caching, rate limiting and 429 backoff, the stale-cache fallback,
the missing-key exit, frequency-mismatch errors, event windows, the import
allowlist, the recall-first rule, the retry loop, every verification check, one
revision, the step cap, and the eval script. They do not show how well
qwen2.5-coder:7b performs; only a live run and the evals do.

## Project layout

```
precedent/
  config.py            settings from .env
  mcp_server/          1. MCP layer: FRED client, cache, handles, tools, server
  knowledge/           2. RAG layer: corpus/*.md and rag.py (recall)
  agent/               3. Agent layer: runner, tools, SandboxedExecutor, verifier, prompts
  passive/             scheduled collector (no inference)
  app.py               Streamlit entry point (Dashboard, Analyze and Chat pages)
  ui/                  the three pages, dashboard data, theme and shared rendering
  evals/               questions.json and run_evals.py
  tests/               offline tests
```

## Known limitations

- **Small model.** qwen2.5-coder:7b sometimes writes code that misreads a
  summary dict, forgets the final answer format, or loops. The step cap (12) and
  the single revision limit the damage, but some questions will end with a
  failed verification. The UI shows that plainly rather than hiding it. Compare
  with a larger model using the evals.
- **Speed.** On CPU only, a run can take 10-20 minutes (about 16 minutes on a
  typical laptop for the first preset). In chat, every reply is a full agent
  run, so a conversation is slow; follow-ups that reuse earlier handles are
  faster because they skip fetching.
- **Chat memory is short.** Only the last three turns go to the model, to keep
  the context small for a 7B model.
- **Verification is strict and narrow.** It checks units, coverage, and that
  each cited number matches FRED. It does not judge whether the reasoning is
  sound, and it rejects any uncited number (including well-known ones like the
  Fed's 2% target).
- **Corpus dates.** The knowledge files are written from established public
  facts. Uncertain items are marked TODO: pre-1994 cycle dates (the Fed did not
  announce targets then), Fed decisions after October 2025, NBER dating after
  2020, and the FRED id for the FOMC longer-run rate projection.
- **"Restrictive" needs a neutral rate.** There is no single agreed estimate of
  r-star, so the answer to that question reports the real policy rate and states
  the uncertainty rather than a verdict.
- **Revised series.** Payrolls, GDP and PCE prices are revised. Answers cite the
  observation date, but recent values can change after the fact.
- **Event windows are monthly.** Daily and weekly series are averaged to months;
  quarterly series are rejected for event windows rather than interpolated.
- **One data source.** FRED only, by design.
- **Executor sandbox.** The SandboxedExecutor is smolagents' restricted Python
  interpreter with an import allowlist. That is a guard against mistakes, not a
  security boundary against hostile code. Run Precedent on your own machine with
  your own questions.
