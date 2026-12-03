"""Ask Prism, quick path: a question in, a small dashboard out, in seconds, no reasoning model.

1. Knowledge-Grounded Generation (RAG): picks the FRED series from the glossary,
   reads event dates (hiking cycles, recessions) from the notes, and retrieves
   context passages.
2. ContextFabric (MCP): pulls the data (get_observations or event_window).
3. Cards and charts are built from the returned handles; every figure is cited.

The full written, verified answer is Prism's agent run (agent.runner), which the
UI starts on demand because it takes minutes on a CPU.
"""
from __future__ import annotations

import re
import time
from dataclasses import dataclass, field

import pandas as pd

import config

RANGES = {"1D": pd.DateOffset(days=1), "1W": pd.DateOffset(weeks=1), "1M": pd.DateOffset(months=1),
          "6M": pd.DateOffset(months=6), "1Y": pd.DateOffset(years=1), "5Y": pd.DateOffset(years=5),
          "10Y": pd.DateOffset(years=10), "20Y": pd.DateOffset(years=20)}
RANGE_LABEL = {"1D": "1 day", "1W": "1 week", "1M": "1 month", "6M": "6 months", "1Y": "1 year",
               "5Y": "5 years", "10Y": "10 years", "20Y": "20 years"}
YOY_UNITS = "Percent change from year ago"
MAX_SERIES = 3

# High-precision keyword map for the commonest topics; RAG ranking covers everything else.
TOPICS = [
    (r"core (pce|inflation|prices)|core cpi", ["PCEPILFE", "CPILFESL"]),
    (r"\bpce\b", ["PCEPILFE"]),
    (r"inflation|\bcpi\b|consumer prices", ["CPIAUCSL"]),
    (r"payroll|jobs? (growth|gains)|nonfarm|hiring", ["PAYEMS"]),
    (r"unemploy|jobless|labou?r market", ["UNRATE"]),
    (r"job openings|vacanc", ["JTSJOL"]),
    (r"jobless claims|initial claims|layoffs", ["ICSA"]),
    (r"participation", ["CIVPART"]),
    (r"yield curve|inver(sion|ted)|10y.?2y|term spread", ["T10Y2Y"]),
    (r"restrictive|policy stance|real (policy )?rate", ["FEDFUNDS", "PCEPILFE"]),
    (r"fed funds|policy rate|interest rates?|rate hikes?|rate cuts?", ["FEDFUNDS"]),
    (r"\bgdp\b|output|economic growth", ["GDPC1"]),
    (r"10[- ]year|treasury yield", ["DGS10"]),
]
SHORT_NAMES = {"UNRATE": "Unemployment rate", "PAYEMS": "Nonfarm payrolls", "PCEPILFE": "Core PCE inflation",
               "CPILFESL": "Core CPI inflation", "CPIAUCSL": "CPI inflation", "PCEPI": "PCE inflation",
               "FEDFUNDS": "Fed funds rate", "DFF": "Fed funds rate (daily)", "T10Y2Y": "10y–2y spread",
               "JTSJOL": "Job openings", "ICSA": "Initial jobless claims", "CIVPART": "Participation rate",
               "GDPC1": "Real GDP", "DGS10": "10-year Treasury yield", "U6RATE": "U-6 unemployment"}
NUM_WORDS = {"one": 1, "two": 2, "three": 3, "four": 4, "five": 5, "six": 6}


@dataclass
class QuickKpi:
    label: str
    value: str
    unit: str
    delta: str
    tone: str
    arrow: str
    cite: str
    icon: str = "📈"
    key: str = ""


@dataclass
class PrismQuick:
    question: str
    mode: str = "series"            # "series" (a time window) or "event" (aligned episodes)
    series: list[dict] = field(default_factory=list)  # id, title, units, frequency, chosen_by
    window: str = ""
    events: list[str] = field(default_factory=list)
    kpis: list[QuickKpi] = field(default_factory=list)
    charts: list[str] = field(default_factory=list)
    notes: list[dict] = field(default_factory=list)   # retrieved passages
    trace: list[str] = field(default_factory=list)    # what each layer did, for the UI
    timings: dict = field(default_factory=dict)
    rag_online: bool = True
    error: str | None = None
    explanation: list = field(default_factory=list)   # sentences built from the data, each figure cited
    explanation_check: tuple = (None, "")             # (passed, detail) from the deterministic verifier


def _n_events(q: str, default: int = 3) -> int:
    m = re.search(r"\b(last|past|previous)\s+(\d|one|two|three|four|five|six)\b", q, re.I)
    if not m:
        return default
    v = m.group(2).lower()
    return int(v) if v.isdigit() else NUM_WORDS[v]


def _window_start(q: str, default_range: str, end: pd.Timestamp) -> tuple[pd.Timestamp, str]:
    m = re.search(r"\b(?:past|last|previous)\s+(\d+|one|two|three|four|five|six|ten|twenty)\s+(year|month)s?", q, re.I)
    if m:
        n = m.group(1).lower()
        n = int(n) if n.isdigit() else {**NUM_WORDS, "ten": 10, "twenty": 20}[n]
        off = pd.DateOffset(years=n) if m.group(2).lower() == "year" else pd.DateOffset(months=n)
        return end - off, f"past {n} {m.group(2).lower()}{'s' if n > 1 else ''}"
    m = re.search(r"\bsince\s+((?:19|20)\d\d)", q, re.I)
    if m:
        return pd.Timestamp(f"{m.group(1)}-01-01"), f"since {m.group(1)}"
    return end - RANGES[default_range], f"last {RANGE_LABEL[default_range]}"


def choose_series(q: str, knowledge, mcp_env, out: PrismQuick) -> list[tuple[str, str]]:
    """[(series_id, how it was chosen)], best first."""
    from agent import mcp_conn
    chosen: list[tuple[str, str]] = []
    acronyms = {"FRED", "NBER", "FOMC", "WHAT", "DOES", "HOW", "THE", "USA", "COVID", "MCP", "RAG"}
    explicit = [t for t in re.findall(r"\b[A-Z][A-Z0-9_]{3,}\b", q) if t not in acronyms]
    for t in explicit:
        chosen.append((t, "named in the question"))
    ranked = []
    if knowledge is not None:
        try:
            t0 = time.time()
            ranked = knowledge.find_series(q, k=5)
            out.timings["rag_series_s"] = round(time.time() - t0, 2)
            out.trace.append("Knowledge-Grounded Generation ranked the glossary: "
                             + ", ".join(f"{r['id']} ({r['score']:.2f})" for r in ranked[:4]))
        except Exception as e:
            out.rag_online = False
            out.trace.append(f"Knowledge-Grounded Generation offline ({str(e)[:80]}); using keywords and FRED search")
    if not chosen:
        for pat, ids in TOPICS:
            if re.search(pat, q, re.I):
                chosen += [(i, "matched the topic, confirmed in the glossary") for i in ids if i not in [c[0] for c in chosen]]
                break
    if not chosen and ranked:
        top = ranked[0]["score"]
        chosen = [(r["id"], f"Knowledge-Grounded Generation (similarity {r['score']:.2f})")
                  for r in ranked if r["score"] >= top - 0.03][:2]
    if not chosen:
        hits = mcp_conn.call("search_series", mcp_env, query=q, limit=3).get("results", [])
        if hits:
            chosen = [(hits[0]["id"], "FRED search through ContextFabric")]
            out.trace.append(f"ContextFabric search_series picked {hits[0]['id']}: {hits[0]['title']}")
    return chosen[:MAX_SERIES]


def _yoy(s: pd.Series, freq: str) -> pd.Series:
    n = {"M": 12, "Q": 4, "W": 52}.get(freq, 12)
    return (s / s.shift(n) - 1).mul(100).dropna()


def ask(question: str, default_range: str = "5Y", knowledge=None, mcp_env: dict | None = None) -> PrismQuick:
    from agent import mcp_conn
    from agent.tools import fmt_value
    from knowledge.history import history_from_files, retrieve_history
    from mcp_server.store import HandleStore

    t_all = time.time()
    out = PrismQuick(question=question.strip())
    q = out.question
    if knowledge is None:
        try:
            from knowledge.rag import Knowledge
            knowledge = Knowledge()
        except Exception:
            knowledge = None
    store = HandleStore()
    try:
        picks = choose_series(q, knowledge, mcp_env, out)
        if not picks:
            out.error = "Prism could not find a FRED series for that question. Try naming the indicator."
            return out

        # context passages + history (RAG)
        t0 = time.time()
        history = {}
        if knowledge is not None and out.rag_online:
            try:
                out.notes = knowledge.recall(q, k=2)
                history = retrieve_history(knowledge)
            except Exception as e:
                out.rag_online = False
                out.trace.append(f"Knowledge-Grounded Generation offline: {str(e)[:80]}")
        if not history:
            history = history_from_files()
        out.timings["rag_s"] = round(time.time() - t0, 2)
        if out.notes:
            out.trace.append("Knowledge-Grounded Generation retrieved context from "
                             + ", ".join(sorted({n['source'] for n in out.notes})))

        # event mode?
        n = _n_events(q)
        events, ev_label = [], ""
        if re.search(r"hik(e|es|ing)|tighten", q, re.I) and history.get("hikes"):
            events = [h[0] for h in sorted(history["hikes"], key=lambda h: h[0])[-n:]]
            ev_label = "first hike"
        elif re.search(r"recession", q, re.I) and history.get("recessions"):
            years = re.findall(r"\b((?:19|20)\d\d)\b", q)
            recs = sorted(history["recessions"])
            if years:
                recs = [r for r in recs if any(r[0][:4] <= y <= r[1][:4] or r[0][:4] == str(int(y) - 1) for y in years)]
            events = [r[0] for r in recs[-n:]] if recs else []
            ev_label = "recession start"
        if events:
            out.mode, out.events = "event", events
            out.trace.append(f"Event dates from the notes ({', '.join(history.get('sources', [])) or 'knowledge base'}): "
                             + ", ".join(events))

        # pull through ContextFabric (MCP)
        t0 = time.time()
        frames = []
        for sid, how in picks:
            info = mcp_conn.call("series_info", mcp_env, series_id=sid)
            freq = (info.get("frequency_short") or "M").upper()[0]
            is_index = (info.get("units") or "").lower().startswith("index")
            info["chosen_by"] = how
            if out.mode == "event":
                if freq not in ("M", "W", "D", "B"):
                    out.trace.append(f"{sid} is {info['frequency']}; event windows need monthly data, skipped")
                    continue
                summ = mcp_conn.call("event_window", mcp_env, series_id=sid, event_dates=events, months_before=12,
                                     months_after=36, index_to_zero=is_index)
                df, meta = store.get(summ["handle"])
                frames.append((info, df, summ, meta))
                out.trace.append(f"ContextFabric event_window({sid}, {len(events)} events, -12..+36 months)")
                break  # one series per event comparison keeps the chart readable
            summ = mcp_conn.call("get_observations", mcp_env, series_id=sid, start="1990-01-01", end="")
            df, meta = store.get(summ["handle"])
            s = df.iloc[:, 0].dropna()
            if is_index:
                s = _yoy(s, freq)
                info = {**info, "units": YOY_UNITS, "level_units": info["units"]}
            frames.append((info, s, summ, meta))
            out.trace.append(f"ContextFabric get_observations({sid}) · {summ['source']}")
        out.timings["mcp_s"] = round(time.time() - t0, 2)
        if not frames:
            out.error = "No usable data came back for that question."
            return out
        out.series = [{"id": f[0]["series_id"], "title": f[0]["title"], "units": f[0]["units"],
                       "frequency": f[0]["frequency"], "chosen_by": f[0]["chosen_by"]} for f in frames]

        # cards + charts
        t0 = time.time()
        if out.mode == "event":
            info, df, summ, meta = frames[0]
            units = summ["units"]
            short_units = "index" if summ.get("index_to_zero") else ("%" if units == "Percent" else "")
            for col in df.columns:
                path = df[col]
                last_t = int(path.dropna().index[-1])
                v0, v1 = float(path.loc[0]), float(path.dropna().iloc[-1])
                d = v1 - v0
                t0m = pd.Timestamp(meta["t0_months"][col])
                end_date = (t0m + pd.DateOffset(months=last_t)).date()
                out.kpis.append(QuickKpi(
                    label=f"{SHORT_NAMES.get(info['series_id'], info['series_id'])} · {ev_label} {col[:4]}", value=fmt_value(v0), unit=short_units,
                    delta=f"{'+' if d > 0 else ''}{fmt_value(d)} by t+{last_t} ({end_date:%b %Y})",
                    tone="neutral", arrow="up" if d > 0 else "down" if d < 0 else "flat",
                    cite=f"[{info['series_id']}, {units}, as of {t0m.date()}]", icon="🧭", key=col))
            out.window = f"{ev_label}s {', '.join(c[:4] for c in df.columns)} · 12 months before to 36 after"
            out.charts.append(_event_chart(df, info, units, ev_label))
            out.explanation = explain_events(df, meta, info, units, ev_label)
        else:
            end = max(f[1].index[-1] for f in frames)
            start, out.window = _window_start(q, default_range, end)
            for info, s, summ, meta in frames:
                w = s[s.index >= start]
                if len(w) < 2:
                    w = s.iloc[-6:]
                v1, d1 = float(w.iloc[-1]), w.index[-1].date()
                v0, d0 = float(w.iloc[0]), w.index[0].date()
                d = v1 - v0
                pct = info["units"] in ("Percent", YOY_UNITS)
                unit = "%" if pct else ""
                dl = f"{'+' if d > 0 else ''}{fmt_value(d)}{' pp' if pct else ''} since {d0:%b %Y}"
                cite = (f"[{info['series_id']}, percent change, {(w.index[-1] - pd.DateOffset(years=1)).date()} to {d1}]"
                        if info["units"] == YOY_UNITS else f"[{info['series_id']}, {info['units']}, as of {d1}]")
                out.kpis.append(QuickKpi(label=SHORT_NAMES.get(info["series_id"], info["title"][:40]), value=fmt_value(v1), unit=unit, delta=dl,
                                         tone="neutral", arrow="up" if d > 0 else "down" if d < 0 else "flat",
                                         cite=cite, icon="📈", key=info["series_id"]))
            by_id = {f[0]["series_id"]: f for f in frames}
            if "FEDFUNDS" in by_id and "PCEPILFE" in by_id and by_id["PCEPILFE"][0]["units"] == YOY_UNITS:
                ff, pce = by_id["FEDFUNDS"][1], by_id["PCEPILFE"][1]
                real = ff.iloc[-1] - pce.iloc[-1]
                out.kpis.append(QuickKpi(
                    label="Real policy rate (approx.)", value=fmt_value(real), unit="%",
                    delta="fed funds minus core PCE inflation; compare with neutral-rate estimates",
                    tone="neutral", arrow="flat",
                    cite=f"derived: FEDFUNDS as of {ff.index[-1].date()} minus PCEPILFE 12-month change to "
                         f"{pce.index[-1].date()}", icon="⚖️", key="real"))
            out.charts.append(_series_chart(frames, start, history))
            out.explanation = explain_series(frames, start, out.kpis)
        out.timings["render_s"] = round(time.time() - t0, 2)
        out.explanation_check = verify_text(" ".join(out.explanation), mcp_env)
    except Exception as e:
        msg = str(e)
        out.error = config.FRED_KEY_HELP if "FRED_KEY_MISSING" in msg else f"{type(e).__name__}: {msg[:300]}"
    out.timings["total_s"] = round(time.time() - t_all, 2)
    return out


def _cite(sid: str, units: str, date) -> str:
    return f"[{sid}, {units}, as of {pd.Timestamp(date).date()}]"


WORDS = {0: "none", 1: "one", 2: "two", 3: "three", 4: "four", 5: "five", 6: "six", 7: "seven", 8: "eight"}


def _phrase(name: str) -> str:
    return name if name.split()[0] in ("Fed", "U-6") else name[0].lower() + name[1:]


def _subject(name: str) -> tuple[str, str, str]:
    """(subject, 'is'/'are', 'was'/'were') with an article only where English wants one."""
    plural = name.endswith(("payrolls", "openings", "claims"))
    article = "the " if name.endswith(("rate", "spread", "yield", "GDP")) else ""
    return article + name, ("are" if plural else "is"), ("were" if plural else "was")


def explain_events(df, meta, info, units, ev_label) -> list[str]:
    """Plain-language reading of an event-window chart. Every figure comes from the frame and is cited."""
    from agent.tools import fmt_value as _fv

    def fmt_value(v):  # one decimal for rates (7.0, not 7); thousands as before
        return f"{v:.1f}" if abs(v) < 1000 and info.get("units") == "Percent" else _fv(v)
    sid, name = info["series_id"], _phrase(SHORT_NAMES.get(info["series_id"], info["title"]))
    indexed = units.startswith("Index")
    change_units = "percent change" if indexed else ("percentage points" if info["units"] == "Percent"
                                                     else f"change in {info['units']}")
    out, changes = [], []
    for col in df.columns:
        p = df[col].dropna()
        t0 = pd.Timestamp(meta["t0_months"][col])
        when = lambda t: t0 + pd.DateOffset(months=int(t))  # noqa: E731
        after = p[p.index >= 0]
        last_t = int(after.index[-1])
        v0, v1 = float(p.loc[0]), float(after.iloc[-1])
        lo_t, hi_t = int(after.idxmin()), int(after.idxmax())
        changes.append(v1 - v0)
        u = f"Index (t0 {t0.date()} = 100)" if indexed else info["units"]
        moved = "rose" if v1 > v0 else "fell" if v1 < v0 else "was unchanged"
        subj, _, was = _subject(name)
        line = (f"In the {col[:4]} episode, {subj} {was} {fmt_value(v0)} {_cite(sid, u, t0)} at the {ev_label} and "
                f"{moved} to {fmt_value(v1)} {_cite(sid, u, when(last_t))} {last_t} months later, a change of "
                f"{'+' if v1 - v0 > 0 else ''}{fmt_value(v1 - v0)} "
                f"[{sid}, {change_units}, {t0.date()} to {when(last_t).date()}].")
        if lo_t not in (0, last_t) and float(after.min()) < min(v0, v1):
            line += (f" It bottomed at {fmt_value(float(after.min()))} {_cite(sid, u, when(lo_t))}, "
                     f"{lo_t} months in, before turning up.")
        elif hi_t not in (0, last_t) and float(after.max()) > max(v0, v1):
            line += (f" It peaked at {fmt_value(float(after.max()))} {_cite(sid, u, when(hi_t))}, "
                     f"{hi_t} months in.")
        out.append(line)
    ups, downs, n = sum(c > 0 for c in changes), sum(c < 0 for c in changes), len(changes)
    out.append(f"Overall, {_subject(name)[0]} ended higher in {WORDS.get(ups, ups)} and lower in {WORDS.get(downs, downs)} of the "
               f"{WORDS.get(n, n)} episodes. A few past episodes are precedents, not a forecast, and an episode still "
               "in progress has a shorter window.")
    return out


def explain_series(frames, start, kpis) -> list[str]:
    """Plain-language reading of a time-series chart: latest value, change over the window, high and low."""
    from agent.tools import fmt_value
    out = []
    for info, s, _, _ in frames:
        w = s[s.index >= start]
        if len(w) < 2:
            w = s.iloc[-6:]
        sid = info["series_id"]
        name = _phrase(SHORT_NAMES.get(sid, info["title"]))
        yoy_ = info["units"] == YOY_UNITS
        cite = (lambda d: f"[{sid}, percent change, {(pd.Timestamp(d) - pd.DateOffset(years=1)).date()} to "  # noqa: E731
                          f"{pd.Timestamp(d).date()}]") if yoy_ else (lambda d: _cite(sid, info["units"], d))
        pct = "%" if info["units"] in ("Percent", YOY_UNITS) else ""
        v0, v1 = float(w.iloc[0]), float(w.iloc[-1])
        hi_d, lo_d = w.idxmax(), w.idxmin()
        moved = "up" if v1 > v0 else "down" if v1 < v0 else "flat"
        subj, is_, _ = _subject(name)
        out.append(f"{subj[0].upper() + subj[1:]} {is_} {fmt_value(v1)}{pct} {cite(w.index[-1])}, {moved} from {fmt_value(v0)}{pct} "
                   f"{cite(w.index[0])} at the start of the window. Over the window it ranged from "
                   f"{fmt_value(float(w.min()))}{pct} {cite(lo_d)} to {fmt_value(float(w.max()))}{pct} {cite(hi_d)}.")
    real = next((k for k in kpis if k.key == "real"), None)
    if real is not None:
        out.append("Subtracting core PCE inflation from the fed funds rate gives the real policy rate shown in the card "
                   "above. Whether that is restrictive depends on the neutral rate, which is uncertain.")
    return out


def verify_text(text: str, mcp_env=None) -> tuple:
    """Run the agent's deterministic number check on text: every figure cited and recomputed from FRED."""
    from agent import mcp_conn
    from agent.verify import Verifier
    from mcp_server.store import HandleStore
    try:
        v = Verifier(lambda sid: mcp_conn.call("series_info", mcp_env, series_id=sid),
                     lambda sid, a, b: mcp_conn.call("get_observations", mcp_env, series_id=sid, start=a, end=b),
                     HandleStore())
        c = v.check_numbers(text)
        return c.ok, c.detail
    except Exception as e:
        return False, f"check could not run: {e}"


def _save(fig, name: str) -> str:
    import matplotlib.pyplot as plt
    path = config.CHART_DIR / f"prism_{name}_{time.strftime('%Y%m%d-%H%M%S')}_{abs(hash(time.time())) % 10000}.png"
    fig.tight_layout()
    fig.savefig(path, dpi=140, bbox_inches="tight")
    plt.close(fig)
    return str(path)


def _event_chart(df: pd.DataFrame, info: dict, units: str, ev_label: str) -> str:
    from agent.chart_style import REFERENCE, SERIES, apply_style, label_line_ends
    apply_style()
    import matplotlib.pyplot as plt
    fig, ax = plt.subplots(figsize=(8.5, 4.2))
    for i, col in enumerate(df.columns):
        ax.plot(df.index, df[col], color=SERIES[i % len(SERIES)], label=f"{ev_label} {col[:4]}")
    ax.axvline(0, color=REFERENCE, linestyle="--", linewidth=1)
    ax.set_xlabel(f"Months since {ev_label}")
    ax.set_ylabel("Index (t=0 = 100)" if units.startswith("Index, t=0") else units)
    ax.set_title(f"{info['title']} around each {ev_label}")
    ax.legend(loc="upper center", bbox_to_anchor=(0.5, -0.2), ncol=len(df.columns))
    label_line_ends(ax)
    return _save(fig, "event")


def _series_chart(frames, start, history) -> str:
    from agent.chart_style import SERIES, apply_style, label_line_ends
    apply_style()
    import matplotlib.pyplot as plt
    from matplotlib.ticker import FuncFormatter

    from agent.chart_style import shade_history as _shade
    groups: dict[str, list] = {}
    for f in frames:
        groups.setdefault(f[0]["units"], []).append(f)
    fig, axes = plt.subplots(len(groups), 1, sharex=True, squeeze=False, figsize=(8.5, 3.6 * len(groups) + 0.6))
    colors = {f[0]["series_id"]: SERIES[i % len(SERIES)] for i, f in enumerate(frames)}
    for ax, (units, members) in zip(axes[:, 0], groups.items()):
        lo = None
        for info, s, _, _ in members:
            w = s[s.index >= start]
            if len(w) < 2:
                w = s.iloc[-6:]
            lo = w.index[0] if lo is None else min(lo, w.index[0])
            ax.plot(w.index, w.values, color=colors[info["series_id"]], label=info["series_id"])
        ax.set_ylabel(units)
        ax.yaxis.set_major_formatter(FuncFormatter(lambda v, _: f"{v:,.0f}" if abs(v) >= 1000 else f"{v:g}"))
        handles = _shade(ax, history, lo, max(f[1].index[-1] for f in members))
        if len(members) > 1 or handles:
            line_handles = [ln for ln in ax.get_lines() if not ln.get_label().startswith("_")]
            ax.legend(handles=line_handles + handles, loc="lower right", bbox_to_anchor=(1.0, 1.0),
                      ncol=len(line_handles) + len(handles))
        label_line_ends(ax)
    axes[0, 0].set_title(" · ".join(f[0]["series_id"] for f in frames))
    return _save(fig, "series")
