"""Which FRED series describe each country, found through ContextFabric (MCP).

FRED republishes international data (OECD Main Economic Indicators, World Bank,
IMF) under regular ids per country. For each indicator we try those ids first,
then a FRED search filtered to titles that name the country. What we find,
including "not available", is stored in SQLite so a country is looked up once
(re-checked after CATALOG_TTL_S). Series that stopped updating are flagged.
"""
from __future__ import annotations

import csv
import json
import re
import sqlite3
import time
from dataclasses import dataclass, field
from pathlib import Path

import pandas as pd

import config

HERE = Path(__file__).resolve().parent
CATALOG_TTL_S = 30 * 24 * 3600
# Days without a new observation before a series counts as stale (probably discontinued), by frequency.
STALE_AFTER_DAYS = {"D": 120, "W": 120, "M": 550, "Q": 730, "S": 1000, "A": 1100}

# key, label, icon, kind, candidate ids ({iso2}/{iso3}), FRED search phrases, transform
INDICATORS = [
    {"key": "unemp", "label": "Unemployment rate", "icon": "👥", "unit": "%", "up_is": "bad",
     "templates": ["LRHUTTTT{iso2}M156S", "LRUNTTTT{iso2}M156S", "LRHUTTTT{iso2}Q156S", "LRUNTTTT{iso2}Q156S",
                   "LRHUTTTT{iso2}A156S", "LRUNTTTT{iso2}A156S"],
     "search": ["unemployment rate"], "transform": None},
    {"key": "growth", "label": "Real GDP growth", "icon": "📈", "unit": "%", "up_is": "good",
     "templates": ["NYGDPMKTPKDZG{iso3}"],
     "search": ["real GDP growth", "GDP growth"], "transform": None,
     "fallback_levels": ["NGDPRSAXDC{iso2}Q", "CLVMNACSCAB1GQ{iso2}"]},
    {"key": "infl", "label": "Inflation (CPI)", "icon": "🔥", "unit": "%", "up_is": "bad",
     "templates": ["CPALTT01{iso3}M659N", "CPALTT01{iso3}Q659N", "FPCPITOTLZG{iso3}"],
     "search": ["inflation consumer prices", "consumer price index growth"], "transform": None,
     "fallback_levels": ["CPALTT01{iso3}M661N", "{iso3}CPIALLMINMEI"]},
    {"key": "core", "label": "Core inflation", "icon": "🧊", "unit": "%", "up_is": "bad",
     "templates": ["CPGRLE01{iso3}M659N", "CPGRLE01{iso3}Q659N"], "search": [], "transform": None},
    {"key": "short", "label": "Short-term interest rate", "icon": "🏛️", "unit": "%", "up_is": "neutral",
     "templates": ["IR3TIB01{iso3}M156N", "IRSTCI01{iso3}M156N", "INTDSR{iso3}M193N"],
     "search": ["3-month interbank rate", "interest rates short-term", "central bank policy rate"],
     "transform": None},
    {"key": "long", "label": "10-year government bond yield", "icon": "📜", "unit": "%", "up_is": "neutral",
     "templates": ["IRLTLT01{iso3}M156N"], "search": ["long-term government bond yields 10-year"],
     "transform": None},
]
BY_KEY = {i["key"]: i for i in INDICATORS}
RATE_UNITS = ("percent", "growth rate", "percent change")


@dataclass
class Country:
    numeric: str
    iso2: str
    iso3: str
    name: str
    variants: list[str]
    on_map: bool


def countries() -> dict[str, Country]:
    out = {}
    with open(HERE / "countries.csv", newline="", encoding="utf-8") as f:
        for r in csv.DictReader(f):
            out[r["iso3"]] = Country(r["numeric"], r["iso2"], r["iso3"], r["name"], r["variants"].split("|"),
                                     r["on_map"] == "1")
    return out


def flag(iso2: str) -> str:
    return "".join(chr(0x1F1E6 + ord(c) - ord("A")) for c in iso2.upper()) if len(iso2) == 2 else "🌐"


# ---------------- catalog storage ----------------
def _conn():
    c = sqlite3.connect(config.DB_PATH, timeout=30, check_same_thread=False)
    c.execute("""CREATE TABLE IF NOT EXISTS world_catalog (
        iso3 TEXT, key TEXT, series_id TEXT, title TEXT, units TEXT, frequency TEXT, observation_end TEXT,
        how TEXT, transform TEXT, checked_at REAL, PRIMARY KEY (iso3, key))""")
    return c


def stored(iso3: str) -> dict[str, dict]:
    with _conn() as c:
        rows = c.execute("SELECT key, series_id, title, units, frequency, observation_end, how, transform, checked_at "
                         "FROM world_catalog WHERE iso3=?", (iso3,)).fetchall()
    return {r[0]: {"series_id": r[1], "title": r[2], "units": r[3], "frequency": r[4], "observation_end": r[5],
                   "how": r[6], "transform": r[7], "checked_at": r[8]} for r in rows}


def coverage() -> dict[str, int]:
    """iso3 -> number of the main indicators found (0..5); countries never looked up are absent."""
    keys = ("unemp", "growth", "infl", "short", "long")
    with _conn() as c:
        rows = c.execute("SELECT iso3, SUM(CASE WHEN series_id != '' THEN 1 ELSE 0 END) FROM world_catalog "
                         f"WHERE key IN ({','.join('?' * len(keys))}) GROUP BY iso3", keys).fetchall()
    return {r[0]: int(r[1]) for r in rows}


def all_series_ids() -> list[str]:
    with _conn() as c:
        return [r[0] for r in c.execute("SELECT DISTINCT series_id FROM world_catalog WHERE series_id != ''")]


def _save(iso3, key, info: dict | None, how: str, transform: str | None):
    info = info or {}
    with _conn() as c:
        c.execute("INSERT OR REPLACE INTO world_catalog VALUES (?,?,?,?,?,?,?,?,?,?)",
                  (iso3, key, info.get("series_id", ""), info.get("title", ""), info.get("units", ""),
                   info.get("frequency", ""), info.get("observation_end", ""), how, transform or "", time.time()))


# ---------------- lookup through ContextFabric ----------------
def _names_country(title: str, country: Country) -> bool:
    t = title.lower()
    return any(re.search(rf"\b(for|in|of)\s+(the\s+)?{re.escape(v.lower())}\b", t) for v in country.variants)


def _fresh(info: dict) -> bool:
    try:
        limit = STALE_AFTER_DAYS.get((info.get("frequency") or "M")[0].upper(), 550)
        return (pd.Timestamp.now() - pd.Timestamp(info["observation_end"])).days < limit
    except Exception:
        return False


def _try_ids(ids: list[str], country: Country, call) -> dict | None:
    best = None
    for sid in ids:
        try:
            info = call("series_info", series_id=sid)
        except Exception:
            continue
        if not _names_country(info.get("title", ""), country):
            continue
        if _fresh(info):
            return info
        best = best or info
    return best


def _search(phrases: list[str], country: Country, call, rate_like: bool) -> dict | None:
    cands = []
    for ph in phrases:
        for v in country.variants[:2]:
            try:
                res = call("search_series", query=f"{ph} {v}", limit=10).get("results", [])
            except Exception:
                continue
            for r in res:
                if not _names_country(r.get("title", ""), country):
                    continue
                if rate_like and not any(u in (r.get("units") or "").lower() for u in RATE_UNITS):
                    continue
                cands.append(r)
        if cands:
            break
    if not cands:
        return None
    # most recent data first, then finer frequency (FRED's popularity order breaks ties)
    rank = {"D": 0, "W": 1, "M": 2, "Q": 3, "S": 4, "A": 5}
    cands.sort(key=lambda r: (-(pd.Timestamp(r.get("observation_end") or "1900-01-01").value),
                              rank.get((r.get("frequency") or "A")[0], 6)))
    top = cands[0]
    return {"series_id": top["id"], "title": top["title"], "units": top["units"], "frequency": top["frequency"],
            "observation_end": top["observation_end"]}


def resolve(country: Country, mcp_env: dict | None = None, force: bool = False, progress=None) -> dict[str, dict]:
    """Find (or recall) the series for each indicator of one country."""
    from agent import mcp_conn
    have = stored(country.iso3)
    if not force and have and all(k in have and time.time() - have[k]["checked_at"] < CATALOG_TTL_S
                                  for k in BY_KEY):
        return have

    def call(name, **kw):
        return mcp_conn.call(name, mcp_env, **kw)

    for ind in INDICATORS:
        if progress:
            progress(ind["label"])
        ids = [t.format(iso2=country.iso2, iso3=country.iso3) for t in ind["templates"]]
        info, how, transform = _try_ids(ids, country, call), "standard FRED id", None
        if info is None and ind.get("search"):
            info, how = _search(ind["search"], country, call, rate_like=True), "FRED search"
        if info is None and ind.get("fallback_levels"):
            lv = [t.format(iso2=country.iso2, iso3=country.iso3) for t in ind["fallback_levels"]]
            info, how, transform = _try_ids(lv, country, call), "computed from levels (12-month change)", "yoy"
        _save(country.iso3, ind["key"], info, how if info else "not available on FRED", transform if info else None)
    return stored(country.iso3)


# ---------------- data ----------------
@dataclass
class CountryData:
    country: Country
    catalog: dict[str, dict] = field(default_factory=dict)
    series: dict[str, pd.Series] = field(default_factory=dict)
    errors: dict[str, str] = field(default_factory=dict)


def _yoy(s: pd.Series, freq: str) -> pd.Series:
    n = {"M": 12, "Q": 4, "W": 52, "A": 1, "S": 2}.get((freq or "M")[0].upper(), 12)
    return (s / s.shift(n) - 1).mul(100).dropna()


def load(country: Country, mcp_env: dict | None = None, progress=None) -> CountryData:
    """Resolve the country's series and pull their observations through ContextFabric."""
    from agent import mcp_conn
    from mcp_server.store import HandleStore
    out = CountryData(country, resolve(country, mcp_env, progress=progress))
    store = HandleStore()
    for key, info in out.catalog.items():
        if not info["series_id"]:
            continue
        try:
            if progress:
                progress(f"{BY_KEY[key]['label']} data")
            summ = mcp_conn.call("get_observations", mcp_env, series_id=info["series_id"], start="", end="")
            df, _ = store.get(summ["handle"])
            s = df.iloc[:, 0].dropna()
            if info["transform"] == "yoy":
                s = _yoy(s, info["frequency"])
            out.series[key] = s
        except Exception as e:
            out.errors[key] = str(e)[:200]
    return out


def refresh(country: Country) -> dict:
    """Network: fetch this country's series again from FRED (the passive collector's client)."""
    from mcp_server.fred_client import FredClient, FredError
    from passive.collect import collect_once
    ids = [i["series_id"] for i in stored(country.iso3).values() if i["series_id"]]
    try:
        return collect_once(FredClient(), ids)
    except FredError as e:
        return {"refreshed": 0, "failed": {"all": str(e)}}


def stale(info: dict) -> bool:
    return bool(info.get("series_id")) and not _fresh(info)


def as_json(d: dict) -> str:
    return json.dumps(d, default=str)
