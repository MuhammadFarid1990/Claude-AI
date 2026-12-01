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

