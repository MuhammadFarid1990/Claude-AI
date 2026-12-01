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
