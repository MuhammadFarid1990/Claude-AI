"""Fact-check the knowledge notes against FRED itself (catches anything written from memory that is wrong).

    python -m knowledge.verify_corpus

Checks, using your FRED key:
  1. Fed hiking and cutting cycles: every start and end date must be a day the
     federal funds target actually rose (hikes) or fell (cuts), and stated counts
     of increases must match. Source: DFEDTAR (to 2008-12-15) and DFEDTARU (after).
  2. NBER recessions: each peak and trough month must match USREC, FRED's NBER
     recession indicator (1 from the month after the peak through the trough).
  3. Series glossary: each series must exist, and the units, frequency and start
     year written in the note must match FRED's metadata.
Lines marked TODO in the notes are reported as "skipped" rather than failed.
Prints one line per claim and a summary; exits with status 1 if anything is wrong.
"""
from __future__ import annotations

import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import pandas as pd  # noqa: E402

import config  # noqa: E402
from knowledge.history import MONTHS  # noqa: E402
from knowledge.rag import glossary_entries  # noqa: E402

CYCLE_RE = re.compile(r"(\d{4})-(\d{4}) cycle: start (\d{4}-\d{2}-\d{2}), end (\d{4}-\d{2}-\d{2})")
COUNT_RE = re.compile(r"in (\d+) (?:consecutive )?(?:increases|cuts)")
DATE_RE = re.compile(r"\b(\d{4}-\d{2}-\d{2})\b")
REC_RE = re.compile(r"peak (\w+) (\d{4}), trough (\w+) (\d{4})", re.I)
FREQ_WORDS = {"daily": "D", "weekly": "W", "monthly": "M", "quarterly": "Q", "annual": "A"}


# ---------------- pure checks (unit-tested offline) ----------------
def target_changes(target: pd.Series) -> tuple[set, set]:
    """Days the target rose / fell."""
    d = target.dropna().diff()
    return {x.date().isoformat() for x in d[d > 0].index}, {x.date().isoformat() for x in d[d < 0].index}


def _moved(day: str, moves: set) -> str | None:
    """The FRED date of the move for a decision on `day` (same day, or the next day: since 2008 the target
    range takes effect the day after the announcement), else None."""
    nxt = (pd.Timestamp(day) + pd.Timedelta(days=1)).date().isoformat()
    return day if day in moves else nxt if nxt in moves else None


def check_cycles(text: str, ups: set, downs: set, kind: str, target: pd.Series) -> list[tuple[str, str, str]]:
    """[(status, claim, detail)] for every 'YYYY-YYYY cycle: start ..., end ...' line and listed dates.
    Bullets with approximate wording ("roughly") are skipped; the '## Notes' section is not checked."""
    out = []
    moves = ups if kind == "hike" else downs
    text = text.split("\n## Notes", 1)[0]
    verb = "rise" if kind == "hike" else "fall"
    for block in re.split(r"\n(?=- )", text):
        if "roughly" in block.lower():
            out.append(("skipped", block.strip().splitlines()[0][:80], "approximate dates (marked TODO in the note)"))
            continue
        m = CYCLE_RE.search(block)
        if m:
            start, end = m.group(3), m.group(4)
            for label, day in (("start", start), ("end", end)):
                hit = _moved(day, moves)
                out.append(("ok" if hit else "WRONG", f"{m.group(1)}-{m.group(2)} {kind} cycle {label} {day}",
                            ("" if hit == day else f"effective {hit}") if hit else f"the target did not {verb} that day"))
            c = COUNT_RE.search(block)
            if c:
                n = sum(1 for x in moves if start <= x <= end)
                ok = n == int(c.group(1))
                out.append(("ok" if ok else "WRONG", f"{m.group(1)}-{m.group(2)} {kind} count {c.group(1)}",
                            "" if ok else f"FRED shows {n} changes between {start} and {end}"))
            continue
        for day in DATE_RE.findall(block):  # bullets that list individual move dates
            if day < target.index.min().date().isoformat():
                continue
            hit = _moved(day, moves)
            out.append(("ok" if hit else "WRONG", f"{kind} on {day}",
                        ("" if hit == day else f"effective {hit}") if hit else f"the target did not {verb} that day"))
    return out


def recession_blocks(usrec: pd.Series) -> list[tuple[str, str]]:
    """[(peak month, trough month)] from USREC (1 from the month after the peak through the trough)."""
    s = usrec.dropna().astype(int)
    out, start = [], None
    prev_d = None
    for d, v in s.items():
        if v == 1 and start is None:
            start = d
        if v == 0 and start is not None:
            peak = (start - pd.DateOffset(months=1)).strftime("%Y-%m")
            out.append((peak, prev_d.strftime("%Y-%m")))
            start = None
        prev_d = d
    return out


def check_recessions(text: str, blocks: list[tuple[str, str]], first_month: str) -> list[tuple[str, str, str]]:
    out = []
    known = set(blocks)
    for m in REC_RE.finditer(text):
        a, b = MONTHS.get(m.group(1).lower()), MONTHS.get(m.group(3).lower())
        peak, trough = f"{m.group(2)}-{a:02d}", f"{m.group(4)}-{b:02d}"
        if peak < first_month:
            out.append(("skipped", f"recession {peak} to {trough}", "before USREC's coverage"))
            continue
        ok = (peak, trough) in known
        near = [blk for blk in blocks if blk[0][:4] == peak[:4] or blk[1][:4] == trough[:4]]
        out.append(("ok" if ok else "WRONG", f"recession peak {peak}, trough {trough}",
                    "" if ok else f"USREC shows {near or 'no recession then'}"))
    if blocks:
        latest = blocks[-1]
        mentioned = any(f"{m.group(2)}-{MONTHS.get(m.group(1).lower(), 0):02d}" == latest[0] for m in REC_RE.finditer(text))
        out.append(("ok" if mentioned else "WRONG", f"latest NBER recession in USREC ({latest[0]} to {latest[1]}) is in the notes",
                    "" if mentioned else "add it to nber_recessions.md"))
    return out


def check_glossary_entry(text: str, info: dict | None) -> tuple[str, str]:
    if info is None:
        return "WRONG", "series not found on FRED"
    problems = []
    t = text.lower()
    units = (info.get("units") or "").lower()
    words = [w for w in re.findall(r"[a-z]+", units) if len(w) > 3]
    if words and units not in t and not any(w in t for w in words):
        problems.append(f"FRED units are '{info.get('units')}'")
    freq = (info.get("frequency_short") or "")[:1].upper()
    stated = [code for word, code in FREQ_WORDS.items() if re.search(rf"\b{word}\b", t)]
    if stated and freq and freq not in stated and not (freq == "D" and "daily" in t):
        problems.append(f"FRED frequency is '{info.get('frequency')}'")
    m = re.search(r"\bfrom (\d{4})\b", t)
    start = (info.get("observation_start") or "")[:4]
    if m and start and m.group(1) != start:
        problems.append(f"FRED data starts {info.get('observation_start')}, note says {m.group(1)}")
    return ("ok", "") if not problems else ("WRONG", "; ".join(problems))


# ---------------- network run ----------------
def main() -> int:
    from mcp_server.analysis import observations_to_series
    from mcp_server.fred_client import FredClient, FredError
    from mcp_server.service import FredTools

    tools = FredTools(FredClient())

    def series(sid):
        return observations_to_series(tools.client.observations(sid).data.get("observations", []), sid)

    corpus = config.CORPUS_DIR
    results: list[tuple[str, str, str]] = []

    target = pd.concat([series("DFEDTAR"), series("DFEDTARU")]).sort_index()
    target = target[~target.index.duplicated(keep="last")]
    ups, downs = target_changes(target)
    results += check_cycles((corpus / "fed_hiking_cycles.md").read_text(encoding="utf-8"), ups, downs, "hike", target)
    results += check_cycles((corpus / "fed_cutting_cycles.md").read_text(encoding="utf-8"), ups, downs, "cut", target)

    usrec = series("USREC")
    results += check_recessions((corpus / "nber_recessions.md").read_text(encoding="utf-8"), recession_blocks(usrec),
                                usrec.index.min().strftime("%Y-%m"))

    for e in glossary_entries(corpus / "series_glossary.md"):
        try:
            info = tools.series_info(e["id"])
        except (FredError, ValueError):
            info = None
        st, detail = check_glossary_entry(e["text"], info)
        results.append((st, f"glossary {e['id']}", detail))

    width = max(len(r[1]) for r in results)
    for st, claim, detail in results:
        print(f"[{st:>7}] {claim:<{width}}  {detail}")
    wrong = [r for r in results if r[0] == "WRONG"]
    print(f"\n{len(results)} claims checked against FRED: {len(results) - len(wrong)} ok or skipped, {len(wrong)} wrong.")
    return 1 if wrong else 0


if __name__ == "__main__":
    sys.exit(main())
