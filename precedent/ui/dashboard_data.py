"""Data for Economic Lens (the dashboard). Local only: nothing here calls FRED or MCP.

- Numbers come from the local data snapshot: the FRED responses that the passive
  collector (and earlier ContextFabric calls) stored in SQLite. Reading it takes
  milliseconds, so the dashboard opens fast and works offline.
- Context, recession and hiking-cycle windows come from Knowledge-Grounded
  Generation (retrieval over the notes).
- refresh_snapshot() is the only network path: it runs the passive collector
  for the dashboard's series.
Every KPI is cited by series id, units and observation date.
"""
from __future__ import annotations

import json
import re
import sqlite3
import time
from dataclasses import dataclass, field

import pandas as pd

import config
from agent.chart_style import shade_history as _shade  # noqa: F401  (re-exported)
from agent.prism_quick import RANGE_LABEL, RANGES
from knowledge.history import parse_history  # noqa: F401  (re-exported for tests)

SERIES = ["UNRATE", "PAYEMS", "PCEPILFE", "CPILFESL", "FEDFUNDS", "T10Y2Y"]
DEFAULT_RANGE = "5Y"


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
    ring: float | None = None      # where the latest value sits within the selected range, 0..1
    spark: list = field(default_factory=list)  # values over the selected range, for a mini trend line
    lo: str = ""                   # lowest value in the selected range
    hi: str = ""                   # highest value in the selected range
    span: str = ""                 # label of the window the ring, trend and low/high describe


def ring_and_spark(s: pd.Series, rng: str = "10Y", max_points: int = 60, min_points: int = 6) -> dict:
    """For the selected range: where the latest value sits between the range's low and high (0..1),
    the values for a mini trend line, and the low and high themselves. Monthly data on very short
    ranges falls back to the last `min_points` releases, and says so in 'span'."""
    if s is None or s.empty:
        return {"ring": None, "spark": [], "lo": None, "hi": None, "span": ""}
    w = s[s.index >= s.index[-1] - RANGES[rng]]
    span = RANGE_LABEL[rng]
    if len(w) < min_points:
        w, span = s.iloc[-min_points:], f"last {min_points} releases"
    lo, hi = float(w.min()), float(w.max())
    ring = None if hi == lo else (float(s.iloc[-1]) - lo) / (hi - lo)
    step = max(1, len(w) // max_points)
    spark = [round(float(v), 4) for v in w.iloc[::-1][::step].iloc[::-1].tolist()]
    return {"ring": ring, "spark": spark, "lo": lo, "hi": hi, "span": span}


def _fmt_level(v: float | None, unit: str) -> str:
    if v is None:
        return ""
    if abs(v) >= 1000 or unit == "k":
        return f"{v:+,.0f}" if unit == "k" else f"{v:,.0f}"
    return f"{v:.2f}" if unit == "pp" or abs(v) < 10 and unit != "%" else f"{v:.1f}"


# ---------------- local data snapshot ----------------
@dataclass
class Snapshot:
    series: dict[str, pd.Series] = field(default_factory=dict)
    infos: dict[str, dict] = field(default_factory=dict)
    fetched: dict[str, float] = field(default_factory=dict)
    version: float = 0.0
    missing: list[str] = field(default_factory=list)


def snapshot(db_path=None) -> Snapshot:
    from mcp_server.analysis import observations_to_series
    snap = Snapshot()
    try:
        with sqlite3.connect(db_path or config.DB_PATH, timeout=10) as c:
            for sid in SERIES:
                obs = c.execute("SELECT body, fetched_at FROM fred_cache WHERE signature=?",
                                (f"series/observations?series_id={sid}",)).fetchone()
                meta = c.execute("SELECT body FROM fred_cache WHERE signature=?", (f"series?series_id={sid}",)).fetchone()
                if not obs or not meta:
                    snap.missing.append(sid)
                    continue
                s = observations_to_series(json.loads(obs[0]).get("observations", []), sid)
                if s.empty:
                    snap.missing.append(sid)
                    continue
                snap.series[sid] = s
                snap.infos[sid] = (json.loads(meta[0]).get("seriess") or [{}])[0]
                snap.fetched[sid] = obs[1]
    except sqlite3.Error:
        snap.missing = list(SERIES)
    snap.version = max(snap.fetched.values(), default=0.0)
    return snap


def refresh_snapshot() -> dict:
    """Network: refresh the dashboard's series with the passive collector."""
    from mcp_server.fred_client import FredClient
    from passive.collect import collect_once
    return collect_once(FredClient(), SERIES)


# ---------------- KPIs over a range ----------------
def _arrow(d: float, eps: float = 1e-9) -> str:
    return "up" if d > eps else "down" if d < -eps else "flat"


def _tone(d: float, up_is: str) -> str:
    if abs(d) < 1e-9 or up_is == "neutral":
        return "neutral"
    return ("good" if d > 0 else "bad") if up_is == "good" else ("bad" if d > 0 else "good")


def yoy(s: pd.Series) -> pd.Series:
    return (s / s.shift(12) - 1).mul(100).dropna()


def change_over(s: pd.Series, rng: str) -> tuple[float, pd.Timestamp, str]:
    """(latest minus value at the start of the range, base date, comparison label)."""
    end = s.index[-1]
    prior = s[s.index <= end - RANGES[rng]]
    if prior.empty:
        base, label = s.iloc[0], f"since {s.index[0]:%b %Y}"
        base_date = s.index[0]
    else:
        base, base_date = prior.iloc[-1], prior.index[-1]
        label = f"vs {RANGE_LABEL[rng]} ago"
    if base_date == end and len(s) > 1:  # range shorter than the release frequency
        base, base_date, label = s.iloc[-2], s.index[-2], "vs prior release"
    nominal = end - (end - RANGES[rng])
    if not prior.empty and (end - base_date) > nominal * 1.5 + pd.Timedelta(days=3):
        label = "vs prior release"  # e.g. a monthly series on the 1D or 1W range
    return float(s.iloc[-1] - base), base_date, label


def range_kpis(snap: Snapshot, rng: str) -> list[Kpi]:
    k = _range_kpis(snap, rng)
    S = snap.series
    basis = {"unrate": S.get("UNRATE"), "payems": S["PAYEMS"].diff().dropna() if "PAYEMS" in S else None,
             "corepce": yoy(S["PCEPILFE"]) if "PCEPILFE" in S else None, "fedfunds": S.get("FEDFUNDS"),
             "spread": S["T10Y2Y"].resample("MS").mean().dropna() if "T10Y2Y" in S else None}
    for x in k:
        r = ring_and_spark(basis.get(x.key), rng)
        x.ring, x.spark, x.span = r["ring"], r["spark"], r["span"]
        x.lo, x.hi = _fmt_level(r["lo"], x.unit), _fmt_level(r["hi"], x.unit)
    return k


def _range_kpis(snap: Snapshot, rng: str) -> list[Kpi]:
    k, S = [], snap.series
    if "UNRATE" in S:
        s = S["UNRATE"]
        d, _, lab = change_over(s, rng)
        k.append(Kpi("unrate", "Unemployment rate", f"{s.iloc[-1]:.1f}", "%", f"{d:+.1f} pp {lab}",
                     _tone(d, "bad"), _arrow(d), f"[UNRATE, Percent, as of {s.index[-1].date()}]", "👥"))
    if "PAYEMS" in S:
        s = S["PAYEMS"]
        ch = s.diff().dropna()
        d, _, lab = change_over(s, rng)
        jobs = f"{d / 1000:+.1f}M" if abs(d) >= 1000 else f"{d:+,.0f}k"
        k.append(Kpi("payems", "Payroll change, last month", f"{ch.iloc[-1]:+,.0f}", "k",
                     f"{jobs} jobs {lab}", _tone(d, "good"), _arrow(d),
                     f"[PAYEMS, change in Thousands of Persons, {ch.index[-2].date()} to {ch.index[-1].date()}]", "💼"))
    if "PCEPILFE" in S:
        y = yoy(S["PCEPILFE"])
        d, _, lab = change_over(y, rng)
        k.append(Kpi("corepce", "Core PCE inflation", f"{y.iloc[-1]:.1f}", "%", f"{d:+.1f} pp {lab}",
                     _tone(d, "bad"), _arrow(d),
                     f"[PCEPILFE, percent change, {(y.index[-1] - pd.DateOffset(years=1)).date()} to {y.index[-1].date()}]",
                     "🔥"))
    if "FEDFUNDS" in S:
        s = S["FEDFUNDS"]
        d, _, lab = change_over(s, rng)
        k.append(Kpi("fedfunds", "Fed funds rate", f"{s.iloc[-1]:.2f}", "%", f"{d:+.2f} pp {lab}", "neutral",
                     _arrow(d), f"[FEDFUNDS, Percent, as of {s.index[-1].date()}]", "🏛️"))
    if "T10Y2Y" in S:
        s = S["T10Y2Y"]
        d, _, lab = change_over(s, rng)
        tone = "bad" if s.iloc[-1] < 0 else "neutral"
        k.append(Kpi("spread", "10y–2y spread", f"{s.iloc[-1]:.2f}", "pp",
                     ("inverted · " if s.iloc[-1] < 0 else "") + f"{d:+.2f} {lab}", tone, _arrow(d),
                     f"[T10Y2Y, Percent, as of {s.index[-1].date()}]", "〰️"))
    return k


# ---------------- charts over a range ----------------
def _window(s: pd.Series, rng: str, min_points: int = 6) -> tuple[pd.Series, bool]:
    w = s[s.index >= s.index[-1] - RANGES[rng]]
    if len(w) < min_points:
        return s.iloc[-min_points:], True
    return w, False


def range_charts(snap: Snapshot, rng: str, history: dict, out_dir=None) -> tuple[dict[str, str], dict[str, str]]:
    """Charts for the range; returns (paths, notes) where notes explain widened windows."""
    from agent.chart_style import REFERENCE, SERIES as COLORS, apply_style, label_line_ends

    apply_style()
    import matplotlib.pyplot as plt
    from matplotlib.ticker import FuncFormatter

    out_dir = out_dir or config.CHART_DIR
    stamp = f"{rng}_{int(snap.version)}_{int(time.time() * 1000) % 100000}"
    paths, notes = {}, {}
    S = snap.series

    def save(fig, name):
        p = out_dir / f"dash_{name}_{stamp}.png"
        fig.tight_layout()
        fig.savefig(p, dpi=150, bbox_inches="tight")
        plt.close(fig)
        paths[name] = str(p)

    def legend(ax, handles, lines=()):
        hs = list(lines) + list(handles)
        if hs:
            ax.legend(handles=hs, loc="lower right", bbox_to_anchor=(1.0, 1.0), ncol=len(hs))

    if "UNRATE" in S:
        s, widened = _window(S["UNRATE"], rng)
        if widened:
            notes["labor"] = "monthly data: showing the last 6 releases"
        fig, ax = plt.subplots(figsize=(5.4, 3.2))
        ax.plot(s.index, s.values, color=COLORS[0], label="UNRATE")
        ax.fill_between(s.index, s.values, s.min() * 0.95, color=COLORS[0], alpha=0.12, linewidth=0)
        ax.set_ylabel("Percent")
        label_line_ends(ax)
        legend(ax, _shade(ax, history, s.index[0], s.index[-1]))
        save(fig, "labor")
    if "CPILFESL" in S and "PCEPILFE" in S:
        fig, ax = plt.subplots(figsize=(5.4, 3.2))
        lines = []
        for i, sid in enumerate(["CPILFESL", "PCEPILFE"]):
            y, widened = _window(yoy(S[sid]), rng)
            if widened:
                notes["inflation"] = "monthly data: showing the last 6 releases"
            lines += ax.plot(y.index, y.values, color=COLORS[i + 1], label=sid)
        ax.set_ylabel("Percent change from year ago")
        label_line_ends(ax)
        legend(ax, [], lines)
        save(fig, "inflation")
    if "PAYEMS" in S:
        ch, widened = _window(S["PAYEMS"].diff().dropna(), rng)
        if widened:
            notes["payrolls"] = "monthly data: showing the last 6 releases"
        fig, ax = plt.subplots(figsize=(5.4, 3.2))
        if len(ch) <= 72:
            ax.bar(ch.index, ch.values, width=22, color=COLORS[0], edgecolor="#120f1f", linewidth=2)
        else:
            ax.plot(ch.index, ch.values, color=COLORS[0], linewidth=1.2)
        ax.axhline(0, color=REFERENCE, linewidth=0.8)
        ax.set_ylabel("Change in Thousands of Persons")
        ax.yaxis.set_major_formatter(FuncFormatter(lambda v, _: f"{v:,.0f}"))
        legend(ax, _shade(ax, history, ch.index[0], ch.index[-1], hikes=False))
        save(fig, "payrolls")
    if "T10Y2Y" in S:
        daily = S["T10Y2Y"]
        s, _ = _window(daily, rng, min_points=5)
        if rng in ("5Y", "10Y", "20Y"):  # monthly averages keep long ranges readable
            s = s.resample("MS").mean().dropna()
        fig, ax = plt.subplots(figsize=(5.4, 3.2))
        ax.plot(s.index, s.values, color=COLORS[1], label="T10Y2Y")
        ax.axhline(0, color=REFERENCE, linewidth=1, linestyle="--")
        ax.fill_between(s.index, s.values, 0, where=s.values < 0, color=COLORS[2], alpha=0.25, linewidth=0,
                        label="_inverted")
        ax.set_ylabel("Percent")
        label_line_ends(ax)
        legend(ax, _shade(ax, history, s.index[0], s.index[-1], hikes=False))
        save(fig, "curve")
    return paths, notes


# ---------------- Knowledge-Grounded Generation: context for today's readings ----------------
INFLATION_TARGET = 2.0  # the Fed's target, stated for PCE inflation (see series_glossary.md)


def readings(snap: Snapshot) -> list[dict]:
    """One reading per indicator: a cited fact from the snapshot and the question it raises.
    The question depends on the reading, so the retrieved passage changes when the data does."""
    S, out = snap.series, []
    if "UNRATE" in S:
        s = S["UNRATE"]
        d, _, _ = change_over(s, "1Y")
        v, when = s.iloc[-1], s.index[-1].date()
        if d >= 0.3:
            tone = "bad"
            fact, q = (f"{v:.1f}% and up {d:.1f} pp over the past year",
                       "Unemployment rising after Fed rate hikes: lags, and when a rise has signalled recession")
        elif d <= -0.3:
            tone = "good"
            fact, q = (f"{v:.1f}% and down {abs(d):.1f} pp over the past year",
                       "Unemployment falling during the early part of a hiking cycle when the labor market is strong")
        else:
            tone = "info"
            fact, q = (f"{v:.1f}%, roughly steady over the past year ({d:+.1f} pp)",
                       "Unemployment near its low: when has it bottomed near the end of a hiking cycle?")
        out.append({"key": "unrate", "label": "Unemployment rate", "icon": "👥", "fact": fact, "query": q, "tone": tone,
                    "cite": f"[UNRATE, Percent, as of {when}]"})
    if "PAYEMS" in S:
        ch = S["PAYEMS"].diff().dropna()
        avg3 = ch.iloc[-3:].mean()
        tone = "bad" if avg3 < 0 else "warn" if avg3 < 100 else "good"
        if avg3 < 0:
            fact, q = (f"payrolls fell by {abs(avg3):,.0f}k a month on average over the last three months",
                       "Consecutive months of falling payrolls and recessions")
        elif avg3 < 100:
            fact, q = (f"payroll gains averaged {avg3:,.0f}k a month over the last three months",
                       "Payroll growth needed to keep unemployment steady (breakeven) and why estimates differ")
        else:
            fact, q = (f"payroll gains averaged {avg3:,.0f}k a month over the last three months",
                       "How to read strong monthly payroll growth: noise, revisions and three-month averages")
        out.append({"key": "payems", "label": "Payroll change", "icon": "💼", "fact": fact, "query": q, "tone": tone,
                    "cite": f"[PAYEMS, change in Thousands of Persons, {ch.index[-4].date()} to {ch.index[-1].date()}]"})
    if "PCEPILFE" in S:
        y = yoy(S["PCEPILFE"])
        v = y.iloc[-1]
        tone = "bad" if v > INFLATION_TARGET + 0.5 else "warn" if v < INFLATION_TARGET - 0.5 else "good"
        if v > INFLATION_TARGET + 0.5:
            fact, q = (f"{v:.1f}% over 12 months, above the Fed's 2% goal",
                       "Core PCE inflation above the Fed's 2% target and how it is measured")
        elif v < INFLATION_TARGET - 0.5:
            fact, q = (f"{v:.1f}% over 12 months, below the Fed's 2% goal",
                       "Core inflation below the 2% target: core PCE versus core CPI")
        else:
            fact, q = (f"{v:.1f}% over 12 months, close to the Fed's 2% goal",
                       "Core PCE inflation near the Fed's 2% target: momentum from 3-month and 6-month rates")
        out.append({"key": "corepce", "label": "Core PCE inflation", "icon": "🔥", "fact": fact, "query": q, "tone": tone,
                    "cite": f"[PCEPILFE, percent change, {(y.index[-1] - pd.DateOffset(years=1)).date()} to "
                            f"{y.index[-1].date()}]"})
    if "FEDFUNDS" in S and "PCEPILFE" in S:
        ff, y = S["FEDFUNDS"], yoy(S["PCEPILFE"])
        real = ff.iloc[-1] - y.iloc[-1]
        if real > 1.0:
            q = "Real policy rate well above zero: is policy restrictive compared with the neutral rate?"
        elif real < 0:
            q = "Negative real policy rate: policy below neutral estimates"
        else:
            q = "Real policy rate near common neutral-rate estimates, and why r-star is uncertain"
        out.append({"key": "fedfunds", "label": "Fed funds rate", "icon": "🏛️", "tone": "warn" if real > 1.0 or real < 0 else "info",
                    "fact": f"{ff.iloc[-1]:.2f}%; minus core PCE inflation that is a real rate of about "
                            f"{0.0 if abs(real) < 0.05 else real:.1f}%",
                    "query": q, "cite": f"[FEDFUNDS, Percent, as of {ff.index[-1].date()}]"})
    if "T10Y2Y" in S:
        s = S["T10Y2Y"]
        v, when = s.iloc[-1], s.index[-1].date()
        recent = s[s.index >= s.index[-1] - pd.DateOffset(years=2)]
        tone = "bad" if v < 0 else "warn" if (recent < 0).any() else "info"
        if v < 0:
            fact, q = (f"{v:.2f} pp: inverted", "Yield curve inversion as a recession signal and its lead time")
        elif (recent < 0).any():
            fact, q = (f"{v:.2f} pp: positive again after an inversion in the past two years",
                       "False or early inversion signals, and the long 2022-2024 inversion")
        else:
            fact, q = (f"{v:.2f} pp: not inverted", "What the 10-year minus 2-year Treasury spread signals")
        out.append({"key": "spread", "label": "10y–2y spread", "icon": "〰️", "fact": fact, "query": q, "tone": tone,
                    "cite": f"[T10Y2Y, Percent, as of {when}]"})
    return out


def reading_context(snap: Snapshot, knowledge=None) -> tuple[list[dict], str | None]:
    """Retrieve the closest passage for each reading's question."""
    from knowledge.rag import Knowledge
    kb = knowledge or Knowledge()
    out = []
    try:
        for r in readings(snap):
            top = kb.recall(r["query"], k=1)[0]
            out.append({**r, "source": top["source"], "heading": top["heading"], "score": top["score"],
                        "snippet": snippet(top["text"], 200)})
        return out, None
    except Exception as e:  # Ollama down: show the readings without passages
        return [{**r, "source": "", "heading": "", "score": 0.0, "snippet": ""} for r in readings(snap)], str(e)


def snippet(text: str, limit: int = 260) -> str:
    body = re.sub(r"<!--.*?-->", "", text, flags=re.S)
    body = "\n".join(line for line in body.splitlines() if not line.lstrip().startswith("#"))
    body = re.sub(r"\s+", " ", body.replace("- ", " ")).strip()
    if len(body) <= limit:
        return body
    cut = body[:limit]
    end = max(cut.rfind(". "), cut.rfind("; "))
    return (cut[: end + 1] if end > 80 else cut.rsplit(" ", 1)[0] + "…").strip()


def rag_bundle(knowledge=None) -> dict:
    """History windows and index stats. Falls back to reading the notes directly (history only)
    when embeddings are offline."""
    from knowledge.history import history_from_files, retrieve_history
    from knowledge.rag import Knowledge
    kb = knowledge or Knowledge()
    try:
        kb.build()
        return {"history": retrieve_history(kb), "kb": kb.stats(), "error": None}
    except Exception as e:  # Ollama down
        stats = {}
        try:
            stats = kb.stats()
        except Exception:
            pass
        return {"history": history_from_files(), "kb": stats, "error": str(e)}


# ---------------- automatic daily refresh ----------------
AUTO_REFRESH_AFTER_S = 24 * 3600


def needs_refresh(snap: Snapshot, now: float | None = None) -> bool:
    return bool(config.fred_api_key()) and (now or time.time()) - snap.version > AUTO_REFRESH_AFTER_S


# ---------------- side panels ----------------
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
