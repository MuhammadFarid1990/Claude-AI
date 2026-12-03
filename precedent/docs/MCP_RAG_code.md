# Precedent: MCP and RAG code
All code below is copied directly from the project (branch `claude/beautiful-planck-m88ybt`, folder `precedent/`).
**Contents**
- Part 1 · MCP (ContextFabric): server · FRED client · tool implementations · handle store · pandas transforms · client side
- Part 2 · RAG (Knowledge-Grounded Generation): index and retrieval · history dates · retrieve-then-generate · recall tool · the five notes

---

# Part 1 · MCP (ContextFabric)
**Process:** Prism (MCP host) → MCP client → ContextFabric server (stdio JSON-RPC) → cache first → FRED API if needed → data stored under a handle → summary back → agent code loads the handle.

## The MCP server: five FRED tools over stdio
`mcp_server/server.py`

```python
"""Precedent MCP server: FRED exposed as five tools over stdio.

Run:  python -m mcp_server.server
The agent launches this as a subprocess and talks MCP to it. Tools return
compact summaries plus a handle; the dataframe itself stays in the handle store.
"""
from __future__ import annotations

import json
import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from mcp.server.fastmcp import FastMCP  # noqa: E402

from mcp_server.fred_client import FredClient, FredKeyMissing  # noqa: E402
from mcp_server.service import FredTools  # noqa: E402
from mcp_server.store import HandleStore  # noqa: E402

KEY_MISSING_TAG = "FRED_KEY_MISSING"

mcp = FastMCP("precedent-fred")


def _build_tools() -> FredTools:
    transport = None
    if os.getenv("PRECEDENT_FAKE_FRED") == "1":  # offline test mode only
        from tests.fake_fred import fake_transport
        transport = fake_transport
        os.environ.setdefault("FRED_API_KEY", "offline-test-not-a-key")
        print("[precedent-fred] OFFLINE TEST MODE: synthetic FRED data", file=sys.stderr)
    store = HandleStore()
    store.purge_older_than(7 * 24 * 3600)
    return FredTools(FredClient(transport=transport), store)


TOOLS = _build_tools()


def _call(fn, *args, **kwargs) -> str:
    try:
        return json.dumps(fn(*args, **kwargs), default=str)
    except FredKeyMissing as e:
        # SystemExit would kill the server; surface the message as a tool error instead.
        raise RuntimeError(f"{KEY_MISSING_TAG}: {e.code}") from None


@mcp.tool()
def search_series(query: str, limit: int = 10) -> str:
    """Keyword search of FRED. Returns up to `limit` series with id, title, units,
    frequency, observation_start and observation_end. No data rows."""
    return _call(TOOLS.search_series, query, limit)


@mcp.tool()
def series_info(series_id: str) -> str:
    """Metadata for one FRED series: units, frequency, seasonal adjustment, date range."""
    return _call(TOOLS.series_info, series_id)


@mcp.tool()
def get_observations(series_id: str, start: str = "", end: str = "") -> str:
    """Fetch observations for start..end (YYYY-MM-DD, empty = open). Stores the data
    under a handle and returns only a summary: handle, units, frequency, row count,
    date range, first and last values, and whether the requested window is covered."""
    return _call(TOOLS.get_observations, series_id, start or None, end or None)


@mcp.tool()
def align_series(series_ids: list[str], target_frequency: str = "M", how: str = "mean") -> str:
    """Resample several series to one frequency (D, W, M, Q, A) with `how`
    (mean, last, first, sum, min, max) and join on the overlap. Errors on a frequency
    mismatch that would need upsampling. Returns a handle and summary."""
    return _call(TOOLS.align_series, series_ids, target_frequency, how)


@mcp.tool()
def event_window(series_id: str, event_dates: list[str], months_before: int = 12,
                 months_after: int = 24, index_to_zero: bool = False) -> str:
    """One path per event date aligned on t=0 (the event month); t runs from
    -months_before to +months_after. Optionally index each path to 100 at t=0.
    Returns a handle (frame index t, one column per event) and per-path summaries."""
    return _call(TOOLS.event_window, series_id, event_dates, months_before, months_after, index_to_zero)


if __name__ == "__main__":
    mcp.run()
```

## FRED client: cache first, 0.6 s spacing, 429 backoff, stale fallback
`mcp_server/fred_client.py`

```python
"""FRED HTTP client with SQLite response cache and rate limiting.

Only the MCP server and the passive collector use this module. The agent never
imports it: it reaches FRED through MCP tools.

Cache: every response is stored in SQLite keyed by its call signature (endpoint
plus sorted parameters, API key excluded) with a fetch timestamp. Fresh entries
are served without touching the network. If the network fails, a stale entry is
served and flagged, so a demo survives a dead connection.

Rate limit: FRED allows 120 requests/minute per key. We keep at least
MIN_INTERVAL_S between network calls and retry HTTP 429 with exponential
backoff.
"""
from __future__ import annotations

import json
import os
import sqlite3
import sys
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
from dataclasses import dataclass
from typing import Callable

import config

BASE_URL = "https://api.stlouisfed.org/fred"
MIN_INTERVAL_S = 0.6
MAX_429_RETRIES = 5
BACKOFF_BASE_S = 1.0

# Freshness windows per endpoint, in seconds.
TTL = {
    "series/observations": 6 * 3600,
    "series": 7 * 24 * 3600,
    "series/search": 7 * 24 * 3600,
}


class FredKeyMissing(SystemExit):
    """Raised when a network call is needed and no key is configured.

    Subclasses SystemExit so direct scripts exit with the help message. The MCP
    server catches it and returns the same message as a tool error.
    """

    def __init__(self):
        super().__init__(config.FRED_KEY_HELP)


class FredError(RuntimeError):
    pass


# transport(url) -> (status, body_text, headers_dict). Injectable for offline tests.
Transport = Callable[[str], tuple[int, str, dict]]


def urllib_transport(url: str) -> tuple[int, str, dict]:
    req = urllib.request.Request(url, headers={"User-Agent": "precedent/0.1"})
    try:
        with urllib.request.urlopen(req, timeout=30) as resp:
            return resp.status, resp.read().decode("utf-8"), dict(resp.headers)
    except urllib.error.HTTPError as e:
        body = e.read().decode("utf-8", errors="replace") if e.fp else ""
        return e.code, body, dict(e.headers or {})


@dataclass
class Response:
    data: dict
    source: str  # "cache" | "network" | "stale-cache"
    fetched_at: float


def connect(db_path=None) -> sqlite3.Connection:
    conn = sqlite3.connect(db_path or config.DB_PATH, timeout=30, check_same_thread=False)
    conn.execute("PRAGMA journal_mode=WAL")
    conn.executescript(
        """
        CREATE TABLE IF NOT EXISTS fred_cache (
            signature TEXT PRIMARY KEY,
            endpoint TEXT NOT NULL,
            params TEXT NOT NULL,
            body TEXT NOT NULL,
            fetched_at REAL NOT NULL
        );
        CREATE TABLE IF NOT EXISTS fred_call_log (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            ts REAL NOT NULL,
            endpoint TEXT NOT NULL,
            signature TEXT NOT NULL,
            source TEXT NOT NULL
        );
        """
    )
    return conn


def signature(endpoint: str, params: dict) -> str:
    clean = {k: str(v) for k, v in sorted(params.items()) if k not in ("api_key", "file_type")}
    return endpoint + "?" + urllib.parse.urlencode(clean)


class FredClient:
    _lock = threading.Lock()
    _last_network_call = 0.0

    def __init__(self, db_path=None, transport: Transport | None = None, sleep=time.sleep):
        self.conn = connect(db_path)
        if transport is None and os.getenv("PRECEDENT_FAKE_FRED") == "1":  # offline test mode only
            from tests.fake_fred import fake_transport
            transport = fake_transport
            os.environ.setdefault("FRED_API_KEY", "offline-test-not-a-key")
        self.transport = transport or urllib_transport
        self.sleep = sleep

    # ---------- cache ----------
    def _cached(self, sig: str):
        return self.conn.execute(
            "SELECT body, fetched_at FROM fred_cache WHERE signature=?", (sig,)
        ).fetchone()

    def _store(self, sig, endpoint, params, body):
        now = time.time()
        with self.conn:
            self.conn.execute(
                "INSERT OR REPLACE INTO fred_cache VALUES (?,?,?,?,?)",
                (sig, endpoint, json.dumps(params, sort_keys=True), body, now),
            )
        return now

    def _log(self, endpoint, sig, source):
        with self.conn:
            self.conn.execute(
                "INSERT INTO fred_call_log (ts, endpoint, signature, source) VALUES (?,?,?,?)",
                (time.time(), endpoint, sig, source),
            )

    # ---------- network ----------
    def _throttle(self):
        with FredClient._lock:
            wait = MIN_INTERVAL_S - (time.time() - FredClient._last_network_call)
            if wait > 0:
                self.sleep(wait)
            FredClient._last_network_call = time.time()

    def _fetch(self, endpoint: str, params: dict) -> str:
        key = config.fred_api_key()
        if not key:
            raise FredKeyMissing()
        query = urllib.parse.urlencode({**params, "api_key": key, "file_type": "json"})
        url = f"{BASE_URL}/{endpoint}?{query}"
        for attempt in range(MAX_429_RETRIES + 1):
            self._throttle()
            status, body, headers = self.transport(url)
            if status == 429:
                if attempt == MAX_429_RETRIES:
                    raise FredError(f"FRED rate limit (HTTP 429) persisted after {MAX_429_RETRIES} retries")
                delay = BACKOFF_BASE_S * (2**attempt)
                print(f"[fred] 429 on {endpoint}; backing off {delay:.1f}s", file=sys.stderr)
                self.sleep(delay)
                continue
            if status != 200:
                msg = body
                try:
                    msg = json.loads(body).get("error_message", body)
                except Exception:
                    pass
                if status in (400, 404):
                    raise FredError(f"FRED rejected {endpoint} {params}: {msg}")
                raise FredError(f"FRED HTTP {status} on {endpoint}: {msg[:200]}")
            return body
        raise AssertionError("unreachable")

    def get(self, endpoint: str, params: dict, force_refresh: bool = False) -> Response:
        sig = signature(endpoint, params)
        row = self._cached(sig)
        ttl = TTL.get(endpoint, 6 * 3600)
        if row and not force_refresh and time.time() - row[1] < ttl:
            self._log(endpoint, sig, "cache")
            return Response(json.loads(row[0]), "cache", row[1])
        try:
            body = self._fetch(endpoint, params)
        except FredKeyMissing:
            raise
        except FredError:
            raise
        except Exception as e:  # network down, DNS, timeout
            if row:
                print(f"[fred] network error ({e}); serving stale cache for {sig}", file=sys.stderr)
                self._log(endpoint, sig, "stale-cache")
                return Response(json.loads(row[0]), "stale-cache", row[1])
            raise FredError(f"FRED unreachable and no cached copy of {sig}: {e}") from e
        fetched = self._store(sig, endpoint, params, body)
        self._log(endpoint, sig, "network")
        return Response(json.loads(body), "network", fetched)

    # ---------- endpoints ----------
    def search(self, text: str, limit: int = 10) -> Response:
        return self.get(
            "series/search",
            {"search_text": text, "limit": int(limit), "order_by": "popularity", "sort_order": "desc"},
        )

    def series(self, series_id: str) -> Response:
        return self.get("series", {"series_id": series_id.upper()})

    def observations(self, series_id: str, force_refresh: bool = False) -> Response:
        # Always the full history: one cached call serves every later date slice.
        return self.get("series/observations", {"series_id": series_id.upper()}, force_refresh)


def cache_stats(conn: sqlite3.Connection, since_ts: float = 0.0) -> dict:
    rows = conn.execute(
        "SELECT source, COUNT(*) FROM fred_call_log WHERE ts >= ? GROUP BY source", (since_ts,)
    ).fetchall()
    out = {"cache": 0, "network": 0, "stale-cache": 0}
    out.update(dict(rows))
    return out
```

## Tool implementations: return summaries, never rows
`mcp_server/service.py`

```python
"""Tool implementations, independent of the MCP protocol.

Every method returns a compact JSON-able summary. Observation rows go into the
HandleStore, never into the return value (context discipline).
"""
from __future__ import annotations

import pandas as pd

from mcp_server import analysis
from mcp_server.fred_client import FredClient
from mcp_server.store import HandleStore

SEARCH_LIMIT_MAX = 20


def _point(s: pd.Series, i: int) -> dict:
    return {"date": str(s.index[i].date()), "value": analysis._fmt(s.iloc[i])}


class FredTools:
    def __init__(self, client: FredClient | None = None, store: HandleStore | None = None):
        self.client = client or FredClient()
        self.store = store or HandleStore()
        self._meta_cache: dict[str, dict] = {}

    # ----- helpers -----
    def _meta(self, series_id: str) -> dict:
        sid = series_id.strip().upper()
        if sid not in self._meta_cache:
            r = self.client.series(sid)
            seriess = r.data.get("seriess") or []
            if not seriess:
                raise ValueError(f"FRED has no series {sid!r}. Use search_series to find a valid id.")
            m = seriess[0]
            self._meta_cache[sid] = {
                "series_id": m["id"],
                "title": m.get("title"),
                "units": m.get("units"),
                "units_short": m.get("units_short"),
                "frequency": m.get("frequency"),
                "frequency_short": m.get("frequency_short"),
                "seasonal_adjustment": m.get("seasonal_adjustment"),
                "observation_start": m.get("observation_start"),
                "observation_end": m.get("observation_end"),
                "last_updated": m.get("last_updated"),
            }
        return self._meta_cache[sid]

    def _series(self, series_id: str) -> tuple[pd.Series, dict, str]:
        meta = self._meta(series_id)
        r = self.client.observations(meta["series_id"])
        s = analysis.observations_to_series(r.data.get("observations", []), meta["series_id"])
        if s.empty:
            raise ValueError(f"{meta['series_id']} returned no numeric observations.")
        return s, meta, r.source

    # ----- tools -----
    def search_series(self, query: str, limit: int = 10) -> dict:
        limit = max(1, min(int(limit), SEARCH_LIMIT_MAX))
        r = self.client.search(query, limit)
        results = [
            {
                "id": m["id"],
                "title": m.get("title"),
                "units": m.get("units"),
                "frequency": m.get("frequency"),
                "seasonal_adjustment": m.get("seasonal_adjustment_short"),
                "observation_start": m.get("observation_start"),
                "observation_end": m.get("observation_end"),
            }
            for m in (r.data.get("seriess") or [])[:limit]
        ]
        return {"query": query, "count": len(results), "results": results, "source": r.source}

    def series_info(self, series_id: str) -> dict:
        return dict(self._meta(series_id))

    def get_observations(self, series_id: str, start: str | None = None, end: str | None = None) -> dict:
        s_full, meta, source = self._series(series_id)
        code = analysis.freq_code(meta["frequency_short"])
        ok, note = analysis.covers(s_full, start, end, code)
        s = analysis.slice_range(s_full, start, end)
        if s.empty:
            raise ValueError(
                f"{meta['series_id']} has no observations between {start} and {end} "
                f"(series covers {s_full.index.min().date()}..{s_full.index.max().date()}). "
                f"Search again for a different series."
            )
        handle = self.store.put(meta["series_id"], "observations", s.to_frame(meta["series_id"]),
                                {**meta, "requested": [start, end]})
        out = {
            "handle": handle,
            "series_id": meta["series_id"],
            "units": meta["units"],
            "frequency": meta["frequency"],
            "rows": int(len(s)),
            "start": str(s.index.min().date()),
            "end": str(s.index.max().date()),
            "first": _point(s, 0),
            "last": _point(s, -1),
            "requested": [start, end],
            "covers_requested": ok,
            "source": source,
        }
        if not ok:
            out["coverage_problem"] = note + ". Search again with different terms for a series that covers the window."
        return out

    def align_series(self, series_ids: list[str], target_frequency: str = "M", how: str = "mean") -> dict:
        if isinstance(series_ids, str):
            series_ids = [x.strip() for x in series_ids.split(",") if x.strip()]
        if len(series_ids) < 2:
            raise ValueError("align_series needs at least two series ids")
        frames, metas = {}, {}
        for sid in series_ids:
            s, meta, _ = self._series(sid)
            frames[meta["series_id"]] = (s, analysis.freq_code(meta["frequency_short"]))
            metas[meta["series_id"]] = meta
        df, info = analysis.align(frames, target_frequency, how)
        handle = self.store.put("aligned", "aligned", df, {
            "series_ids": list(df.columns), "units": {k: m["units"] for k, m in metas.items()},
            "target_frequency": target_frequency.upper(), "how": how,
        })
        first, last = df.iloc[0], df.iloc[-1]
        return {
            "handle": handle,
            "series_ids": list(df.columns),
            "units": {k: m["units"] for k, m in metas.items()},
            "source_frequencies": {k: m["frequency"] for k, m in metas.items()},
            "frequency": analysis.FREQ_NAME[target_frequency.upper()],
            "how": how,
            "rows": int(len(df)),
            "start": str(df.index.min().date()),
            "end": str(df.index.max().date()),
            "first": {"date": str(df.index[0].date()), "values": {k: analysis._fmt(v) for k, v in first.items()}},
            "last": {"date": str(df.index[-1].date()), "values": {k: analysis._fmt(v) for k, v in last.items()}},
            **info,
        }

    def event_window(self, series_id: str, event_dates: list[str], months_before: int = 12,
                     months_after: int = 24, index_to_zero: bool = False) -> dict:
        if isinstance(event_dates, str):
            event_dates = [x.strip() for x in event_dates.split(",") if x.strip()]
        s, meta, _ = self._series(series_id)
        code = analysis.freq_code(meta["frequency_short"])
        frame, paths = analysis.event_window(s, code, event_dates, int(months_before), int(months_after),
                                             bool(index_to_zero))
        units = f"Index, t=0 value = 100 (source units: {meta['units']})" if index_to_zero else meta["units"]
        handle = self.store.put(f"{meta['series_id']}_ew", "event_window", frame, {
            **meta, "event_dates": [p["event"] for p in paths],
            "t0_months": {p["event"]: p["t0_month"] for p in paths},
            "index_to_zero": bool(index_to_zero), "window_units": units,
            "months_before": int(months_before), "months_after": int(months_after),
        })
        return {
            "handle": handle,
            "series_id": meta["series_id"],
            "units": units,
            "source_units": meta["units"],
            "frequency": "Monthly; index t = months since the event month",
            "source_frequency": meta["frequency"],
            "months_before": int(months_before),
            "months_after": int(months_after),
            "index_to_zero": bool(index_to_zero),
            "rows": int(len(frame)),
            "columns": list(frame.columns),
            "paths": paths,
            "series_last_observation": str(s.index.max().date()),
        }
```

## Handle store: data saved under a name for the agent's code
`mcp_server/store.py`

```python
"""Named-handle store for dataframes.

Tools never return observation rows. They put the frame here under a handle
name (a valid Python identifier) and return a compact summary. The agent's
code loads the frame by handle. Backed by SQLite because the MCP server and the
agent's Python session are separate processes.
"""
from __future__ import annotations

import json
import re
import time

import pandas as pd

from mcp_server.fred_client import connect

SCHEMA = """
CREATE TABLE IF NOT EXISTS handles (
    name TEXT PRIMARY KEY,
    kind TEXT NOT NULL,
    meta TEXT NOT NULL,
    frame TEXT NOT NULL,
    index_kind TEXT NOT NULL,
    created REAL NOT NULL
);
"""


class HandleStore:
    def __init__(self, db_path=None):
        self.conn = connect(db_path)
        self.conn.executescript(SCHEMA)

    def _next_name(self, stem: str) -> str:
        stem = re.sub(r"[^a-z0-9]+", "_", stem.lower()).strip("_") or "frame"
        if stem[0].isdigit():
            stem = "s_" + stem
        n = self.conn.execute("SELECT COUNT(*) FROM handles").fetchone()[0] + 1
        name = f"{stem}_{n}"
        while self.conn.execute("SELECT 1 FROM handles WHERE name=?", (name,)).fetchone():
            n += 1
            name = f"{stem}_{n}"
        return name

    def put(self, stem: str, kind: str, df: pd.DataFrame, meta: dict) -> str:
        name = self._next_name(stem)
        index_kind = "datetime" if isinstance(df.index, pd.DatetimeIndex) else "int"
        idx = [str(i.date()) if index_kind == "datetime" else int(i) for i in df.index]
        vals = [[None if pd.isna(v) else float(v) for v in row] for row in df.to_numpy()]
        payload = json.dumps({"index": idx, "columns": [str(c) for c in df.columns], "data": vals})
        with self.conn:
            self.conn.execute(
                "INSERT INTO handles VALUES (?,?,?,?,?,?)",
                (name, kind, json.dumps(meta, default=str), payload, index_kind, time.time()),
            )
        return name

    def get(self, name: str) -> tuple[pd.DataFrame, dict]:
        row = self.conn.execute(
            "SELECT frame, meta, index_kind, kind FROM handles WHERE name=?", (name,)
        ).fetchone()
        if not row:
            raise KeyError(f"No data handle named {name!r}. Use the 'handle' value a tool returned.")
        p = json.loads(row[0])
        df = pd.DataFrame(p["data"], index=p["index"], columns=p["columns"], dtype="float64")
        if row[2] == "datetime":
            df.index = pd.DatetimeIndex(pd.to_datetime(df.index))
            df.index.name = "date"
        else:
            df.index = df.index.astype(int)
            df.index.name = "t"
        meta = json.loads(row[1])
        meta["kind"] = row[3]
        return df, meta

    def purge_older_than(self, seconds: float):
        with self.conn:
            self.conn.execute("DELETE FROM handles WHERE created < ?", (time.time() - seconds,))
```

## Pandas transforms: coverage, alignment, event windows
`mcp_server/analysis.py`

```python
"""Pure pandas transforms behind the MCP tools. No I/O here, so it is unit-testable."""
from __future__ import annotations

import math

import numpy as np
import pandas as pd

# FRED frequency_short codes, finest to coarsest.
FREQ_RANK = {"D": 0, "W": 1, "BW": 2, "M": 3, "Q": 4, "SA": 5, "A": 6}
FREQ_NAME = {"D": "Daily", "W": "Weekly", "BW": "Biweekly", "M": "Monthly", "Q": "Quarterly",
             "SA": "Semiannual", "A": "Annual"}
PANDAS_RULE = {"D": "D", "W": "W-SAT", "M": "MS", "Q": "QS", "A": "YS"}
HOW = {"mean", "last", "first", "sum", "min", "max"}


def freq_code(frequency_short: str) -> str:
    code = (frequency_short or "").upper().split(",")[0].strip()
    # FRED uses e.g. "W" for all weekly variants, "D" for daily; normalize the rest.
    if code.startswith("W"):
        return "W"
    if code not in FREQ_RANK:
        raise ValueError(f"Unknown FRED frequency code {frequency_short!r}")
    return code


def observations_to_series(obs: list[dict], series_id: str) -> pd.Series:
    dates = pd.to_datetime([o["date"] for o in obs])
    vals = pd.to_numeric([o["value"] for o in obs], errors="coerce")  # FRED uses "." for missing
    s = pd.Series(vals, index=dates, name=series_id, dtype="float64").dropna()
    s.index.name = "date"
    return s


def _fmt(v) -> float | None:
    if v is None or (isinstance(v, float) and math.isnan(v)):
        return None
    return round(float(v), 4)


def slice_range(s: pd.Series, start: str | None, end: str | None) -> pd.Series:
    out = s
    if start:
        out = out[out.index >= pd.Timestamp(start)]
    if end:
        out = out[out.index <= pd.Timestamp(end)]
    return out


def covers(s_full: pd.Series, start: str | None, end: str | None, freq: str) -> tuple[bool, str]:
    """Does the full series cover [start, end]? Allows one period of slack at each edge."""
    if s_full.empty:
        return False, "series has no observations"
    slack = {"D": pd.Timedelta(days=5), "W": pd.Timedelta(days=8), "BW": pd.Timedelta(days=15),
             "M": pd.Timedelta(days=32), "Q": pd.Timedelta(days=93), "SA": pd.Timedelta(days=184),
             "A": pd.Timedelta(days=366)}[freq]
    problems = []
    if start and s_full.index.min() > pd.Timestamp(start) + slack:
        problems.append(f"series starts {s_full.index.min().date()}, after requested start {start}")
    if end and s_full.index.max() < pd.Timestamp(end) - slack:
        problems.append(f"series ends {s_full.index.max().date()}, before requested end {end}")
    return (not problems), "; ".join(problems)


def align(frames: dict[str, tuple[pd.Series, str]], target: str, how: str = "mean") -> tuple[pd.DataFrame, dict]:
    target = target.upper()
    if target not in PANDAS_RULE:
        raise ValueError(f"target_frequency must be one of {sorted(PANDAS_RULE)}, got {target!r}")
    if how not in HOW:
        raise ValueError(f"how must be one of {sorted(HOW)}, got {how!r}")
    cols = {}
    for sid, (s, code) in frames.items():
        if FREQ_RANK[code] > FREQ_RANK[target]:
            raise ValueError(
                f"Frequency mismatch: {sid} is {FREQ_NAME[code]} but target_frequency is "
                f"{FREQ_NAME[target]}. Upsampling would invent values between observations. "
                f"Use target_frequency='{code if code in PANDAS_RULE else 'A'}' or coarser, or pick a "
                f"{FREQ_NAME[target].lower()} series instead."
            )
        cols[sid] = getattr(s.resample(PANDAS_RULE[target]), how)()
    wide = pd.concat(cols, axis=1)
    both = wide.dropna(how="any")
    if both.empty:
        ranges = ", ".join(f"{sid} {s.index.min().date()}..{s.index.max().date()}" for sid, (s, _) in frames.items())
        raise ValueError(f"No overlapping dates after aligning to {FREQ_NAME[target]}: {ranges}")
    info = {
        "dropped_rows_outside_overlap": int(len(wide) - len(both)),
        "overlap": [str(both.index.min().date()), str(both.index.max().date())],
    }
    both.index.name = "date"
    return both, info


def to_monthly(s: pd.Series, code: str) -> pd.Series:
    if FREQ_RANK[code] > FREQ_RANK["M"]:
        raise ValueError(
            f"{s.name} is {FREQ_NAME[code]}; event windows are measured in months and need a monthly "
            f"or finer series. Search for a monthly series (frequency 'Monthly')."
        )
    if code == "M":
        out = s.copy()
        out.index = out.index.to_period("M").to_timestamp()
        return out
    return s.resample("MS").mean()


def _ranges(ts: list[int]) -> str:
    if not ts:
        return ""
    parts, start, prev = [], ts[0], ts[0]
    for t in ts[1:] + [None]:
        if t is not None and t == prev + 1:
            prev = t
            continue
        parts.append(f"{start:+d}" if start == prev else f"{start:+d}..{prev:+d}")
        if t is not None:
            start = prev = t
    return ",".join(parts)


def event_window(s: pd.Series, code: str, event_dates: list[str], before: int, after: int,
                 index_to_zero: bool) -> tuple[pd.DataFrame, list[dict]]:
    if not event_dates:
        raise ValueError("event_dates is empty")
    if before < 0 or after < 0:
        raise ValueError("months_before and months_after must be >= 0")
    monthly = to_monthly(s, code)
    first, last = monthly.index.min(), monthly.index.max()
    ts = list(range(-before, after + 1))
    cols, paths = {}, []
    for d in event_dates:
        t0 = pd.Timestamp(d).to_period("M").to_timestamp()
        need_start = t0 - pd.DateOffset(months=before)
        if need_start < first:
            raise ValueError(
                f"{s.name} starts {first.date()} but the window for event {d} needs data from "
                f"{need_start.date()}. Search for a series with a longer history, or reduce months_before."
            )
        if t0 > last:
            raise ValueError(f"Event {d} is after the last observation of {s.name} ({last.date()}).")
        dates = [t0 + pd.DateOffset(months=t) for t in ts]
        raw = pd.Series([monthly.get(x, np.nan) for x in dates], index=ts, dtype="float64")
        v0 = raw.loc[0]
        if index_to_zero:
            if pd.isna(v0) or v0 == 0:
                raise ValueError(f"Cannot index event {d} to 100: value at t=0 is {v0}.")
            vals = raw / v0 * 100.0
        else:
            vals = raw
        label = str(pd.Timestamp(d).date())
        cols[label] = vals
        missing = [t for t in ts if pd.isna(raw.loc[t])]
        truncated = [t for t in missing if dates[ts.index(t)] > last]
        nonnull = vals.dropna()

        def pt(t, _t0=t0, _vals=vals):
            return {"t": t, "date": str((_t0 + pd.DateOffset(months=t)).date()), "value": _fmt(_vals.loc[t])}

        paths.append({
            "event": label,
            "t0_month": str(t0.date()),
            "t0_value": _fmt(v0),
            "first": pt(int(nonnull.index[0])),
            "last": pt(int(nonnull.index[-1])),
            "min": pt(int(nonnull.idxmin())),
            "max": pt(int(nonnull.idxmax())),
            "complete": not missing,
            "missing_t": _ranges(missing),
            "truncated_by_series_end": bool(truncated) and len(truncated) == len(missing),
        })
    frame = pd.DataFrame(cols, index=pd.Index(ts, name="t"))
    return frame, paths
```

## MCP client for the fast paths (Ask Prism, /chart, World, Analysis)
`agent/mcp_conn.py`

```python
"""One long-lived connection to the ContextFabric MCP server, shared by quick paths.

Starting the MCP server takes a few seconds (a new Python process), so Ask Prism
and /chart reuse one connection instead of starting a server per request. The
full agent run (agent.runner) still opens its own session.
"""
from __future__ import annotations

import atexit
import json
import threading

_lock = threading.Lock()
_client = None
_tools: dict | None = None
_env_key: str | None = None


def _close():
    global _client, _tools
    if _client is not None:
        try:
            _client.disconnect()
        except Exception:
            pass
    _client, _tools = None, None


atexit.register(_close)


def tools(mcp_env: dict | None = None) -> dict:
    """Name -> smolagents Tool for the MCP server, connecting on first use."""
    global _client, _tools, _env_key
    from smolagents import MCPClient

    from agent.runner import mcp_server_params
    key = json.dumps(mcp_env or {}, sort_keys=True)
    with _lock:
        if _tools is None or key != _env_key:
            _close()
            _client = MCPClient(mcp_server_params(mcp_env), structured_output=False)
            _tools = {t.name: t for t in _client.get_tools()}
            _env_key = key
        return _tools


def call(name: str, mcp_env: dict | None = None, **kwargs) -> dict:
    """Call one MCP tool and parse its JSON summary; reconnects once if the server went away."""
    for attempt in (1, 2):
        try:
            raw = tools(mcp_env)[name](**kwargs)
            break
        except Exception:
            if attempt == 2:
                raise
            with _lock:
                _close()
    text = raw if isinstance(raw, str) else json.dumps(raw)
    if text.startswith("Error executing tool"):
        raise ValueError(text.split(":", 1)[1].strip())
    return json.loads(text)
```

## MCP client for Prism: connecting to the server
`agent/runner.py` (excerpt)

```python
    with MCPClient(mcp_server_params(mcp_env), structured_output=False) as mcp_tools:
        mcp = {t.name: t for t in mcp_tools}
        tools = build_tools(ctx, mcp, knowledge, store)
```

## How Prism calls MCP tools (and the recall-first guard)
`agent/tools.py` (excerpt)

```python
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
```

---

# Part 2 · RAG (Knowledge-Grounded Generation)
**Process:** Indexing (split notes → embed with nomic-embed-text → store vectors in SQLite) → Retrieval (embed question → cosine similarity → top 3) → Generation (passages added to Prism's task).

## Indexing and retrieval
`knowledge/rag.py`

```python
"""Local retrieval over the markdown corpus in knowledge/corpus/.

Embeds passages with nomic-embed-text through Ollama and stores vectors in
SQLite. recall(question) returns the top three passages with source file names.

    python -m knowledge.rag --build          # (re)build the index
    python -m knowledge.rag "last three hiking cycles"
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import sqlite3
import sys
import urllib.request
from pathlib import Path
from typing import Callable

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import numpy as np  # noqa: E402

import config  # noqa: E402

TOP_K = 3
# nomic-embed-text is trained with task prefixes.
DOC_PREFIX = "search_document: "
QUERY_PREFIX = "search_query: "

Embedder = Callable[[list[str]], list[list[float]]]


class OllamaUnavailable(RuntimeError):
    pass


def ollama_embed(texts: list[str]) -> list[list[float]]:
    body = json.dumps({"model": config.OLLAMA_EMBED_MODEL, "input": texts}).encode()
    req = urllib.request.Request(f"{config.OLLAMA_BASE_URL}/api/embed", data=body,
                                 headers={"Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=120) as r:
            return json.loads(r.read())["embeddings"]
    except Exception as e:
        raise OllamaUnavailable(
            f"Could not reach Ollama at {config.OLLAMA_BASE_URL} for embeddings ({e}). "
            f"Is Ollama running, and did you run: ollama pull {config.OLLAMA_EMBED_MODEL}?"
        ) from e


def split_passages(path: Path) -> list[dict]:
    """One passage per '## ' section, prefixed with the file's '# ' title for context."""
    text = path.read_text(encoding="utf-8")
    title_m = re.search(r"^# (.+)$", text, re.M)
    title = title_m.group(1).strip() if title_m else path.stem
    parts = re.split(r"^## ", text, flags=re.M)
    out = []
    intro = parts[0].strip()
    if intro:
        out.append({"source": path.name, "heading": title, "text": intro})
    for p in parts[1:]:
        heading, _, body = p.partition("\n")
        out.append({"source": path.name, "heading": heading.strip(),
                    "text": f"# {title}\n## {heading.strip()}\n{body.strip()}"})
    return out


GLOSSARY_FILE = "series_glossary.md"
ENTRY_RE = re.compile(r"^- ([A-Z0-9_]+(?: and [A-Z0-9_]+)*):\s*(.*)$")


def glossary_entries(path: Path) -> list[dict]:
    """One entry per FRED series in the glossary ("- UNRATE: ..." plus indented continuation lines)."""
    out, cur = [], None
    for line in path.read_text(encoding="utf-8").splitlines():
        m = ENTRY_RE.match(line)
        if m:
            cur = {"ids": m.group(1).split(" and "), "text": m.group(2).strip()}
            out.append(cur)
        elif cur and line.startswith("  ") and line.strip():
            cur["text"] += " " + line.strip()
        elif not line.strip() or line.startswith(("#", "-", "<")):
            cur = None
    entries = []
    for e in out:
        for sid in e["ids"]:
            entries.append({"id": sid, "text": f"{sid}: {e['text']}"})
    return entries


def _connect(db_path=None) -> sqlite3.Connection:
    conn = sqlite3.connect(db_path or config.DB_PATH, timeout=30, check_same_thread=False)
    conn.execute("""CREATE TABLE IF NOT EXISTS kb_passages (
        id INTEGER PRIMARY KEY, source TEXT, heading TEXT, text TEXT,
        vector BLOB, model TEXT, corpus_hash TEXT)""")
    conn.execute("""CREATE TABLE IF NOT EXISTS kb_series (
        id TEXT, text TEXT, vector BLOB, corpus_hash TEXT)""")
    return conn


def corpus_hash(corpus_dir: Path) -> str:
    h = hashlib.sha256()
    for f in sorted(corpus_dir.glob("*.md")):
        h.update(f.name.encode())
        h.update(f.read_bytes())
    return h.hexdigest()[:16] + ":" + config.OLLAMA_EMBED_MODEL


class Knowledge:
    def __init__(self, db_path=None, corpus_dir: Path | None = None, embed: Embedder | None = None):
        self.conn = _connect(db_path)
        self.corpus_dir = corpus_dir or config.CORPUS_DIR
        if embed is None and os.getenv("PRECEDENT_FAKE_EMBED") == "1":  # offline test mode only
            from tests.fake_embed import fake_embed
            embed = fake_embed
        self.embed = embed or ollama_embed
        self._vecs = None

    def is_current(self) -> bool:
        ch = corpus_hash(self.corpus_dir)
        row = self.conn.execute("SELECT corpus_hash FROM kb_passages LIMIT 1").fetchone()
        srow = self.conn.execute("SELECT corpus_hash FROM kb_series LIMIT 1").fetchone()
        has_glossary = (self.corpus_dir / GLOSSARY_FILE).exists()
        return bool(row) and row[0] == ch and (not has_glossary or (bool(srow) and srow[0] == ch))

    def build(self, force: bool = False) -> int:
        if self.is_current() and not force:
            return self.conn.execute("SELECT COUNT(*) FROM kb_passages").fetchone()[0]
        passages = [p for f in sorted(self.corpus_dir.glob("*.md")) for p in split_passages(f)]
        gl = self.corpus_dir / GLOSSARY_FILE
        entries = glossary_entries(gl) if gl.exists() else []
        vecs = self.embed([DOC_PREFIX + p["text"] for p in passages] + [DOC_PREFIX + e["text"] for e in entries])
        svecs, vecs = vecs[len(passages):], vecs[:len(passages)]
        ch = corpus_hash(self.corpus_dir)
        with self.conn:
            self.conn.execute("DELETE FROM kb_series")
            for e, v in zip(entries, svecs):
                a = np.asarray(v, dtype=np.float32)
                a /= np.linalg.norm(a) or 1.0
                self.conn.execute("INSERT INTO kb_series VALUES (?,?,?,?)", (e["id"], e["text"], a.tobytes(), ch))
            self.conn.execute("DELETE FROM kb_passages")
            for p, v in zip(passages, vecs):
                a = np.asarray(v, dtype=np.float32)
                a /= np.linalg.norm(a) or 1.0
                self.conn.execute(
                    "INSERT INTO kb_passages (source, heading, text, vector, model, corpus_hash) VALUES (?,?,?,?,?,?)",
                    (p["source"], p["heading"], p["text"], a.tobytes(), config.OLLAMA_EMBED_MODEL, ch))
        self._vecs = None
        self._svecs = None
        return len(passages)

    def _load(self):
        if self._vecs is None:
            rows = self.conn.execute("SELECT source, heading, text, vector FROM kb_passages ORDER BY id").fetchall()
            if not rows:
                raise RuntimeError("Knowledge index is empty. Run: python -m knowledge.rag --build")
            self._meta = [{"source": r[0], "heading": r[1], "text": r[2]} for r in rows]
            self._vecs = np.stack([np.frombuffer(r[3], dtype=np.float32) for r in rows])
        return self._meta, self._vecs

    def stats(self) -> dict:
        """Per-file passage counts and index status, for the dashboard."""
        files = {}
        for f in sorted(self.corpus_dir.glob("*.md")):
            files[f.name] = len(split_passages(f))
        indexed = self.conn.execute("SELECT COUNT(*) FROM kb_passages").fetchone()[0]
        return {"files": files, "passages": sum(files.values()), "indexed": indexed,
                "current": self.is_current(), "model": config.OLLAMA_EMBED_MODEL}

    def find_series(self, question: str, k: int = 3) -> list[dict]:
        """Rank glossary series for a question: [{id, text, score}], best first."""
        if not self.is_current():
            self.build()
        if getattr(self, "_svecs", None) is None:
            rows = self.conn.execute("SELECT id, text, vector FROM kb_series ORDER BY rowid").fetchall()
            self._smeta = [{"id": r[0], "text": r[1]} for r in rows]
            self._svecs = np.stack([np.frombuffer(r[2], dtype=np.float32) for r in rows]) if rows else None
        if self._svecs is None:
            return []
        q = np.asarray(self.embed([QUERY_PREFIX + question])[0], dtype=np.float32)
        q /= np.linalg.norm(q) or 1.0
        scores = self._svecs @ q
        return [{**self._smeta[i], "score": round(float(scores[i]), 3)} for i in np.argsort(-scores)[:k]]

    def recall(self, question: str, k: int = TOP_K) -> list[dict]:
        if not self.is_current():
            self.build()
        meta, vecs = self._load()
        q = np.asarray(self.embed([QUERY_PREFIX + question])[0], dtype=np.float32)
        q /= np.linalg.norm(q) or 1.0
        scores = vecs @ q
        top = np.argsort(-scores)[:k]
        return [{**meta[i], "score": round(float(scores[i]), 3)} for i in top]


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("question", nargs="?")
    ap.add_argument("--build", action="store_true")
    a = ap.parse_args()
    kb = Knowledge()
    if a.build:
        print(f"indexed {kb.build(force=True)} passages")
    if a.question:
        for r in kb.recall(a.question):
            print(f"\n--- {r['source']} :: {r['heading']} (score {r['score']})\n{r['text'][:400]}")
```

## Turning retrieved notes into recession and Fed-cycle dates
`knowledge/history.py`

```python
"""Historical windows (NBER recessions, Fed hiking cycles) read out of knowledge passages.

Used by the dashboard (chart shading) and by Ask Prism (event dates). Works on
retrieved passages, or straight on the corpus files when embeddings are offline.
"""
from __future__ import annotations

import re

import config

MONTHS = {m: i for i, m in enumerate(["january", "february", "march", "april", "may", "june", "july", "august",
                                       "september", "october", "november", "december"], 1)}
RECESSION_RE = re.compile(r"peak (\w+) (\d{4}), trough (\w+) (\d{4})", re.I)
HIKE_RE = re.compile(r"(\d{4})-(\d{4}) cycle: start (\d{4}-\d{2}-\d{2}), end (\d{4}-\d{2}-\d{2})")

RECESSION_QUERY = "NBER recession dates: business cycle peak and trough months"
CUT_QUERIES = ["Federal Reserve cutting cycles: start and end dates of rate cuts"]
HIKE_QUERIES = ["The last three Federal Reserve rate hiking cycles: start and end dates",
                "Earlier Federal Reserve hiking cycles: start and end dates"]


def parse_history(passages: list[dict]) -> dict:
    """Pull recession and hiking-cycle windows out of passages ({source, text})."""
    rec, hikes, cuts, sources = [], [], [], set()
    for p in passages:
        found = False
        for m in RECESSION_RE.finditer(p["text"]):
            a, b = MONTHS.get(m.group(1).lower()), MONTHS.get(m.group(3).lower())
            if a and b:
                rec.append((f"{m.group(2)}-{a:02d}-01", f"{m.group(4)}-{b:02d}-01"))
                found = True
        title = p["text"].lower().split("\n", 1)[0]
        is_hiking, is_cutting = "hiking cycles" in title, "cutting cycles" in title
        for m in (HIKE_RE.finditer(p["text"]) if (is_hiking or is_cutting) else ()):
            (hikes if is_hiking else cuts).append((m.group(3), m.group(4), f"{m.group(1)}-{m.group(2)}"))
            found = True
        if found:
            sources.add(p["source"])
    return {"recessions": sorted(set(rec)), "hikes": sorted(set(hikes)), "cuts": sorted(set(cuts)),
            "sources": sorted(sources)}


def retrieve_history(knowledge) -> dict:
    """History via retrieval (Knowledge-Grounded Generation)."""
    hits = knowledge.recall(RECESSION_QUERY, k=3)
    for q in HIKE_QUERIES + CUT_QUERIES:
        hits += knowledge.recall(q, k=5)
    out = parse_history(hits)
    out["via"] = "retrieval"
    return out


def history_from_files() -> dict:
    """Fallback when embeddings are offline: read the same notes directly."""
    from knowledge.rag import split_passages
    passages = [p for f in sorted(config.CORPUS_DIR.glob("*.md")) for p in split_passages(f)]
    out = parse_history(passages)
    out["via"] = "notes"
    return out
```

## Retrieve, then generate: notes go into Prism's task
`agent/runner.py` (excerpt)

```python
    agent_task = task
    if pre_recall and ctx.requires_recall:
        # Retrieve before generating (RAG): the top notes go into the task, which saves the agent a whole step.
        try:
            hits = knowledge.recall(question)
            ctx.recall_called = True
            ctx.recall_sources += [h["source"] for h in hits]
            ctx.log("recall", {"question": question, "when": "before the agent started"}, True,
                    ", ".join(f"{h['source']}::{h['heading']}" for h in hits))
            notes = "\n\n".join(f"[{h['source']}]\n{h['text'][:900]}" for h in hits)
            agent_task = (f"{task}\n\nNotes retrieved for this question (from recall(); use their dates, do not guess):"
                          f"\n\n{notes}")
        except Exception:
            pass  # embeddings offline: the agent calls recall() itself, as before
```

## recall() as an agent tool
`agent/tools.py` (excerpt)

```python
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
```

## The five knowledge notes

### `knowledge/corpus/fed_cutting_cycles.md`

```markdown
# Federal Reserve cutting cycles (federal funds target)

Start = first cut of the cycle, end = last cut. Dates are FOMC decision dates
(some cuts were made between scheduled meetings).

## Cutting cycles, most recent first

- 2024-2025 cycle: started 2024-09-18 with a 50 basis point cut to
  4.75-5.00%. Further cuts on 2024-11-07 (to 4.50-4.75%) and 2024-12-18 (to
  4.25-4.50%). The Fed then held through mid-2025 and resumed cutting on
  2025-09-17 (to 4.00-4.25%) and 2025-10-29 (to 3.75-4.00%).
  <!-- TODO: confirm any decisions after October 2025 (December 2025 and all of
  2026) against federalreserve.gov; they are not recorded here. -->
- 2019-2020 cycle: three "mid-cycle adjustment" cuts on 2019-07-31,
  2019-09-18 and 2019-10-30 (2.25-2.50% down to 1.50-1.75%). Then emergency
  pandemic cuts on 2020-03-03 (50 basis points) and 2020-03-15 (100 basis
  points) to 0-0.25%.
- 2007-2008 cycle: start 2007-09-18, end 2008-12-16. Target cut from 5.25% to
  a range of 0-0.25%, the first time at the zero lower bound.
- 2001-2003 cycle: start 2001-01-03 (a cut between meetings), end 2003-06-25.
  Target cut from 6.50% to 1.00%. Eleven cuts in 2001 alone.
- 1998 cuts: 1998-09-29, 1998-10-15 (between meetings) and 1998-11-17, from
  5.50% to 4.75%, after the Russian default and LTCM.
- 1995-1996 cuts: 1995-07-06, 1995-12-19 and 1996-01-31, from 6.00% to 5.25%.
- 1989-1992 cycle: roughly mid-1989 to September 1992, from about 9.75% to
  3.00%. <!-- TODO: verify exact start date; pre-1994 targets were not
  announced. -->

## Notes

- Cuts that start "insurance" or "mid-cycle" episodes (1995, 1998, 2019) were
  not followed by recession; cuts in 2001 and 2007 were. Treat them as different
  kinds of precedent.
```

### `knowledge/corpus/fed_hiking_cycles.md`

```markdown
# Federal Reserve hiking cycles (federal funds target)

Dates are FOMC decision dates. Start = first increase of the cycle, end = last
increase. Levels are the federal funds target (a single rate before December
2008, a target range since). Use these start dates as event_dates for
event_window when a question asks about rate-hike cycles.

## The last three hiking cycles (most recent first)

- 2022-2023 cycle: start 2022-03-16, end 2023-07-26. Target range raised from
  0-0.25% to 5.25-5.50% in 11 increases, including four 75 basis point moves in
  2022 (June, July, September, November).
- 2015-2018 cycle: start 2015-12-16, end 2018-12-19. Target range raised from
  0-0.25% to 2.25-2.50% in 9 increases of 25 basis points. The cycle was slow:
  one hike in 2015, one in 2016, three in 2017, four in 2018.
- 2004-2006 cycle: start 2004-06-30, end 2006-06-29. Target raised from 1.00%
  to 5.25% in 17 consecutive increases of 25 basis points.

So "the last three rate-hike cycles" means event dates 2004-06-30, 2015-12-16
and 2022-03-16.

## Earlier hiking cycles

- 1999-2000 cycle: start 1999-06-30, end 2000-05-16. Target raised from 4.75%
  to 6.50% (the final move was 50 basis points).
- 1994-1995 cycle: start 1994-02-04, end 1995-02-01. Target raised from 3.00%
  to 6.00%, including a 75 basis point move on 1994-11-15.
- 1988-1989 cycle: roughly March 1988 to May 1989, funds rate from about 6.5%
  to about 9.75%. <!-- TODO: verify exact start and end dates; the Fed did not
  announce targets publicly before 1994, so dates for this cycle are inferred
  from the funds rate and differ between sources. -->

## Notes

- Before 1994 the FOMC did not announce its target, so cycle dates before 1994
  are reconstructions.
- FRED series for the target: DFEDTAR (single target, ends 2008-12-15),
  DFEDTARU and DFEDTARL (upper and lower bounds of the range, from 2008-12-16).
  For one continuous history use FEDFUNDS (monthly effective rate) or DFF
  (daily effective rate).
```

### `knowledge/corpus/interpretation_notes.md`

```markdown
# Notes on interpretation

## Lags between policy and the labor market

- Monetary policy acts with "long and variable lags" (Milton Friedman's
  phrase). A common rule of thumb is that the peak effect of a rate change on
  activity and unemployment arrives roughly 12 to 24 months later. Estimates
  vary widely across studies and episodes, so state the lag as a range.
- Unemployment typically keeps falling, or stays near its low, during the early
  part of a hiking cycle. Hiking cycles start when the labor market is strong.
- In past cycles unemployment has often bottomed near the end of the hiking
  cycle or shortly after, then risen, sometimes into recession (2006-2007 led
  into the 2007-2009 recession) and sometimes not (1994-1995 was a "soft
  landing").
- Use a window of at least 24 months after the first hike, and preferably 36,
  to see the labor market response. Use 12 months before the first hike for
  context.

## Is policy restrictive?

- A common approach compares the real policy rate (nominal fed funds minus
  inflation) with an estimate of the neutral real rate (r-star). Policy is
  called restrictive when the real rate is above neutral.
- Measure inflation with core PCE (PCEPILFE, 12-month percent change), or a
  measure of expected inflation. Using realized inflation is a simplification;
  say so.
- Neutral-rate estimates are model-based, uncertain, and move over time. The
  FOMC's longer-run median projection of the nominal funds rate is one public
  reference. <!-- TODO: confirm the FRED id for the longer-run projection
  (believed to be FEDTARMDLR) before citing it. -->
- Do not claim a precise neutral rate. Report the real rate and the range of
  common estimates as uncertainty.

## Comparing labor markets across episodes

- Compare levels (unemployment rate, participation, openings) and momentum
  (3-month average payroll growth, the change in unemployment over 12 months).
- JOLTS data (JTSJOL) start in December 2000 and cannot be used for episodes
  before 2001.
- The population has aged since the 2000s, which lowers overall participation.
  The prime-age employment-population ratio (LNS12300060) is cleaner for
  comparisons across decades.

## Core inflation

- Core excludes food and energy because they are volatile, not because they
  are unimportant.
- Report the 12-month percent change, and if relevant a 3-month or 6-month
  annualized rate to show momentum.
- Core CPI (CPILFESL) usually runs above core PCE (PCEPILFE), partly because
  shelter has a larger weight in CPI.

## Revisions and data vintages

- Payrolls, GDP and PCE prices are revised; the unemployment rate and CPI are
  revised little. Cite the observation date (as_of) and note that recent
  readings of revised series can change.

## Yield curve inversions

- The 10-year minus 2-year Treasury spread (T10Y2Y) is negative, or
  "inverted", when short-term yields are above long-term yields. That usually
  means markets expect the Fed to cut rates later.
- Inversions have preceded each US recession since the late 1970s. The lead
  time has varied widely, commonly from roughly six months to two years, so an
  inversion does not date a recession.
- There have been false or early signals: a brief inversion in 1998 was not
  followed by a recession. The inversion that began in mid-2022 lasted about two
  years, longer than earlier ones. <!-- TODO: check nber.org for any recession
  dated after the 2022-2024 inversion before drawing a conclusion from it. -->
- Read the spread as a historical warning sign, not a forecast. Shade NBER
  recessions (USREC) on the chart to show the precedent.

## Reading payroll growth

- The monthly change in payrolls (first difference of PAYEMS) is noisy and is
  revised in each of the next two months and again in an annual benchmark. One
  month says little; use a three-month average.
- The monthly gain needed to keep unemployment steady (the "breakeven") depends
  on population and labor-force growth, including immigration, so estimates
  differ and change over time. <!-- TODO: add a sourced breakeven range instead
  of a single number. -->
- Several consecutive months of falling payrolls have occurred mainly around
  recessions; a single negative month can come from strikes, weather or
  revisions.
```

### `knowledge/corpus/nber_recessions.md`

```markdown
# NBER recession dates (US business cycle peaks and troughs)

The NBER Business Cycle Dating Committee dates recessions by month. The
recession starts the month after the peak and ends at the trough. Below, start
= peak month, end = trough month, as NBER publishes them. For event_window use
the first day of the peak month (for example 2007-12-01).

## Recessions since 1960

- 2020 (COVID-19): peak February 2020, trough April 2020. Two months, the
  shortest on record.
- Great Recession: peak December 2007, trough June 2009. 18 months.
- 2001: peak March 2001, trough November 2001. 8 months.
- 1990-1991: peak July 1990, trough March 1991. 8 months.
- 1981-1982: peak July 1981, trough November 1982. 16 months.
- 1980: peak January 1980, trough July 1980. 6 months.
- 1973-1975: peak November 1973, trough March 1975. 16 months.
- 1969-1970: peak December 1969, trough November 1970. 11 months.
- 1960-1961: peak April 1960, trough February 1961. 10 months.

## Notes

- NBER announces dates with a long delay (often a year or more after the
  turning point), so "are we in a recession" cannot be answered from NBER dates
  in real time.
- <!-- TODO: check nber.org for any peak announced after 2020; none is recorded
  here. -->
- FRED has a recession indicator series, USREC (monthly, 1 = recession), useful
  for shading charts.
- "The labor market before the 2008 recession" usually means the months
  leading up to the December 2007 peak, for example 2006-12 through 2007-12.
```

### `knowledge/corpus/series_glossary.md`

```markdown
# FRED series glossary

For each indicator: FRED id, units, frequency, revision behavior, and when to
use it instead of a near substitute. Check units and dates with series_info
before charting; FRED is the authority if this file disagrees.

## Labor market

- UNRATE: civilian unemployment rate. Percent, monthly, seasonally adjusted,
  from 1948. Revisions are small (seasonal factors are revised each January).
  The default unemployment measure. Use UNRATE, not UNRATENSA (not seasonally
  adjusted), for comparisons across months.
- U6RATE: unemployment plus marginally attached and part-time for economic
  reasons. Percent, monthly, SA, from 1994 only, so it cannot cover episodes
  before 1994. Use UNRATE for longer comparisons.
- PAYEMS: total nonfarm payroll employment. Thousands of persons, monthly, SA,
  from 1939. Revised in the two following months and benchmarked each year, so
  recent months can move. Use for job growth (monthly change) rather than the
  rate of unemployment.
- ICSA: initial unemployment insurance claims. Number, weekly (week ending
  Saturday), SA. Earliest signal of layoffs but noisy; resample to monthly
  before comparing with monthly series.
- JTSJOL: job openings, total nonfarm (JOLTS). Level in thousands, monthly, SA,
  from December 2000 only. Cannot cover episodes before 2001.
- CIVPART: labor force participation rate. Percent, monthly, SA, from 1948.
- LNS12300060: employment-population ratio, ages 25-54. Percent, monthly, SA.
  Less affected by aging than CIVPART or the overall ratio (EMRATIO).
- SAHMREALTIME: Sahm rule recession indicator computed with real-time data.
  Percentage points, monthly. Signals at 0.50.
- NROU: CBO estimate of the noncyclical rate of unemployment. Percent,
  quarterly. Revised whenever CBO updates its projections.

## Inflation

- CPIAUCSL: CPI for all urban consumers, all items. Index 1982-1984=100,
  monthly, SA. Headline CPI. Compute inflation as the 12-month percent change.
- CPILFESL: CPI less food and energy ("core CPI"). Index 1982-1984=100,
  monthly, SA, from 1957. The usual answer to "core inflation" in news coverage.
  Not revised except for seasonal factors.
- PCEPI: PCE price index, headline. Index 2017=100, monthly, SA. Revised with
  the national accounts.
- PCEPILFE: PCE price index excluding food and energy ("core PCE"). Index
  2017=100, monthly, SA, from 1959. The Fed's 2% target is stated in terms of
  PCE inflation; prefer core PCE when the question is about the Fed's view.
  Revised with the national accounts, so recent values can change.
- Both index series must be transformed (12-month percent change) before
  being called inflation. Label the chart "Percent change from year ago".

## Policy rates and markets

- FEDFUNDS: effective federal funds rate. Percent, monthly average, from 1954.
  Not revised. Use for long monthly comparisons.
- DFF: effective federal funds rate. Percent, daily (7-day), from 1954. Use for
  the latest reading; resample to monthly for comparisons with monthly data.
- DFEDTARU and DFEDTARL: upper and lower bound of the target range. Percent,
  daily, from 2008-12-16 only.
- DFEDTAR: federal funds target (single rate). Percent, daily, 1982-09-27 to
  2008-12-15.
- DGS10 and DGS2: 10-year and 2-year Treasury constant maturity yields.
  Percent, daily. Monthly versions: GS10, GS2.
- T10Y2Y: 10-year minus 2-year Treasury spread. Percent, daily, from 1976.
  T10Y3M: 10-year minus 3-month spread, from 1982.
- DFII10: 10-year TIPS yield (real). Percent, daily, from 2003.

## Activity

- GDPC1: real GDP. Billions of chained 2017 dollars, quarterly, seasonally
  adjusted annual rate. Revised heavily (advance, second, third estimates, then
  annual and comprehensive revisions). Quarterly: it cannot be aligned to a
  monthly frequency without inventing values.
- INDPRO: industrial production index. Index 2017=100, monthly, SA.
- USREC: NBER recession indicator. 1 or 0, monthly.

<!-- TODO: FEDTARMDLR (FOMC longer-run median fed funds projection) is believed
to exist on FRED; confirm id and units with series_info before relying on it. -->
```

---

**Run it live (PowerShell, in `precedent` with `(.venv)`):**

```bash
python -m mcp_server.test_direct
```
```bash
python -m knowledge.rag "last three hiking cycles"
```
