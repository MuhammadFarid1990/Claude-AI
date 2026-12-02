"""Verification pass, run after the agent answers and before the answer is shown.

Deterministic code, not another LLM call. It checks:
  1. units: each chart y-axis label matches the units series_info reports for a
     series used (or 'index' for indexed event windows, or a declared transform);
  2. coverage: the data behind every handle used covers the requested window;
  3. numbers: every number in the text carries a citation [SERIES, units, as of
     DATE] (or a change citation), and the cited value is recomputed from the
     series' observations, fetched again through the MCP tools (a cache hit);
  4. format: the answer is under 200 words, citations excluded.

The verifier gets its data through the same MCP tools as the agent, so it never
calls FRED directly either.
"""
from __future__ import annotations

import json
import re
from dataclasses import asdict, dataclass, field
from pathlib import Path

import pandas as pd

from mcp_server.store import HandleStore

MAX_WORDS = 200
CITATION = re.compile(r"\[([A-Z0-9_]+),\s*([^,\]]+),\s*(as of (\d{4}-\d{2}-\d{2})|"
                      r"(\d{4}-\d{2}-\d{2}) to (\d{4}-\d{2}-\d{2}))\]")
NUMBER = re.compile(r"(?<![\w.])[-+]?\d[\d,]*(?:\.\d+)?%?")
COUNT_WORDS = re.compile(r"^\s*(months?|years?|cycles?|episodes?|quarters?|weeks?|days?|hikes?|cuts?|increases?|"
                         r"recessions?|times|series|steps?|of the|percent of the)\b", re.I)
ACKNOWLEDGE_PARTIAL = re.compile(r"ongoing|so far|to date|through|latest|incomplete|not yet|partial", re.I)
TRANSFORM_LABELS = {"yoy_pct": ("percent",), "pct_change": ("percent",), "diff": ("percentage points", "change")}
FINAL_KEYS = ("answer", "handles")


@dataclass
class Check:
    name: str
    ok: bool
    detail: str


@dataclass
class Report:
    passed: bool
    checks: list[Check] = field(default_factory=list)

    def failures(self) -> list[Check]:
        return [c for c in self.checks if not c.ok]

    def as_dict(self):
        return {"passed": self.passed, "checks": [asdict(c) for c in self.checks]}

    def feedback(self) -> str:
        return "\n".join(f"- {c.name}: {c.detail}" for c in self.failures())


def _dec(num: str) -> int:
    return len(num.split(".")[1]) if "." in num else 0


def _num(s: str) -> float:
    return float(s.replace(",", "").replace("%", "").replace("+", ""))


def _norm(s: str) -> str:
    return re.sub(r"\s+", " ", (s or "").strip().lower())


def normalize_final(result) -> tuple[dict | None, str]:
    if isinstance(result, str):
        try:
            result = json.loads(result)
        except Exception:
            return None, "final_answer must be a dict with keys answer, chart, handles (got plain text)"
    if not isinstance(result, dict):
        return None, f"final_answer must be a dict, got {type(result).__name__}"
    missing = [k for k in FINAL_KEYS if k not in result]
    if missing:
        return None, f"final_answer dict is missing keys {missing}"
    result.setdefault("chart", None)
    if isinstance(result["handles"], str):
        result["handles"] = [result["handles"]]
    result["handles"] = [h.get("handle") if isinstance(h, dict) else str(h) for h in result["handles"]]
    return result, ""


class Verifier:
    def __init__(self, series_info, get_observations, store: HandleStore):
        """series_info / get_observations: callables returning the MCP summary dicts."""
        self.series_info = series_info
        self.get_observations = get_observations
        self.store = store
        self._obs: dict[str, tuple[pd.Series, dict]] = {}
        self._info: dict[str, dict] = {}

    def info(self, sid):
        if sid not in self._info:
            self._info[sid] = self.series_info(sid)
        return self._info[sid]

    def full_series(self, sid) -> tuple[pd.Series, dict]:
        if sid not in self._obs:
            summ = self.get_observations(sid, "", "")
            df, meta = self.store.get(summ["handle"])
            self._obs[sid] = (df.iloc[:, 0].dropna(), meta)
        return self._obs[sid]

    def value_at(self, sid: str, date: str) -> list[float]:
        """Candidate observed values for a series at a date: the observation itself,
        plus the calendar-month mean for daily/weekly series (event windows use it)."""
        s, meta = self.full_series(sid)
        ts = pd.Timestamp(date)
        out = []
        if ts in s.index:
            out.append(float(s.loc[ts]))
        freq = (meta.get("frequency_short") or "").upper()
        if freq.startswith(("D", "W", "B")):
            month = s[(s.index.year == ts.year) & (s.index.month == ts.month)]
            if not month.empty:
                out.append(float(month.mean()))
        return out

    # ---------------- checks ----------------
    def check_units(self, final, ctx, used) -> Check:
        if not ctx.charts:
            return Check("units", False, "No chart was saved. Plot the data and call save_chart().")
        chart = next((c for c in ctx.charts if c["path"] == str(final.get("chart"))), ctx.charts[-1])
        if not Path(chart["path"]).exists():
            return Check("units", False, f"Chart file {chart['path']} does not exist.")
        series_units = {sid: self.info(sid)["units"] for sid in {u["series_id"] for u in used}}
        indexed = any(u.get("index_to_zero") for u in used)
        transform = (final.get("chart_transform") or "none").lower()
        problems = []
        for lab in chart["ylabels"]:
            nl = _norm(lab)
            if not nl:
                problems.append("a y-axis has no label")
                continue
            ok = any(_norm(units) in nl or (units.lower().startswith("index") and "index" in nl)
                     for units in series_units.values())
            ok = ok or (indexed and "index" in nl)
            ok = ok or any(tok in nl for tok in TRANSFORM_LABELS.get(transform, ()))
            if not ok:
                problems.append(f"y-axis label {lab!r} does not match series_info units "
                                f"{series_units}" + (" or 'Index'" if indexed else ""))
        if problems:
            return Check("units", False, "; ".join(problems))
        return Check("units", True, f"y-axis {chart['ylabels']} matches {series_units}")

    def check_coverage(self, final, ctx, used, text) -> Check:
        if not used:
            return Check("coverage", False, "No data handles were used. List the handles you used in 'handles'.")
        window = final.get("window") or {}
        problems, notes = [], []
        for u in used:
            df, meta = self.store.get(u["handle"])
            kind = meta["kind"]
            if kind == "event_window":
                last_obs = pd.Timestamp(u.get("series_last_observation") or "2100-01-01")
                for col in df.columns:
                    missing = df[col][df[col].isna()]
                    if missing.empty:
                        continue
                    t0 = pd.Timestamp(meta["t0_months"][col])
                    dates = [t0 + pd.DateOffset(months=int(t)) for t in missing.index]
                    if all(d > last_obs for d in dates):
                        msg = f"{u['handle']}[{col}] ends at the series' last observation (t up to {int(missing.index.min()) - 1})"
                        if ACKNOWLEDGE_PARTIAL.search(text):
                            notes.append(msg + "; answer acknowledges it")
                        else:
                            problems.append(msg + "; say in the answer that this episode is incomplete, or shorten months_after")
                    else:
                        problems.append(f"{u['handle']}[{col}] has gaps at t={list(map(int, missing.index))[:6]}")
            elif kind == "observations":
                req_start = window.get("start") or (meta.get("requested") or [None, None])[0]
                req_end = window.get("end") or (meta.get("requested") or [None, None])[1]
                s = df.iloc[:, 0].dropna()
                slack = pd.Timedelta(days=95)
                if req_start and s.index.min() > pd.Timestamp(req_start) + slack:
                    problems.append(f"{u['handle']} starts {s.index.min().date()}, after requested {req_start}")
                if req_end and s.index.max() < pd.Timestamp(req_end) - slack:
                    problems.append(f"{u['handle']} ends {s.index.max().date()}, before requested {req_end}")
            elif kind == "aligned" and window:
                if window.get("start") and df.index.min() > pd.Timestamp(window["start"]) + pd.Timedelta(days=95):
                    problems.append(f"{u['handle']} starts {df.index.min().date()}, after {window['start']}")
        if problems:
            return Check("coverage", False, "; ".join(problems))
        return Check("coverage", True, "all handles cover the requested window" + (f" ({'; '.join(notes)})" if notes else ""))

    def check_numbers(self, text) -> Check:
        problems, verified = [], 0
        cites = list(CITATION.finditer(text))
        # Every number outside citations must be immediately followed by a citation.
        spans = [(m.start(), m.end()) for m in cites]
        for m in NUMBER.finditer(text):
            if any(a <= m.start() < b for a, b in spans):
                continue
            tok = m.group(0)
            raw = tok.replace(",", "").replace("%", "").lstrip("+-")
            if re.fullmatch(r"(19|20)\d\d", raw) and "." not in raw:
                continue  # a year
            if re.match(r"-\d", text[m.end():m.end() + 3]):
                continue  # part of a YYYY-MM date
            if COUNT_WORDS.match(text[m.end():]) and "." not in raw:
                continue  # "three cycles", "24 months"
            if text[max(0, m.start() - 2):m.start()] in ("t+", "t-", "t="):
                continue
            nxt = text[m.end():m.end() + 25]
            if not re.match(r"\s*(%|percent|percentage points|pp|points)?\s*\[", nxt):
                problems.append(f"'{tok}' has no citation right after it")
        for c in cites:
            num_m = list(NUMBER.finditer(text[max(0, c.start() - 40):c.start()]))
            if not num_m:
                problems.append(f"citation {c.group(0)} is not attached to a number")
                continue
            shown = num_m[-1].group(0)
            sid, units, as_of, d0, d1 = c.group(1), c.group(2).strip(), c.group(4), c.group(5), c.group(6)
            try:
                ok, expected = self._check_citation(sid, units, as_of, d0, d1, shown)
            except Exception as e:  # unknown series, bad date
                ok, expected = False, f"could not recompute ({e})"
            if ok:
                verified += 1
            else:
                problems.append(f"{shown} {c.group(0)}: {expected}")
        if problems:
            return Check("numbers", False, "; ".join(problems[:8]))
        return Check("numbers", True, f"{verified} cited figures recomputed from FRED observations")

    def _check_citation(self, sid, units, as_of, d0, d1, shown):
        tol = 0.5 * 10 ** -_dec(shown.replace("%", "")) + 1e-9
        val = _num(shown)
        m_idx = re.match(r"Index \(t0 (\d{4}-\d{2}-\d{2}) = 100\)", units)
        if as_of and m_idx:
            for base in self.value_at(sid, m_idx.group(1)):
                for v in self.value_at(sid, as_of):
                    if abs(v / base * 100 - val) <= tol:
                        return True, ""
            return False, f"does not match {sid} indexed to {m_idx.group(1)}"
        if as_of:
            cands = self.value_at(sid, as_of)
            if not cands:
                return False, f"{sid} has no observation dated {as_of}"
            if any(abs(v - val) <= tol for v in cands):
                return True, ""
            return False, f"{sid} on {as_of} is {', '.join(f'{v:g}' for v in cands)}, not {shown}"
        a, b = self.value_at(sid, d0), self.value_at(sid, d1)
        if not a or not b:
            return False, f"{sid} lacks an observation at {d0} or {d1}"
        cands = ([(y / x - 1) * 100 for x in a for y in b if x] if "percent change" in units.lower()
                 else [y - x for x in a for y in b])
        if any(abs(c - val) <= tol for c in cands):
            return True, ""
        return False, f"recomputed change {', '.join(f'{c:.3g}' for c in cands)}, not {shown}"

    def check_length(self, text) -> Check:
        words = len(CITATION.sub("", text).split())
        return Check("length", words < MAX_WORDS, f"{words} words (limit {MAX_WORDS}, citations excluded)")

    def verify(self, result, ctx, require_chart: bool = True) -> Report:
        final, err = normalize_final(result)
        if final is None:
            return Report(False, [Check("format", False, err)])
        text = str(final["answer"])
        by_handle = {h["handle"]: h for h in ctx.handles}
        unknown = [h for h in final["handles"] if h not in by_handle]
        used = [by_handle[h] for h in final["handles"] if h in by_handle]
        checks = []
        if unknown:
            checks.append(Check("handles", False, f"unknown handles {unknown}; use the 'handle' values tools returned"))
        has_cites = bool(CITATION.search(text))
        if not require_chart and not final.get("chart") and not used:
            checks.append(Check("units", True, "no data used, so no chart needed"))
        else:
            checks.append(self.check_units(final, ctx, used))
        if not require_chart and not used and not has_cites:
            checks.append(Check("coverage", True, "no data used in this reply"))
        else:
            checks.append(self.check_coverage(final, ctx, used, text))
        checks += [self.check_numbers(text), self.check_length(text)]
        return Report(all(c.ok for c in checks), checks)
