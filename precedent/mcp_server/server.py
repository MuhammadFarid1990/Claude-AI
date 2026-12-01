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
