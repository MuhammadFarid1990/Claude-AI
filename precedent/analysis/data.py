"""Series for the Analysis pages: the local FRED snapshot first, ContextFabric (MCP) for anything missing."""
from __future__ import annotations

import json
import sqlite3

import pandas as pd

import config
from mcp_server.analysis import observations_to_series

ANALYSIS_SERIES = {
    "UNRATE": "Unemployment rate", "PAYEMS": "Nonfarm payrolls", "PCEPILFE": "Core PCE price index",
    "CPILFESL": "Core CPI", "FEDFUNDS": "Fed funds rate", "T10Y2Y": "10y–2y Treasury spread",
    "USREC": "NBER recession indicator",
}


def _local(sid: str) -> tuple[pd.Series, dict] | None:
    try:
        with sqlite3.connect(config.DB_PATH, timeout=10) as c:
            obs = c.execute("SELECT body FROM fred_cache WHERE signature=?",
                            (f"series/observations?series_id={sid}",)).fetchone()
            meta = c.execute("SELECT body FROM fred_cache WHERE signature=?", (f"series?series_id={sid}",)).fetchone()
    except sqlite3.Error:
        return None
    if not obs or not meta:
        return None
    return (observations_to_series(json.loads(obs[0]).get("observations", []), sid),
            (json.loads(meta[0]).get("seriess") or [{}])[0])


def load(sids=tuple(ANALYSIS_SERIES), mcp_env: dict | None = None) -> tuple[dict[str, pd.Series], dict[str, dict], list[str]]:
    """{sid: series}, {sid: FRED metadata}, [problems]. Missing series are pulled once through ContextFabric."""
    from agent import mcp_conn
    series, meta, problems = {}, {}, []
    for sid in sids:
        hit = _local(sid)
        if hit is None:
            try:
                mcp_conn.call("get_observations", mcp_env, series_id=sid, start="", end="")
                mcp_conn.call("series_info", mcp_env, series_id=sid)
                hit = _local(sid)
            except Exception as e:
                problems.append(f"{sid}: {str(e)[:120]}")
        if hit is not None and not hit[0].empty:
            series[sid], meta[sid] = hit
    return series, meta, problems


def version() -> float:
    try:
        with sqlite3.connect(config.DB_PATH, timeout=5) as c:
            return c.execute("SELECT MAX(fetched_at) FROM fred_cache").fetchone()[0] or 0.0
    except sqlite3.Error:
        return 0.0
