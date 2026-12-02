"""Quick charts: pull FRED series through the MCP server and plot them, no model involved.

Used by the chat's /chart command, so a graph comes back in seconds instead of a
full agent run. Examples:
    /chart UNRATE since 2000
    /chart CPILFESL, PCEPILFE from 2019
    /chart 10-year treasury vs 2-year treasury since 2018 to 2024
    /chart CPILFESL, PCEPILFE yoy since 2019     (12-month percent change: inflation)
Series can be FRED ids or search words (the most popular match is used).
Series with the same units share one axis; different units get stacked panels
(never two y-scales on one axis).
"""
from __future__ import annotations

import json
import re
import time
from dataclasses import dataclass, field

import pandas as pd

import config

MAX_SERIES = 4
ID_PATTERN = re.compile(r"^[A-Z0-9_]{2,}$")


@dataclass
class QuickChart:
    request: str
    charts: list[str] = field(default_factory=list)
    series: list[dict] = field(default_factory=list)
    latest: list[str] = field(default_factory=list)  # cited latest values, one per series
    yoy: bool = False
    table: pd.DataFrame | None = None
    notes: list[str] = field(default_factory=list)
    error: str | None = None
    elapsed_s: float = 0.0


YOY_PERIODS = {"M": 12, "Q": 4, "W": 52, "A": 1}
YOY_UNITS = "Percent change from year ago"


def wants_yoy(text: str) -> bool:
    return bool(re.search(r"\b(yoy|y/y|year[- ]over[- ]year|inflation rate|annual change)\b", text, re.I))


def parse(text: str) -> tuple[list[str], str | None, str | None]:
    body = re.sub(r"^\s*/chart\s*", "", text, flags=re.I).strip()
    body = re.sub(r"\b(yoy|y/y|year[- ]over[- ]year|annual change)\b", " ", body, flags=re.I).strip()
    start = end = None
    m = re.search(r"\b(?:to|until|through)\s+(\d{4}(?:-\d{2}(?:-\d{2})?)?)\s*$", body, re.I)
    if m:
        end, body = m.group(1), body[:m.start()].strip()
    m = re.search(r"\b(?:since|from|starting)\s+(\d{4}(?:-\d{2}(?:-\d{2})?)?)\s*$", body, re.I)
    if m:
        start, body = m.group(1), body[:m.start()].strip()
    parts = [p.strip() for p in re.split(r",|\bvs\.?\b|\bversus\b", body, flags=re.I) if p.strip()]
    norm = lambda d: None if d is None else (d + "-01-01" if len(d) == 4 else d + "-01" if len(d) == 7 else d)  # noqa: E731
    return parts[:MAX_SERIES], norm(start), norm(end)


def _call(tool, **kwargs) -> dict:
    raw = tool(**kwargs)
    text = raw if isinstance(raw, str) else json.dumps(raw)
    if text.startswith("Error executing tool"):
        raise ValueError(text.split(":", 1)[1].strip())
    return json.loads(text)


def quick_chart(text: str, mcp_env: dict | None = None) -> QuickChart:
    from smolagents import MCPClient

    from agent.chart_style import SERIES, apply_style, label_line_ends
    from agent.runner import mcp_server_params
    from agent.tools import fmt_value
    from mcp_server.store import HandleStore

    t0 = time.time()
    out = QuickChart(request=text, yoy=wants_yoy(text))
    wanted, start, end = parse(text)
    fetch_start = start
    if out.yoy and start:  # need one extra year of history to compute the first change
        fetch_start = str((pd.Timestamp(start) - pd.DateOffset(years=1)).date())
    if not wanted:
        out.error = "Name at least one series, e.g. `/chart UNRATE since 2000` or `/chart core pce since 2019`."
        return out
    store = HandleStore()
    frames = []
    with MCPClient(mcp_server_params(mcp_env), structured_output=False) as tools:
        t = {x.name: x for x in tools}
        for w in wanted:
            try:
                sid = w.upper() if ID_PATTERN.match(w.upper()) and " " not in w else None
                if sid is None:
                    hits = _call(t["search_series"], query=w, limit=5)["results"]
                    if not hits:
                        out.notes.append(f"No FRED series found for '{w}'.")
                        continue
                    sid = hits[0]["id"]
                    out.notes.append(f"'{w}' → {sid}: {hits[0]['title']}")
                info = _call(t["series_info"], series_id=sid)
                summ = _call(t["get_observations"], series_id=sid, start=fetch_start or "", end=end or "")
                df, _ = store.get(summ["handle"])
                s = df.iloc[:, 0].dropna()
                if out.yoy:
                    code = (info.get("frequency_short") or "M").upper()[0]
                    if code not in YOY_PERIODS:
                        out.notes.append(f"{sid} is daily; year-over-year change is not computed for daily series.")
                        continue
                    base = s.copy()
                    s = (s / s.shift(YOY_PERIODS[code]) - 1).mul(100).dropna()
                    if start:
                        s = s[s.index >= pd.Timestamp(start)]
                    info = {**info, "units": YOY_UNITS, "level": base}
                frames.append((info, s, summ))
                if not summ.get("covers_requested", True):
                    out.notes.append(f"{sid}: {summ.get('coverage_problem', 'does not cover the requested window')}")
            except Exception as e:  # unknown id, missing key, network
                msg = str(e)
                if "FRED_KEY_MISSING" in msg:
                    out.error = config.FRED_KEY_HELP
                    return out
                out.notes.append(f"{w}: {msg}")
    if not frames:
        out.error = "Nothing to plot. " + " ".join(out.notes)
        return out

    apply_style()
    import matplotlib.pyplot as plt
    from matplotlib.ticker import FuncFormatter

    groups: dict[str, list] = {}
    for f in frames:
        groups.setdefault(f[0]["units"], []).append(f)
    fig, axes = plt.subplots(len(groups), 1, sharex=True, squeeze=False,
                             figsize=(9, 3.4 * len(groups) + 0.6))
    color_of = {f[0]["series_id"]: SERIES[i % len(SERIES)] for i, f in enumerate(frames)}  # colour follows entity
    for ax, (units, members) in zip(axes[:, 0], groups.items()):
        for info, s, _ in members:
            ax.plot(s.index, s.values, color=color_of[info["series_id"]], label=info["series_id"])
        ax.set_ylabel(units)
        ax.yaxis.set_major_formatter(FuncFormatter(lambda v, _: f"{v:,.0f}" if abs(v) >= 1000 else f"{v:g}"))
        if len(members) > 1:
            ax.legend(loc="lower right", bbox_to_anchor=(1.0, 1.0), ncol=len(members))
        label_line_ends(ax)
    titles = " · ".join(f[0]["series_id"] for f in frames)
    axes[0, 0].set_title(titles if len(frames) > 1 else f"{frames[0][0]['title']} ({frames[0][0]['series_id']})")
    fig.tight_layout()
    path = config.CHART_DIR / f"quick_{time.strftime('%Y%m%d-%H%M%S')}_{abs(hash(text)) % 10000}.png"
    fig.savefig(path, dpi=150, bbox_inches="tight")
    plt.close(fig)

    out.charts = [str(path)]
    for info, s, summ in frames:
        out.series.append({"id": info["series_id"], "title": info["title"], "units": info["units"],
                           "frequency": info["frequency"]})
        src = f" (source: {summ['source']})" if summ.get("source") else ""
        if out.yoy:
            lvl = info["level"]
            prev = lvl.index[lvl.index.get_loc(s.index[-1]) - YOY_PERIODS[(info.get('frequency_short') or 'M')[0]]]
            out.latest.append(f"{info['series_id']} latest: {fmt_value(float(s.iloc[-1]))}% "
                              f"[{info['series_id']}, percent change, {prev.date()} to {s.index[-1].date()}]{src}")
        else:
            out.latest.append(f"{info['series_id']} latest: {fmt_value(float(s.iloc[-1]))} "
                              f"[{info['series_id']}, {info['units']}, as of {s.index[-1].date()}]{src}")
    out.table = pd.concat({f[0]["series_id"]: f[1] for f in frames}, axis=1).tail(12)
    out.elapsed_s = round(time.time() - t0, 1)
    return out
