"""Quantitative analyses behind the Analysis pages. Pure pandas/numpy, no I/O.

1. precedent_finder: the past months whose economy looked most like today, and
   what happened next (nearest neighbours on standardised indicators).
2. cycle_paths / cycle_stats: episodes aligned on t=0 with the average path,
   the spread across episodes, and per-episode statistics.
3. sahm_rule, inversion_spells, real_rate, payroll_momentum: standard
   recession signals with their historical track record.
4. lead_lag: cross-correlation of two series' 12-month changes over a range
   of leads, with the peak lead.
Every result keeps the dates it was computed from, so the UI can cite them.
"""
from __future__ import annotations

from dataclasses import dataclass, field

import numpy as np
import pandas as pd


def monthly(s: pd.Series, how: str = "mean") -> pd.Series:
    """Month-start series (daily/weekly data averaged, monthly data re-labelled)."""
    s = s.dropna()
    if s.empty:
        return s
    out = getattr(s.resample("MS"), how)()
    return out.dropna()


def yoy(s: pd.Series) -> pd.Series:
    return (s / s.shift(12) - 1).mul(100).dropna()


# ---------------- 1. precedent finder ----------------
@dataclass
class Analog:
    date: pd.Timestamp
    distance: float
    similarity: float            # 0..1, 1 = identical to today
    state: dict                  # indicator values then
    outcomes: dict               # {horizon: {name: change}}
    recession_within: dict       # {horizon: bool}


@dataclass
class PrecedentResult:
    today: pd.Timestamp
    today_state: dict
    analogs: list[Analog] = field(default_factory=list)
    summary: dict = field(default_factory=dict)   # {horizon: {name: (min, median, max)}}
    recession_share: dict = field(default_factory=dict)  # {horizon: share of analogs with a recession}
    features: list[str] = field(default_factory=list)
    sample: tuple = ()           # (first, last) month searched


def precedent_finder(features: dict[str, pd.Series], outcomes: dict[str, pd.Series], usrec: pd.Series | None = None,
                     k: int = 5, horizons=(6, 12, 24), exclude_recent: int = 24, min_gap: int = 18) -> PrecedentResult:
    """features/outcomes: monthly series. Standardises each feature over its full history, finds the k months
    closest to the latest month (Euclidean distance), at least `exclude_recent` months before today, at least
    `min_gap` months apart, and with all outcomes known `max(horizons)` months later."""
    X = pd.concat(features, axis=1).dropna()
    if X.empty:
        raise ValueError("No months where all indicators are available.")
    Z = (X - X.mean()) / X.std(ddof=0)
    today = Z.index[-1]
    dist = np.sqrt(((Z - Z.iloc[-1]) ** 2).sum(axis=1))
    H = max(horizons)
    O = pd.concat(outcomes, axis=1)
    cutoff = today - pd.DateOffset(months=exclude_recent)
    last_ok = O.dropna().index.max() - pd.DateOffset(months=H)
    cand = dist[(dist.index <= cutoff) & (dist.index <= last_ok)].sort_values()
    chosen: list[pd.Timestamp] = []
    for d in cand.index:
        if all(abs((d.year - c.year) * 12 + d.month - c.month) >= min_gap for c in chosen):
            chosen.append(d)
        if len(chosen) == k:
            break
    scale = float(dist.quantile(0.95)) or 1.0
    res = PrecedentResult(today=today, today_state={c: float(X.loc[today, c]) for c in X.columns},
                          features=list(X.columns), sample=(X.index.min(), cutoff))
    for d in chosen:
        outs, rec = {}, {}
        for h in horizons:
            later = d + pd.DateOffset(months=h)
            outs[h] = {n: float(O.loc[later, n] - O.loc[d, n]) if later in O.index and d in O.index else np.nan
                       for n in O.columns}
            if usrec is not None:
                win = usrec[(usrec.index > d) & (usrec.index <= later)]
                rec[h] = bool((win > 0).any())
        res.analogs.append(Analog(d, float(dist[d]), max(0.0, 1 - float(dist[d]) / scale),
                                  {c: float(X.loc[d, c]) for c in X.columns}, outs, rec))
    for h in horizons:
        res.summary[h] = {}
        for n in O.columns:
            vals = [a.outcomes[h][n] for a in res.analogs if not np.isnan(a.outcomes[h][n])]
            if vals:
                res.summary[h][n] = (float(np.min(vals)), float(np.median(vals)), float(np.max(vals)))
        if usrec is not None and res.analogs:
            res.recession_share[h] = sum(a.recession_within[h] for a in res.analogs) / len(res.analogs)
    return res


# ---------------- 2. cycle comparison ----------------
def cycle_paths(s: pd.Series, events: list[str], before: int = 12, after: int = 36) -> pd.DataFrame:
    """Columns = events, index = t (months from the event month), values from the monthly series."""
    m = monthly(s)
    cols = {}
    for e in events:
        t0 = pd.Timestamp(e).to_period("M").to_timestamp()
        idx = [t0 + pd.DateOffset(months=t) for t in range(-before, after + 1)]
        cols[str(pd.Timestamp(e).date())] = pd.Series([m.get(d, np.nan) for d in idx], index=range(-before, after + 1))
    df = pd.DataFrame(cols)
    df.index.name = "t"
    return df


def cycle_stats(df: pd.DataFrame, latest_event: str | None = None) -> pd.DataFrame:
    """Per-episode statistics; the episode still in progress (latest) is marked."""
    rows = []
    for col in df.columns:
        p = df[col].dropna()
        if 0 not in p.index:
            continue
        v0 = p.loc[0]
        after = p[p.index >= 0]
        row = {"episode": col, "at t=0": v0,
               "low after t=0": after.min(), "months to low": int(after.idxmin()),
               "high after t=0": after.max(), "months to high": int(after.idxmax())}
        for h in (12, 24, 36):
            row[f"change by +{h}"] = (p.loc[h] - v0) if h in p.index else np.nan
        row["months observed"] = int(after.index.max())
        row["in progress"] = (col == latest_event) or after.index.max() < df.index.max()
        rows.append(row)
    return pd.DataFrame(rows).set_index("episode")


def average_path(df: pd.DataFrame, exclude: list[str] = ()) -> pd.DataFrame:
    cols = [c for c in df.columns if c not in exclude]
    sub = df[cols]
    return pd.DataFrame({"mean": sub.mean(axis=1), "low": sub.min(axis=1), "high": sub.max(axis=1),
                         "n": sub.notna().sum(axis=1)})


# ---------------- 3. recession signals ----------------
def sahm_rule(unrate: pd.Series) -> pd.Series:
    """Sahm rule: 3-month average unemployment minus the minimum 3-month average over the prior 12 months.
    The signal is on at 0.50 percentage points or more."""
    u3 = monthly(unrate).rolling(3).mean()
    prior_min = u3.shift(1).rolling(12).min()
    return (u3 - prior_min).dropna()


def first_crossings(s: pd.Series, threshold: float, below: bool = False, cooldown: int = 12) -> list[pd.Timestamp]:
    """Months where a series crosses the threshold (from off to on), ignoring re-crossings within `cooldown` months."""
    on = (s <= threshold) if below else (s >= threshold)
    out, prev_on, last = [], False, None
    for d, v in on.items():
        if v and not prev_on and (last is None or (d.year - last.year) * 12 + d.month - last.month > cooldown):
            out.append(d)
            last = d
        prev_on = bool(v)
    return out


def recessions_from_usrec(usrec: pd.Series) -> list[tuple[pd.Timestamp, pd.Timestamp]]:
    """(first recession month, last recession month) from FRED's USREC (1 = recession)."""
    s = usrec.dropna().astype(int)
    out, start, prev = [], None, None
    for d, v in s.items():
        if v == 1 and start is None:
            start = d
        if v == 0 and start is not None:
            out.append((start, prev))
            start = None
        prev = d
    if start is not None:
        out.append((start, prev))
    return out


def track_record(signal_dates: list[pd.Timestamp], recessions: list[tuple], window_before: int = 24,
                 window_after: int = 12) -> list[dict]:
    """For each signal: the next recession start and the lead in months, or 'no recession followed'."""
    rows = []
    for d in signal_dates:
        nxt = [r for r in recessions if d - pd.DateOffset(months=window_after) <= r[0] <= d + pd.DateOffset(months=window_before)]
        if nxt:
            r0 = nxt[0][0]
            lead = (r0.year - d.year) * 12 + r0.month - d.month
            rows.append({"signal": d, "recession start": r0, "lead (months)": lead})
        else:
            rows.append({"signal": d, "recession start": None, "lead (months)": None})
    return rows


def inversion_spells(spread: pd.Series) -> list[dict]:
    """Spells where the monthly-average spread was below zero: start, end, months, deepest value."""
    m = monthly(spread)
    out, start = [], None
    for d, v in m.items():
        if v < 0 and start is None:
            start = d
        if v >= 0 and start is not None:
            seg = m[(m.index >= start) & (m.index < d)]
            out.append({"start": start, "end": seg.index[-1], "months": len(seg), "deepest": float(seg.min())})
            start = None
    if start is not None:
        seg = m[m.index >= start]
        out.append({"start": start, "end": seg.index[-1], "months": len(seg), "deepest": float(seg.min()),
                    "ongoing": True})
    return out


def real_rate(policy: pd.Series, price_index: pd.Series) -> pd.Series:
    """Policy rate minus 12-month inflation of a price index (monthly)."""
    return (monthly(policy) - yoy(monthly(price_index))).dropna()


def payroll_momentum(payems: pd.Series) -> pd.DataFrame:
    ch = monthly(payems).diff()
    return pd.DataFrame({"3m avg": ch.rolling(3).mean(), "12m avg": ch.rolling(12).mean()}).dropna()


def percentile_of_latest(s: pd.Series) -> float:
    s = s.dropna()
    return float((s < s.iloc[-1]).mean())


# ---------------- 4. lead-lag ----------------
@dataclass
class LeadLag:
    lags: list[int]
    corr: list[float]
    best_lag: int
    best_corr: float
    n_obs: int
    sample: tuple


def lead_lag(leader: pd.Series, follower: pd.Series, max_lag: int = 36, transform: str = "change12") -> LeadLag:
    """Correlation between the leader at month t and the follower at t+lag, for lag = 0..max_lag.
    transform: 'change12' (12-month change), 'yoy' (12-month % change) or 'level'."""
    def tf(s):
        m = monthly(s)
        return {"change12": m.diff(12), "yoy": yoy(m), "level": m}[transform].dropna()
    a, b = tf(leader), tf(follower)
    lags, corr = [], []
    for lag in range(0, max_lag + 1):
        j = pd.concat([a, b.shift(-lag)], axis=1).dropna()
        if len(j) > 24:
            lags.append(lag)
            corr.append(float(j.iloc[:, 0].corr(j.iloc[:, 1])))
    if not corr:
        raise ValueError("Not enough overlapping data.")
    i = int(np.nanargmax(np.abs(corr)))
    j = pd.concat([a, b], axis=1).dropna()
    return LeadLag(lags, corr, lags[i], corr[i], len(j), (j.index.min(), j.index.max()))
