"""Offline stand-in for the FRED HTTP API. SYNTHETIC DATA, for tests only.

The values are generated (deterministic noise), not real economic data. They
exist so the plumbing (cache, handles, alignment, event windows, verification)
can be tested without a key or network.
"""
from __future__ import annotations

import json
import os
import urllib.parse

import numpy as np
import pandas as pd

SERIES = {
    # id: (title, units, units_short, frequency, freq_short, sa, start, end, level, scale)
    "UNRATE": ("Unemployment Rate", "Percent", "%", "Monthly", "M", "SA", "1948-01-01", "2026-10-01", 5.5, 0.15),
    "PAYEMS": ("All Employees, Total Nonfarm", "Thousands of Persons", "Thous. of Persons", "Monthly", "M", "SA",
               "1939-01-01", "2026-10-01", 100000, 150),
    "FEDFUNDS": ("Federal Funds Effective Rate", "Percent", "%", "Monthly", "M", "NSA", "1954-07-01",
                 "2026-10-01", 3.0, 0.2),
    "DFF": ("Federal Funds Effective Rate", "Percent", "%", "Daily, 7-Day", "D", "NSA", "2015-01-01",
            "2026-11-20", 3.0, 0.02),
    "CPILFESL": ("Consumer Price Index for All Urban Consumers: All Items Less Food and Energy in U.S. City Average",
                 "Index 1982-1984=100", "Index 1982-1984=100", "Monthly", "M", "SA", "1957-01-01",
                 "2026-10-01", 250.0, 0.4),
    "PCEPILFE": ("Personal Consumption Expenditures Excluding Food and Energy (Chain-Type Price Index)",
                 "Index 2017=100", "Index 2017=100", "Monthly", "M", "SA", "1959-01-01", "2026-09-01", 110.0, 0.2),
    "GDPC1": ("Real Gross Domestic Product", "Billions of Chained 2017 Dollars", "Bil. of Chn. 2017 $",
              "Quarterly", "Q", "SAAR", "1947-01-01", "2026-07-01", 20000.0, 100),
    "JTSJOL": ("Job Openings: Total Nonfarm", "Level in Thousands", "Level in Thous.", "Monthly", "M", "SA",
               "2000-12-01", "2026-09-01", 7000.0, 150),
    "T10Y2Y": ("10-Year Treasury Constant Maturity Minus 2-Year Treasury Constant Maturity", "Percent", "%",
               "Daily", "D", "NSA", "1990-01-02", "2026-11-27", 0.6, 0.03),
    # A second country (Japan), with OECD / World Bank style ids and titles
    "LRHUTTTTJPM156S": ("Infra-Annual Labor Statistics: Monthly Unemployment Rate Total: 15 Years or over for Japan",
                        "Percent", "%", "Monthly", "M", "SA", "1955-01-01", "2026-09-01", 3.0, 0.08),
    "CPALTT01JPNM659N": ("Consumer Price Indices (CPIs, HICPs), COICOP 1999: Consumer Price Index: Total for Japan",
                         "Growth rate same period previous year", "Growth rate", "Monthly", "M", "NSA",
                         "1960-01-01", "2026-09-01", 1.5, 0.15),
    "IR3TIB01JPNM156N": ("Interest Rates: 3-Month or 90-Day Rates and Yields: Interbank Rates: Total for Japan",
                         "Percent", "%", "Monthly", "M", "NSA", "1979-01-01", "2026-09-01", 0.5, 0.03),
    "IRLTLT01JPNM156N": ("Interest Rates: Long-Term Government Bond Yields: 10-Year: Main (Including Benchmark) for Japan",
                         "Percent", "%", "Monthly", "M", "NSA", "1989-01-01", "2026-09-01", 1.0, 0.05),
    "NYGDPMKTPKDZGJPN": ("Real GDP growth for Japan", "Percent", "%", "Annual", "A", "NSA", "1961-01-01",
                         "2025-01-01", 1.0, 0.8),
    "IR3TIB01DEUM156N": ("Interest Rates: 3-Month or 90-Day Rates and Yields: Interbank Rates: Total for Germany",
                         "Percent", "%", "Monthly", "M", "NSA", "1960-01-01", "2018-06-01", 2.0, 0.05),
    "USREC": ("NBER based Recession Indicators for the United States from the Period following the Peak through the Trough",
              "+1 or 0", "+1 or 0", "Monthly", "M", "NSA", "1854-12-01", "2026-10-01", 0, 0),
    "UNRATE_SHORT": ("Unemployment Rate (short synthetic history)", "Percent", "%", "Monthly", "M", "SA",
                     "2010-01-01", "2026-10-01", 5.0, 0.1),
}

FREQ_RULE = {"M": "MS", "Q": "QS", "D": "D", "A": "YS"}


NBER = [("1960-05", "1961-02"), ("1970-01", "1970-11"), ("1973-12", "1975-03"), ("1980-02", "1980-07"),
        ("1981-08", "1982-11"), ("1990-08", "1991-03"), ("2001-04", "2001-11"), ("2008-01", "2009-06"),
        ("2020-03", "2020-04")]


def series_values(sid: str) -> pd.Series:
    _, _, _, _, f, _, start, end, level, scale = SERIES[sid]
    idx = pd.date_range(start, end, freq=FREQ_RULE[f])
    if sid == "USREC":
        s = pd.Series(0.0, index=idx)
        for a, b in NBER:
            s[(idx >= a) & (idx <= b + "-28")] = 1.0
        return s
    rng = np.random.default_rng(sum(map(ord, sid)))
    walk = np.cumsum(rng.normal(0, scale, len(idx)))
    walk -= np.linspace(0, walk[-1], len(idx))  # keep it bounded
    vals = np.round(level + walk, 1 if level < 1000 else 0)
    return pd.Series(vals, index=idx)


def _meta(sid):
    t, u, us, fr, fs, sa, start, end, *_ = SERIES[sid]
    return {"id": sid, "title": t, "units": u, "units_short": us, "frequency": fr, "frequency_short": fs,
            "seasonal_adjustment": "Seasonally Adjusted" if sa.startswith("SA") else "Not Seasonally Adjusted",
            "seasonal_adjustment_short": sa, "observation_start": start, "observation_end": end,
            "last_updated": "2026-11-07 07:46:02-06", "popularity": 90}


CALLS: list[str] = []
FAIL_429_TIMES = {"n": 0}


def fake_transport(url: str):
    CALLS.append(url)
    if FAIL_429_TIMES["n"] > 0:
        FAIL_429_TIMES["n"] -= 1
        return 429, '{"error_code":429,"error_message":"Too Many Requests"}', {}
    parsed = urllib.parse.urlparse(url)
    q = dict(urllib.parse.parse_qsl(parsed.query))
    ep = parsed.path.split("/fred/", 1)[1]
    if ep == "series/search":
        words = q["search_text"].lower().split()
        hits = [_meta(s) for s in SERIES if s != "UNRATE_SHORT" or "short" in words]
        hits = [m for m in hits if all(w in (m["title"] + " " + m["id"]).lower() for w in words)]
        return 200, json.dumps({"seriess": hits[: int(q.get("limit", 10))]}), {}
    sid = q.get("series_id", "")
    if sid not in SERIES:
        return 400, json.dumps({"error_code": 400, "error_message": "Bad Request.  The series does not exist."}), {}
    if ep == "series":
        return 200, json.dumps({"seriess": [_meta(sid)]}), {}
    if ep == "series/observations":
        s = series_values(sid)
        obs = [{"date": str(d.date()), "value": f"{v}"} for d, v in s.items()]
        obs[5]["value"] = "."  # FRED's missing-value marker
        extra = os.getenv("PRECEDENT_FAKE_FRED_EXTRA")  # simulate a new release: {"UNRATE": [["2026-11-01", 6.3]]}
        if extra and os.path.exists(extra):
            for d, v in json.load(open(extra)).get(sid, []):
                obs.append({"date": d, "value": f"{v}"})
        return 200, json.dumps({"observations": obs}), {}
    return 404, "{}", {}
