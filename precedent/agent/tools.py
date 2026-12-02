"""Tools the agent's code can call.

- FRED tools are thin wrappers over the MCP server: the agent is an MCP client
  and never calls FRED itself. Wrappers parse the JSON summary and raise a
  ToolError on failure, so a bad call shows up as an execution error the agent
  can react to (search again, pick another series).
- recall() queries the local knowledge index. It must be called before any data
  tool when the question names a historical period or event (enforced here).
- load(handle) gives the code the dataframe behind a handle. Rows reach the
  model only if the code prints them, and printing is capped.
- save_chart() saves the current matplotlib figure and records its axis labels
  for the verifier.
- cite() and cite_change() turn a value in a handle into text with its series
  id, units and as_of date, so every number in the answer is traceable.
"""
from __future__ import annotations

import json
import re
import time
from dataclasses import dataclass, field
from typing import Any

import pandas as pd
from smolagents import Tool

import config
from mcp_server.store import HandleStore

KEY_MISSING_TAG = "FRED_KEY_MISSING"

# A question that names a past period or event must go through recall() first.
HISTORICAL_PATTERN = re.compile(
    r"\b(1[89]\d\d|20\d\d)s?\b|recession|cycle|hik(e|es|ing)|cut(s|ting)?\b|crisis|pandemic|covid|"
    r"volcker|great|before|after|last|previous|past|since|during|episode|era|precedent|history|historical|"
    r"compare|comparison|ago",
    re.I,
)


class ToolError(Exception):
    pass


@dataclass
class RunContext:
    question: str
    requires_recall: bool = False
    recall_called: bool = False
    recall_sources: list[str] = field(default_factory=list)
    handles: list[dict] = field(default_factory=list)  # summaries of every handle created
    charts: list[dict] = field(default_factory=list)
    tool_log: list[dict] = field(default_factory=list)
    fred_key_missing: str | None = None
    phase: str = "agent"  # "agent" or "revision", for step labels
    run_id: str = field(default_factory=lambda: time.strftime("%Y%m%d-%H%M%S"))

    def __post_init__(self):
        self.requires_recall = bool(HISTORICAL_PATTERN.search(self.question))

    def log(self, tool, args, ok, info):
        self.tool_log.append({"tool": tool, "args": args, "ok": ok, "info": info, "ts": time.time()})


def fmt_value(v: float) -> str:
    if abs(v) >= 1000:
        return f"{v:,.0f}"
    s = f"{v:.2f}".rstrip("0").rstrip(".")
    return "0" if s in ("-0", "") else s


class _CtxTool(Tool):
    skip_forward_signature_validation = True

    def __init__(self, ctx: RunContext, **kw):
        self.ctx = ctx
        for k, v in kw.items():
            setattr(self, k, v)
        super().__init__()


class _McpTool(_CtxTool):
    """Wraps one MCP tool. Subclasses set name/description/inputs."""
    output_type = "object"

    def __init__(self, ctx, mcp_tool):
        super().__init__(ctx, mcp_tool=mcp_tool)

    def _call(self, **args):
        if self.ctx.requires_recall and not self.ctx.recall_called:
            msg = ("This question names a historical period or event. Call recall(question) first to find "
                   "the right dates and series, then choose series.")
            self.ctx.log(self.name, args, False, msg)
            raise ToolError(msg)
        raw = self.mcp_tool(**args)
        text = raw if isinstance(raw, str) else json.dumps(raw)
        if text.startswith("Error executing tool"):
            msg = text.split(":", 1)[1].strip() if ":" in text else text
            if KEY_MISSING_TAG in msg:
                self.ctx.fred_key_missing = config.FRED_KEY_HELP
            self.ctx.log(self.name, args, False, msg)
            raise ToolError(msg)
        out = json.loads(text)
        if "handle" in out:
            self.ctx.handles.append({"tool": self.name, **out})
        self.ctx.log(self.name, args, True, _brief(out))
        return out


def _brief(out: dict) -> str:
    if "results" in out:
        return ", ".join(f"{r['id']} ({r['frequency']}, {r['observation_start']}..{r['observation_end']})"
                         for r in out["results"][:8]) or "no results"
    keys = ("handle", "series_id", "units", "frequency", "start", "end", "covers_requested", "coverage_problem")
    return json.dumps({k: out[k] for k in keys if k in out})


class SearchSeries(_McpTool):
    name = "search_series"
    description = ("Keyword search of FRED. Returns a dict with 'results': a list of {id, title, units, frequency, "
                   "seasonal_adjustment, observation_start, observation_end}. Pick a series whose frequency and date "
                   "range fit the question; if none fit, search again with different words.")
    inputs = {"query": {"type": "string", "description": "search words, e.g. 'unemployment rate'"},
              "limit": {"type": "integer", "description": "max results (default 10)", "nullable": True}}

    def forward(self, query, limit=10):
        return self._call(query=query, limit=limit or 10)


class SeriesInfo(_McpTool):
    name = "series_info"
    description = "Metadata for one FRED series: units, frequency, seasonal_adjustment, observation_start/end."
    inputs = {"series_id": {"type": "string", "description": "FRED id, e.g. 'UNRATE'"}}

    def forward(self, series_id):
        return self._call(series_id=series_id)


class GetObservations(_McpTool):
    name = "get_observations"
    description = ("Fetch a series between start and end (YYYY-MM-DD; '' = open). Returns a summary dict, NOT rows: "
                   "{handle, series_id, units, frequency, rows, start, end, first, last, covers_requested}. "
                   "If covers_requested is False, choose another series. Use load(handle) to get the DataFrame.")
    inputs = {"series_id": {"type": "string", "description": "FRED id"},
              "start": {"type": "string", "description": "YYYY-MM-DD or ''", "nullable": True},
              "end": {"type": "string", "description": "YYYY-MM-DD or ''", "nullable": True}}

    def forward(self, series_id, start="", end=""):
        return self._call(series_id=series_id, start=start or "", end=end or "")


class AlignSeries(_McpTool):
    name = "align_series"
    description = ("Resample several series to one frequency ('D','W','M','Q','A') using how ('mean','last','first',"
                   "'sum','min','max') and keep the overlapping dates. Raises an error if a series is coarser than "
                   "the target. Returns a summary dict with a handle; columns of the frame are the series ids.")
    inputs = {"series_ids": {"type": "array", "description": "list of FRED ids"},
              "target_frequency": {"type": "string", "description": "'M' by default", "nullable": True},
              "how": {"type": "string", "description": "'mean' by default", "nullable": True}}

    def forward(self, series_ids, target_frequency="M", how="mean"):
        return self._call(series_ids=list(series_ids), target_frequency=target_frequency or "M", how=how or "mean")


class EventWindow(_McpTool):
    name = "event_window"
    description = ("Core tool for comparing past episodes. One path per event date, aligned on t=0 (the event month), "
                   "t from -months_before to +months_after, optionally indexed to 100 at t=0. Returns a summary dict "
                   "with a handle and 'paths' (per event: t0_value, first, last, min, max, complete). The frame behind "
                   "the handle has index t and one column per event date (column name = 'YYYY-MM-DD').")
    inputs = {"series_id": {"type": "string", "description": "FRED id (monthly or finer)"},
              "event_dates": {"type": "array", "description": "list of 'YYYY-MM-DD' event dates"},
              "months_before": {"type": "integer", "description": "default 12", "nullable": True},
              "months_after": {"type": "integer", "description": "default 24", "nullable": True},
              "index_to_zero": {"type": "boolean", "description": "index each path to 100 at t=0", "nullable": True}}

    def forward(self, series_id, event_dates, months_before=12, months_after=24, index_to_zero=False):
        return self._call(series_id=series_id, event_dates=list(event_dates),
                          months_before=12 if months_before is None else int(months_before),
                          months_after=24 if months_after is None else int(months_after),
                          index_to_zero=bool(index_to_zero))


class Recall(_CtxTool):
    name = "recall"
    description = ("Search the local knowledge notes (Fed hiking/cutting cycle dates, NBER recession dates, a FRED "
                   "series glossary, interpretation notes). Returns the top 3 passages as a list of "
                   "{source, text}. Call this FIRST for any question about a past period or event.")
    inputs = {"question": {"type": "string", "description": "what you need to know"}}
    output_type = "array"

    def __init__(self, ctx, knowledge):
        super().__init__(ctx, knowledge=knowledge)

    def forward(self, question):
        hits = self.knowledge.recall(question)
        self.ctx.recall_called = True
        self.ctx.recall_sources += [h["source"] for h in hits]
        self.ctx.log("recall", {"question": question}, True, ", ".join(f"{h['source']}::{h['heading']}" for h in hits))
        return [{"source": h["source"], "text": h["text"]} for h in hits]


class Load(_CtxTool):
    name = "load"
    description = ("Return the pandas DataFrame stored under a handle. Observation frames have a DatetimeIndex and "
                   "one column named by the series id; event_window frames have integer index t and one column per "
                   "event date. Do not print whole frames.")
    inputs = {"handle": {"type": "string", "description": "the 'handle' value a tool returned"}}
    output_type = "any"

    def __init__(self, ctx, store):
        super().__init__(ctx, store=store)

    def forward(self, handle):
        if isinstance(handle, dict):
            handle = handle.get("handle", "")
        try:
            df, _ = self.store.get(handle)
        except KeyError as e:
            raise ToolError(str(e)) from None
        return df


class SaveChart(_CtxTool):
    name = "save_chart"
    description = ("Save the current matplotlib figure as a chart for the answer and return its file path. You may "
                   "save several charts (one figure each); pass the most important one as 'chart'. Before calling, "
                   "set a title and a y-axis label that states the units exactly as series_info reports them "
                   "(e.g. 'Percent'), or 'Index (t=0 = 100)' for indexed event windows.")
    inputs = {"title": {"type": "string", "description": "short chart title", "nullable": True}}
    output_type = "string"

    def forward(self, title=None):
        import matplotlib.pyplot as plt
        fig = plt.gcf()
        if title:
            fig.suptitle(title)
        axes = [ax for ax in fig.get_axes() if ax.has_data()]
        if not axes:
            raise ToolError("The current figure has no plotted data. Plot first, then call save_chart().")
        from agent.chart_style import label_line_ends
        for ax in axes:
            label_line_ends(ax)  # direct labels so identity never relies on colour alone
        path = config.CHART_DIR / f"{self.ctx.run_id}_{len(self.ctx.charts) + 1}.png"
        fig.savefig(path, dpi=150, bbox_inches="tight")
        plt.close(fig)
        self.ctx.charts.append({"path": str(path), "ylabels": [ax.get_ylabel() for ax in axes],
                                "title": title or "", "phase": self.ctx.phase})
        return str(path)


def _resolve(store: HandleStore, handle: str, when, column: str | None):
    """Value, date, series id, units label and t0 for one cell of a handle's frame."""
    if isinstance(handle, dict):
        handle = handle.get("handle", "")
    try:
        df, meta = store.get(handle)
    except KeyError as e:
        raise ToolError(str(e)) from None
    if column in (None, ""):
        if df.shape[1] > 1:
            raise ToolError(f"Handle {handle} has several columns {list(df.columns)}; pass column=...")
        column = df.columns[0]
    column = str(column)
    if column not in df.columns:
        raise ToolError(f"No column {column!r} in {handle}; columns are {list(df.columns)}")
    s = df[column].dropna()
    kind = meta["kind"]
    if kind == "event_window":
        t = int(when)
        if t not in s.index:
            raise ToolError(f"No value at t={t} for {column} in {handle} (available t {s.index.min()}..{s.index.max()})")
        t0 = pd.Timestamp(meta["t0_months"][column])
        date = (t0 + pd.DateOffset(months=t)).date()
        sid = meta["series_id"]
        units = f"Index (t0 {t0.date()} = 100)" if meta.get("index_to_zero") else meta["units"]
        return float(s.loc[t]), str(date), sid, units, meta
    ts = pd.Timestamp(str(when))
    s_upto = s[s.index <= ts]
    if s_upto.empty:
        raise ToolError(f"No observation on or before {when} in {handle} (starts {s.index.min().date()})")
    date = s_upto.index[-1]
    sid = column if kind == "aligned" else meta["series_id"]
    units = meta["units"][sid] if kind == "aligned" else meta["units"]
    return float(s_upto.iloc[-1]), str(date.date()), sid, units, meta


class Cite(_CtxTool):
    name = "cite"
    description = ("Return a value from a handle formatted with its citation, e.g. '3.6 [UNRATE, Percent, as of "
                   "2023-07-01]'. For event_window handles, 'when' is t (int months from the event) and 'column' is "
                   "the event date column; otherwise 'when' is a date 'YYYY-MM-DD' (latest observation on or before "
                   "it). Use this for EVERY number in the answer.")
    inputs = {"handle": {"type": "string", "description": "handle"},
              "when": {"type": "any", "description": "date string, or int t for event windows"},
              "column": {"type": "string", "description": "column name if the frame has several", "nullable": True}}
    output_type = "string"

    def __init__(self, ctx, store):
        super().__init__(ctx, store=store)

    def forward(self, handle, when, column=None):
        v, date, sid, units, _ = _resolve(self.store, handle, when, column)
        return f"{fmt_value(v)} [{sid}, {units}, as of {date}]"


class CiteChange(_CtxTool):
    name = "cite_change"
    description = ("Return the change in a handle's values between two points with its citation. kind='diff' gives "
                   "end minus start (percentage points for Percent series), kind='pct' gives percent change. "
                   "Example: '+1.2 [UNRATE, percentage points, 2022-03-01 to 2023-07-01]'. 'start'/'end' are dates, "
                   "or t values for event_window handles.")
    inputs = {"handle": {"type": "string", "description": "handle"},
              "start": {"type": "any", "description": "start date or t"},
              "end": {"type": "any", "description": "end date or t"},
              "column": {"type": "string", "description": "column name if several", "nullable": True},
              "kind": {"type": "string", "description": "'diff' (default) or 'pct'", "nullable": True}}
    output_type = "string"

    def __init__(self, ctx, store):
        super().__init__(ctx, store=store)

    def forward(self, handle, start, end, column=None, kind="diff"):
        v0, d0, sid, units, _ = _resolve(self.store, handle, start, column)
        v1, d1, _, _, _ = _resolve(self.store, handle, end, column)
        if (kind or "diff") == "pct":
            if v0 == 0:
                raise ToolError("Percent change from zero is undefined")
            val, label = (v1 / v0 - 1) * 100, "percent change"
        else:
            val = v1 - v0
            label = "percentage points" if units.strip().lower() == "percent" else f"change in {units}"
        sign = "+" if val > 0 else ""
        return f"{sign}{fmt_value(val)} [{sid}, {label}, {d0} to {d1}]"


def build_tools(ctx: RunContext, mcp_tools: dict, knowledge, store: HandleStore) -> list[Tool]:
    return [
        Recall(ctx, knowledge),
        SearchSeries(ctx, mcp_tools["search_series"]),
        SeriesInfo(ctx, mcp_tools["series_info"]),
        GetObservations(ctx, mcp_tools["get_observations"]),
        AlignSeries(ctx, mcp_tools["align_series"]),
        EventWindow(ctx, mcp_tools["event_window"]),
        Load(ctx, store),
        SaveChart(ctx),
        Cite(ctx, store),
        CiteChange(ctx, store),
    ]


def as_json(obj: Any) -> str:
    return json.dumps(obj, default=str)
