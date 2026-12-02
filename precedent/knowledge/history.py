"""Historical windows (NBER recessions, Fed hiking cycles) read out of knowledge passages.

Used by the dashboard (chart shading) and by Ask Prism (event dates). Works on
retrieved passages, or straight on the corpus files when embeddings are offline.
"""
from __future__ import annotations

import re

import config

MONTHS = {m: i for i, m in enumerate(["january", "february", "march", "april", "may", "june", "july", "august",
                                       "september", "october", "november", "december"], 1)}
RECESSION_RE = re.compile(r"peak (\w+) (\d{4}), trough (\w+) (\d{4})", re.I)
HIKE_RE = re.compile(r"(\d{4})-(\d{4}) cycle: start (\d{4}-\d{2}-\d{2}), end (\d{4}-\d{2}-\d{2})")

RECESSION_QUERY = "NBER recession dates: business cycle peak and trough months"
CUT_QUERIES = ["Federal Reserve cutting cycles: start and end dates of rate cuts"]
HIKE_QUERIES = ["The last three Federal Reserve rate hiking cycles: start and end dates",
                "Earlier Federal Reserve hiking cycles: start and end dates"]


def parse_history(passages: list[dict]) -> dict:
    """Pull recession and hiking-cycle windows out of passages ({source, text})."""
    rec, hikes, cuts, sources = [], [], [], set()
    for p in passages:
        found = False
        for m in RECESSION_RE.finditer(p["text"]):
            a, b = MONTHS.get(m.group(1).lower()), MONTHS.get(m.group(3).lower())
            if a and b:
                rec.append((f"{m.group(2)}-{a:02d}-01", f"{m.group(4)}-{b:02d}-01"))
                found = True
        title = p["text"].lower().split("\n", 1)[0]
        is_hiking, is_cutting = "hiking cycles" in title, "cutting cycles" in title
        for m in (HIKE_RE.finditer(p["text"]) if (is_hiking or is_cutting) else ()):
            (hikes if is_hiking else cuts).append((m.group(3), m.group(4), f"{m.group(1)}-{m.group(2)}"))
            found = True
        if found:
            sources.add(p["source"])
    return {"recessions": sorted(set(rec)), "hikes": sorted(set(hikes)), "cuts": sorted(set(cuts)),
            "sources": sorted(sources)}


def retrieve_history(knowledge) -> dict:
    """History via retrieval (Knowledge-Grounded Generation)."""
    hits = knowledge.recall(RECESSION_QUERY, k=3)
    for q in HIKE_QUERIES + CUT_QUERIES:
        hits += knowledge.recall(q, k=5)
    out = parse_history(hits)
    out["via"] = "retrieval"
    return out


def history_from_files() -> dict:
    """Fallback when embeddings are offline: read the same notes directly."""
    from knowledge.rag import split_passages
    passages = [p for f in sorted(config.CORPUS_DIR.glob("*.md")) for p in split_passages(f)]
    out = parse_history(passages)
    out["via"] = "notes"
    return out
