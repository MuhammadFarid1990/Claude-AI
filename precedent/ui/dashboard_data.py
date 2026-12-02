"""Data for the Dashboard page: key indicators pulled through the MCP tools, no model.

Each KPI's value and comparison come straight from FRED observations, cited by
series id, units and observation date. Charts use the shared Precedent style.
"""
from __future__ import annotations

import json
import re
import sqlite3
import time
from dataclasses import dataclass, field

import pandas as pd

import config

SERIES = ["UNRATE", "PAYEMS", "PCEPILFE", "CPILFESL", "FEDFUNDS", "T10Y2Y"]
START = "1999-01-01"


@dataclass
class Kpi:
    key: str
    label: str
    value: str
    unit: str
    delta: str
    tone: str  # "good" | "bad" | "neutral"
    arrow: str  # "up" | "down" | "flat"
    cite: str
    icon: str


@dataclass
class DashboardData:
    kpis: list[Kpi] = field(default_factory=list)
    charts: dict[str, str] = field(default_factory=dict)
    as_of: str = ""
    error: str | None = None
    notes: list[str] = field(default_factory=list)
    history: dict = field(default_factory=dict)     # recessions + hiking cycles retrieved by RAG
    context: list[dict] = field(default_factory=list)  # one retrieved passage per KPI
    kb: dict = field(default_factory=dict)          # knowledge-base stats
    rag_error: str | None = None


# ---------------- RAG: history and context ----------------
MONTHS = {m: i for i, m in enumerate(["january", "february", "march", "april", "may", "june", "july", "august",
                                       "september", "october", "november", "december"], 1)}
RECESSION_RE = re.compile(r"peak (\w+) (\d{4}), trough (\w+) (\d{4})", re.I)
HIKE_RE = re.compile(r"(\d{4})-(\d{4}) cycle: start (\d{4}-\d{2}-\d{2}), end (\d{4}-\d{2}-\d{2})")

CONTEXT_QUERIES = {
    "unrate": "How does unemployment respond after the Fed raises rates? Lags between policy and the labor market.",
    "payems": "How should monthly payroll growth be read? Noise, revisions and three-month averages.",
    "corepce": "Core PCE inflation, core CPI and the Fed's 2% inflation target.",
    "fedfunds": "Is monetary policy restrictive? Real policy rate compared with the neutral rate.",
    "spread": "Yield curve inversion of the 10-year minus 2-year spread as a recession signal.",
}


def parse_history(passages: list[dict]) -> dict:
    """Pull recession and hiking-cycle windows out of retrieved passages."""
    rec, hikes, sources = [], [], set()
    for p in passages:
        found = False
        for m in RECESSION_RE.finditer(p["text"]):
            a, b = MONTHS.get(m.group(1).lower()), MONTHS.get(m.group(3).lower())
            if a and b:
                rec.append((f"{m.group(2)}-{a:02d}-01", f"{m.group(4)}-{b:02d}-01"))
                found = True
        is_hiking = "hiking cycles" in p["text"].lower().split("\n", 1)[0]  # only passages about hikes
        for m in (HIKE_RE.finditer(p["text"]) if is_hiking else ()):
            hikes.append((m.group(3), m.group(4), f"{m.group(1)}-{m.group(2)}"))
            found = True
        if found:
            sources.add(p["source"])
    return {"recessions": sorted(set(rec)), "hikes": sorted(set(hikes)), "sources": sorted(sources)}


def snippet(text: str, limit: int = 260) -> str:
    body = re.sub(r"<!--.*?-->", "", text, flags=re.S)
    body = "\n".join(l for l in body.splitlines() if not l.lstrip().startswith("#"))
    body = re.sub(r"\s+", " ", body.replace("- ", " ")).strip()
    if len(body) <= limit:
        return body
    cut = body[:limit]
    end = max(cut.rfind(". "), cut.rfind("; "))
    return (cut[: end + 1] if end > 80 else cut.rsplit(" ", 1)[0] + "…").strip()


def rag_layer(knowledge, kpis: list[Kpi]) -> tuple[dict, list[dict], dict]:
    knowledge.build()
    hits = knowledge.recall("NBER recession dates: business cycle peak and trough months", k=3)
    hits += knowledge.recall("The last three Federal Reserve rate hiking cycles: start and end dates", k=5)
    hits += knowledge.recall("Earlier Federal Reserve hiking cycles: start and end dates", k=5)
    history = parse_history(hits)
    context = []
    for k in kpis:
        q = CONTEXT_QUERIES.get(k.key)
        if not q:
            continue
        top = knowledge.recall(q, k=1)[0]
        context.append({"key": k.key, "label": k.label, "icon": k.icon, "query": q, "source": top["source"],
                        "heading": top["heading"], "score": top["score"], "snippet": snippet(top["text"], 200)})
    return history, context, knowledge.stats()


def _call(tool, **kw) -> dict:
    raw = tool(**kw)
    text = raw if isinstance(raw, str) else json.dumps(raw)
    if text.startswith("Error executing tool"):
        raise ValueError(text.split(":", 1)[1].strip())
    return json.loads(text)


def fetch(mcp_env: dict | None = None) -> tuple[dict[str, pd.Series], dict[str, dict], list[str]]:
    from smolagents import MCPClient

    from agent.runner import mcp_server_params
    from mcp_server.store import HandleStore

    store, series, infos, notes = HandleStore(), {}, {}, []
    with MCPClient(mcp_server_params(mcp_env), structured_output=False) as tools:
        t = {x.name: x for x in tools}
        for sid in SERIES:
            try:
                infos[sid] = _call(t["series_info"], series_id=sid)
                summ = _call(t["get_observations"], series_id=sid, start=START, end="")
                df, _ = store.get(summ["handle"])
                series[sid] = df.iloc[:, 0].dropna()
            except Exception as e:
                if "FRED_KEY_MISSING" in str(e):
                    raise RuntimeError(config.FRED_KEY_HELP) from None
                notes.append(f"{sid}: {e}")
    return series, infos, notes


def _fmt(v: float, nd: int = 1) -> str:
    return f"{v:,.{nd}f}"


def _arrow(d: float, eps: float = 1e-9) -> str:
    return "up" if d > eps else "down" if d < -eps else "flat"


def _tone(d: float, up_is: str) -> str:
    if abs(d) < 1e-9 or up_is == "neutral":
        return "neutral"
    return ("good" if d > 0 else "bad") if up_is == "good" else ("bad" if d > 0 else "good")


def yoy(s: pd.Series) -> pd.Series:
    return (s / s.shift(12) - 1).mul(100).dropna()


def build_kpis(series: dict[str, pd.Series], infos: dict[str, dict]) -> list[Kpi]:
    k = []
    if "UNRATE" in series:
        s = series["UNRATE"]
        d = s.iloc[-1] - s.iloc[-2]
        k.append(Kpi("unrate", "Unemployment rate", _fmt(s.iloc[-1]), "%",
                     f"{d:+.1f} pp vs prior month", _tone(d, "bad"), _arrow(d),
                     f"[UNRATE, Percent, as of {s.index[-1].date()}]", "👥"))
    if "PAYEMS" in series:
        ch = series["PAYEMS"].diff().dropna()
        avg3 = ch.iloc[-3:].mean()
        k.append(Kpi("payems", "Payroll change", f"{ch.iloc[-1]:+,.0f}", "k",
                     f"3-month avg {avg3:+,.0f}k", _tone(ch.iloc[-1], "good"), _arrow(ch.iloc[-1]),
                     f"[PAYEMS, change in Thousands of Persons, {ch.index[-2].date()} to {ch.index[-1].date()}]", "💼"))
    if "PCEPILFE" in series:
        y = yoy(series["PCEPILFE"])
        d = y.iloc[-1] - y.iloc[-2]
        k.append(Kpi("corepce", "Core PCE inflation", _fmt(y.iloc[-1]), "%",
                     f"{d:+.1f} pp vs prior month", _tone(d, "bad"), _arrow(d),
                     f"[PCEPILFE, percent change, {(y.index[-1] - pd.DateOffset(years=1)).date()} to "
                     f"{y.index[-1].date()}]", "🔥"))
    if "FEDFUNDS" in series:
        s = series["FEDFUNDS"]
        d = s.iloc[-1] - (s.iloc[-13] if len(s) > 12 else s.iloc[0])
        k.append(Kpi("fedfunds", "Fed funds rate", _fmt(s.iloc[-1], 2), "%",
                     f"{d:+.2f} pp vs a year ago", "neutral", _arrow(d),
                     f"[FEDFUNDS, Percent, as of {s.index[-1].date()}]", "🏛️"))
    if "T10Y2Y" in series:
        s = series["T10Y2Y"]
        m = s.resample("MS").mean().dropna()
        d = m.iloc[-1] - m.iloc[-2]
        tone = "bad" if s.iloc[-1] < 0 else "neutral"
        k.append(Kpi("spread", "10y–2y spread", _fmt(s.iloc[-1], 2), "pp",
                     ("inverted · " if s.iloc[-1] < 0 else "") + f"{d:+.2f} vs prior month avg", tone, _arrow(d),
                     f"[T10Y2Y, Percent, as of {s.index[-1].date()}]", "〰️"))
    return k


def _shade(ax, history: dict, start, end, recessions=True, hikes=True):
    """Shade knowledge-base windows that overlap the chart's x-range; returns legend handles."""
    from matplotlib.patches import Patch
    handles = []
    if recessions and any(pd.Timestamp(b) >= start and pd.Timestamp(a) <= end for a, b in history.get("recessions", [])):
        for a, b in history["recessions"]:
            if pd.Timestamp(b) >= start and pd.Timestamp(a) <= end:
                ax.axvspan(pd.Timestamp(a), pd.Timestamp(b), color="#ffffff", alpha=0.07, linewidth=0, zorder=0)
        handles.append(Patch(facecolor="#ffffff", alpha=0.18, label="NBER recession"))
    if hikes and any(pd.Timestamp(b) >= start and pd.Timestamp(a) <= end for a, b, _ in history.get("hikes", [])):
        for a, b, _ in history["hikes"]:
            if pd.Timestamp(b) >= start and pd.Timestamp(a) <= end:
                ax.axvspan(pd.Timestamp(a), pd.Timestamp(b), color="#a855f7", alpha=0.10, linewidth=0, zorder=0)
        handles.append(Patch(facecolor="#a855f7", alpha=0.35, label="Fed hiking cycle"))
    return handles


def build_charts(series: dict[str, pd.Series], out_dir, history: dict | None = None) -> dict[str, str]:
    history = history or {}
    from agent.chart_style import REFERENCE, SERIES as COLORS, apply_style, label_line_ends

    apply_style()
    import matplotlib.pyplot as plt
    from matplotlib.ticker import FuncFormatter

    stamp = time.strftime("%Y%m%d-%H%M%S")
    paths = {}

    def save(fig, name):
        p = out_dir / f"dash_{name}_{stamp}.png"
        fig.tight_layout()
        fig.savefig(p, dpi=150, bbox_inches="tight")
        plt.close(fig)
        paths[name] = str(p)

    if "UNRATE" in series:
        s = series["UNRATE"]
        s = s[s.index >= s.index[-1] - pd.DateOffset(years=10)]
        fig, ax = plt.subplots(figsize=(7, 3.3))
        ax.plot(s.index, s.values, color=COLORS[0], label="UNRATE")
        ax.fill_between(s.index, s.values, s.min() * 0.95, color=COLORS[0], alpha=0.12, linewidth=0)
        ax.set_ylabel("Percent")
        label_line_ends(ax)
        h = _shade(ax, history, s.index[0], s.index[-1])
        if h:
            ax.legend(handles=h, loc="lower right", bbox_to_anchor=(1.0, 1.0), ncol=len(h))
        save(fig, "labor")
    if "CPILFESL" in series and "PCEPILFE" in series:
        fig, ax = plt.subplots(figsize=(7, 3.3))
        for i, sid in enumerate(["CPILFESL", "PCEPILFE"]):
            y = yoy(series[sid])
            y = y[y.index >= y.index[-1] - pd.DateOffset(years=6)]
            ax.plot(y.index, y.values, color=COLORS[i + 1], label=sid)
        ax.set_ylabel("Percent change from year ago")
        ax.legend(loc="lower right", bbox_to_anchor=(1.0, 1.0), ncol=2)
        label_line_ends(ax)
        save(fig, "inflation")
    if "PAYEMS" in series:
        ch = series["PAYEMS"].diff().dropna().iloc[-24:]
        fig, ax = plt.subplots(figsize=(7, 3.3))
        ax.bar(ch.index, ch.values, width=22, color=COLORS[0], edgecolor="#120f1f", linewidth=2)
        ax.axhline(0, color=REFERENCE, linewidth=0.8)
        ax.set_ylabel("Change in Thousands of Persons")
        ax.yaxis.set_major_formatter(FuncFormatter(lambda v, _: f"{v:,.0f}"))
        save(fig, "payrolls")
    if "T10Y2Y" in series:
        s = series["T10Y2Y"].resample("MS").mean().dropna()
        fig, ax = plt.subplots(figsize=(7, 3.3))
        ax.plot(s.index, s.values, color=COLORS[1], label="T10Y2Y")
        ax.axhline(0, color=REFERENCE, linewidth=1, linestyle="--")
        ax.fill_between(s.index, s.values, 0, where=s.values < 0, color=COLORS[2], alpha=0.25, linewidth=0,
                        label="_inverted")
        ax.set_ylabel("Percent")
        label_line_ends(ax)
        h = _shade(ax, history, s.index[0], s.index[-1], hikes=False)
        if h:
            ax.legend(handles=h, loc="lower right", bbox_to_anchor=(1.0, 1.0), ncol=len(h))
        save(fig, "curve")
    return paths


def load(mcp_env: dict | None = None, knowledge=None) -> DashboardData:
    out = DashboardData()
    try:
        series, infos, out.notes = fetch(mcp_env)
    except Exception as e:
        out.error = str(e)
        return out
    if not series:
        out.error = "No data available. " + " ".join(out.notes)
        return out
    out.kpis = build_kpis(series, infos)
    try:
        from knowledge.rag import Knowledge
        out.history, out.context, out.kb = rag_layer(knowledge or Knowledge(), out.kpis)
    except Exception as e:  # Ollama down: the dashboard still works, without the RAG layer
        out.rag_error = str(e)
    out.charts = build_charts(series, config.CHART_DIR, out.history)
    out.as_of = max(s.index[-1] for s in series.values()).strftime("%d %b %Y")
    return out


def recent_questions(limit: int = 5) -> list[dict]:
    try:
        with sqlite3.connect(config.DB_PATH, timeout=10) as c:
            rows = c.execute("SELECT question, model, created, result FROM answers ORDER BY created DESC LIMIT ?",
                             (limit,)).fetchall()
    except sqlite3.Error:
        return []
    out = []
    for q, model, created, result in rows:
        r = json.loads(result)
        out.append({"question": q, "model": model, "created": created,
                    "passed": bool((r.get("verification") or {}).get("passed")), "steps": r.get("n_steps", 0)})
    return out


def data_activity() -> dict:
    try:
        with sqlite3.connect(config.DB_PATH, timeout=10) as c:
            since = time.time() - 24 * 3600
            calls = dict(c.execute("SELECT source, COUNT(*) FROM fred_call_log WHERE ts >= ? GROUP BY source",
                                   (since,)).fetchall())
            n_series = c.execute("SELECT COUNT(*) FROM fred_cache WHERE endpoint='series/observations'").fetchone()[0]
            last = c.execute("SELECT MAX(fetched_at) FROM fred_cache").fetchone()[0]
    except sqlite3.Error:
        return {"calls": {}, "series": 0, "last": None}
    return {"calls": calls, "series": n_series, "last": last}


def ago(ts: float | None) -> str:
    if not ts:
        return "never"
    s = time.time() - ts
    for unit, n in (("day", 86400), ("hour", 3600), ("minute", 60)):
        if s >= n:
            v = int(s // n)
            return f"{v} {unit}{'s' if v > 1 else ''} ago"
    return "just now"
