"""Passive layer: scheduled data collection into SQLite. No model, no inference cost.

Refreshes series info and full observation history for a watchlist, so the
active layer (the agent) is served from cache. Run it from cron, or with --loop
(the docker-compose 'collector' service does this).

    python -m passive.collect                 # one pass
    python -m passive.collect --loop --every-hours 6
"""
from __future__ import annotations

import argparse
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from mcp_server.fred_client import FredClient, FredError  # noqa: E402

# The series the glossary recommends; extend as needed.
WATCHLIST = [
    "UNRATE", "U6RATE", "PAYEMS", "ICSA", "JTSJOL", "CIVPART", "LNS12300060", "SAHMREALTIME", "NROU",
    "CPIAUCSL", "CPILFESL", "PCEPI", "PCEPILFE",
    "FEDFUNDS", "DFF", "DFEDTARU", "DFEDTARL", "DGS10", "DGS2", "T10Y2Y", "T10Y3M",
    "GDPC1", "INDPRO", "USREC",
]


def watchlist() -> list[str]:
    """US series plus every series found for countries opened on the World page."""
    try:
        from world.catalog import all_series_ids
        extra = all_series_ids()
    except Exception:
        extra = []
    return list(dict.fromkeys(WATCHLIST + extra))


def collect_once(client: FredClient, series: list[str]) -> dict:
    done, failed = 0, {}
    for sid in series:
        try:
            client.get("series", {"series_id": sid}, force_refresh=True)
            client.observations(sid, force_refresh=True)
            done += 1
        except FredError as e:
            failed[sid] = str(e)
    return {"refreshed": done, "failed": failed}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--loop", action="store_true")
    ap.add_argument("--every-hours", type=float, default=6.0)
    a = ap.parse_args()
    client = FredClient()
    while True:
        t = time.time()
        print(time.strftime("%Y-%m-%d %H:%M:%S"), collect_once(client, watchlist()), f"{time.time() - t:.0f}s", flush=True)
        if not a.loop:
            break
        time.sleep(a.every_hours * 3600)


if __name__ == "__main__":
    main()
