"""Direct test of the MCP layer, before any agent code.

    python -m mcp_server.test_direct            # real FRED (needs FRED_API_KEY in .env)
    python -m mcp_server.test_direct --offline  # synthetic data, no key, no network
    python -m mcp_server.test_direct --via-mcp  # same calls, but over the MCP stdio protocol

Prints every tool's summary, then the event_window frame for unemployment
across the last three Fed hiking cycles. The frame is printed here for a human;
tools never hand rows to the model.
"""
from __future__ import annotations

import argparse
import json
import os
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import pandas as pd  # noqa: E402

# Start dates of the last three hiking cycles (first hike), per knowledge/corpus/fed_cycles.md.
HIKE_STARTS = ["2004-06-30", "2015-12-16", "2022-03-16"]


def show(title, obj):
    print(f"\n=== {title} ===")
    print(json.dumps(obj, indent=2, default=str))


def run_direct(offline: bool):
    from mcp_server.fred_client import FredClient, cache_stats
    from mcp_server.service import FredTools
    from mcp_server.store import HandleStore

    transport = None
    if offline:
        from tests.fake_fred import fake_transport
        transport = fake_transport
        os.environ.setdefault("FRED_API_KEY", "offline-test-not-a-key")
        print("OFFLINE MODE: synthetic data, not real FRED values.")
    client = FredClient(transport=transport)
    tools = FredTools(client, HandleStore())
    t_start = time.time()

    show("search_series('unemployment rate', 5)", tools.search_series("unemployment rate", 5))
    show("series_info('UNRATE')", tools.series_info("UNRATE"))
    show("get_observations('UNRATE', '2000-01-01', '2010-12-01')",
         tools.get_observations("UNRATE", "2000-01-01", "2010-12-01"))
    show("align_series(['UNRATE','FEDFUNDS'], 'M', 'mean')", tools.align_series(["UNRATE", "FEDFUNDS"], "M", "mean"))
    try:
        tools.align_series(["UNRATE", "GDPC1"], "M", "mean")
        print("\n!!! expected a frequency-mismatch error")
    except ValueError as e:
        print(f"\n=== align_series(['UNRATE','GDPC1'], 'M') raises as intended ===\n{e}")

    ew = tools.event_window("UNRATE", HIKE_STARTS, 12, 36, False)
    show("event_window('UNRATE', last three hike starts, 12, 36)", ew)
    df, _ = tools.store.get(ew["handle"])
    pd.set_option("display.width", 120)
    print(f"\nFrame under handle {ew['handle']} (every 6th month shown; t = months since first hike):")
    print(df.loc[df.index % 6 == 0].to_string())
    print("\nFRED calls this run:", cache_stats(client.conn, t_start))


def run_via_mcp(offline: bool):
    from mcp import StdioServerParameters
    from smolagents import MCPClient

    env = dict(os.environ)
    if offline:
        env["PRECEDENT_FAKE_FRED"] = "1"
    params = StdioServerParameters(command=sys.executable, args=["-m", "mcp_server.server"],
                                   cwd=str(Path(__file__).resolve().parent.parent), env=env)
    with MCPClient(params, structured_output=False) as tools:
        t = {x.name: x for x in tools}
        print("MCP tools:", sorted(t))
        show("search_series via MCP", json.loads(t["search_series"](query="unemployment rate", limit=3)))
        ew = json.loads(t["event_window"](series_id="UNRATE", event_dates=HIKE_STARTS, months_before=12,
                                          months_after=36, index_to_zero=False))
        show("event_window via MCP", ew)
        print("\nmismatch via MCP:", t["align_series"](series_ids=["UNRATE", "GDPC1"], target_frequency="M", how="mean"))


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--offline", action="store_true")
    ap.add_argument("--via-mcp", action="store_true")
    a = ap.parse_args()
    (run_via_mcp if a.via_mcp else run_direct)(a.offline)
