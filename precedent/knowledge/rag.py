"""Local retrieval over the markdown corpus in knowledge/corpus/.

Embeds passages with nomic-embed-text through Ollama and stores vectors in
SQLite. recall(question) returns the top three passages with source file names.

    python -m knowledge.rag --build          # (re)build the index
    python -m knowledge.rag "last three hiking cycles"
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import sqlite3
import sys
import urllib.request
from pathlib import Path
from typing import Callable

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import numpy as np  # noqa: E402

import config  # noqa: E402

TOP_K = 3
# nomic-embed-text is trained with task prefixes.
DOC_PREFIX = "search_document: "
QUERY_PREFIX = "search_query: "

Embedder = Callable[[list[str]], list[list[float]]]


class OllamaUnavailable(RuntimeError):
    pass


def ollama_embed(texts: list[str]) -> list[list[float]]:
    body = json.dumps({"model": config.OLLAMA_EMBED_MODEL, "input": texts}).encode()
    req = urllib.request.Request(f"{config.OLLAMA_BASE_URL}/api/embed", data=body,
                                 headers={"Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=120) as r:
            return json.loads(r.read())["embeddings"]
    except Exception as e:
        raise OllamaUnavailable(
            f"Could not reach Ollama at {config.OLLAMA_BASE_URL} for embeddings ({e}). "
            f"Is Ollama running, and did you run: ollama pull {config.OLLAMA_EMBED_MODEL}?"
        ) from e


def split_passages(path: Path) -> list[dict]:
    """One passage per '## ' section, prefixed with the file's '# ' title for context."""
    text = path.read_text(encoding="utf-8")
    title_m = re.search(r"^# (.+)$", text, re.M)
    title = title_m.group(1).strip() if title_m else path.stem
    parts = re.split(r"^## ", text, flags=re.M)
    out = []
    intro = parts[0].strip()
    if intro:
        out.append({"source": path.name, "heading": title, "text": intro})
    for p in parts[1:]:
        heading, _, body = p.partition("\n")
        out.append({"source": path.name, "heading": heading.strip(),
                    "text": f"# {title}\n## {heading.strip()}\n{body.strip()}"})
    return out


GLOSSARY_FILE = "series_glossary.md"
ENTRY_RE = re.compile(r"^- ([A-Z0-9_]+(?: and [A-Z0-9_]+)*):\s*(.*)$")


def glossary_entries(path: Path) -> list[dict]:
    """One entry per FRED series in the glossary ("- UNRATE: ..." plus indented continuation lines)."""
    out, cur = [], None
    for line in path.read_text(encoding="utf-8").splitlines():
        m = ENTRY_RE.match(line)
        if m:
            cur = {"ids": m.group(1).split(" and "), "text": m.group(2).strip()}
            out.append(cur)
        elif cur and line.startswith("  ") and line.strip():
            cur["text"] += " " + line.strip()
        elif not line.strip() or line.startswith(("#", "-", "<")):
            cur = None
    entries = []
    for e in out:
        for sid in e["ids"]:
            entries.append({"id": sid, "text": f"{sid}: {e['text']}"})
    return entries


def _connect(db_path=None) -> sqlite3.Connection:
    conn = sqlite3.connect(db_path or config.DB_PATH, timeout=30, check_same_thread=False)
    conn.execute("""CREATE TABLE IF NOT EXISTS kb_passages (
        id INTEGER PRIMARY KEY, source TEXT, heading TEXT, text TEXT,
        vector BLOB, model TEXT, corpus_hash TEXT)""")
    conn.execute("""CREATE TABLE IF NOT EXISTS kb_series (
        id TEXT, text TEXT, vector BLOB, corpus_hash TEXT)""")
    return conn


def corpus_hash(corpus_dir: Path) -> str:
    h = hashlib.sha256()
    for f in sorted(corpus_dir.glob("*.md")):
        h.update(f.name.encode())
        h.update(f.read_bytes())
    return h.hexdigest()[:16] + ":" + config.OLLAMA_EMBED_MODEL


class Knowledge:
    def __init__(self, db_path=None, corpus_dir: Path | None = None, embed: Embedder | None = None):
        self.conn = _connect(db_path)
        self.corpus_dir = corpus_dir or config.CORPUS_DIR
        if embed is None and os.getenv("PRECEDENT_FAKE_EMBED") == "1":  # offline test mode only
            from tests.fake_embed import fake_embed
            embed = fake_embed
        self.embed = embed or ollama_embed
        self._vecs = None

    def is_current(self) -> bool:
        ch = corpus_hash(self.corpus_dir)
        row = self.conn.execute("SELECT corpus_hash FROM kb_passages LIMIT 1").fetchone()
        srow = self.conn.execute("SELECT corpus_hash FROM kb_series LIMIT 1").fetchone()
        has_glossary = (self.corpus_dir / GLOSSARY_FILE).exists()
        return bool(row) and row[0] == ch and (not has_glossary or (bool(srow) and srow[0] == ch))

    def build(self, force: bool = False) -> int:
        if self.is_current() and not force:
            return self.conn.execute("SELECT COUNT(*) FROM kb_passages").fetchone()[0]
        passages = [p for f in sorted(self.corpus_dir.glob("*.md")) for p in split_passages(f)]
        gl = self.corpus_dir / GLOSSARY_FILE
        entries = glossary_entries(gl) if gl.exists() else []
        vecs = self.embed([DOC_PREFIX + p["text"] for p in passages] + [DOC_PREFIX + e["text"] for e in entries])
        svecs, vecs = vecs[len(passages):], vecs[:len(passages)]
        ch = corpus_hash(self.corpus_dir)
        with self.conn:
            self.conn.execute("DELETE FROM kb_series")
            for e, v in zip(entries, svecs):
                a = np.asarray(v, dtype=np.float32)
                a /= np.linalg.norm(a) or 1.0
                self.conn.execute("INSERT INTO kb_series VALUES (?,?,?,?)", (e["id"], e["text"], a.tobytes(), ch))
            self.conn.execute("DELETE FROM kb_passages")
            for p, v in zip(passages, vecs):
                a = np.asarray(v, dtype=np.float32)
                a /= np.linalg.norm(a) or 1.0
                self.conn.execute(
                    "INSERT INTO kb_passages (source, heading, text, vector, model, corpus_hash) VALUES (?,?,?,?,?,?)",
                    (p["source"], p["heading"], p["text"], a.tobytes(), config.OLLAMA_EMBED_MODEL, ch))
        self._vecs = None
        self._svecs = None
        return len(passages)

    def _load(self):
        if self._vecs is None:
            rows = self.conn.execute("SELECT source, heading, text, vector FROM kb_passages ORDER BY id").fetchall()
            if not rows:
                raise RuntimeError("Knowledge index is empty. Run: python -m knowledge.rag --build")
            self._meta = [{"source": r[0], "heading": r[1], "text": r[2]} for r in rows]
            self._vecs = np.stack([np.frombuffer(r[3], dtype=np.float32) for r in rows])
        return self._meta, self._vecs

    def stats(self) -> dict:
        """Per-file passage counts and index status, for the dashboard."""
        files = {}
        for f in sorted(self.corpus_dir.glob("*.md")):
            files[f.name] = len(split_passages(f))
        indexed = self.conn.execute("SELECT COUNT(*) FROM kb_passages").fetchone()[0]
        return {"files": files, "passages": sum(files.values()), "indexed": indexed,
                "current": self.is_current(), "model": config.OLLAMA_EMBED_MODEL}

    def find_series(self, question: str, k: int = 3) -> list[dict]:
        """Rank glossary series for a question: [{id, text, score}], best first."""
        if not self.is_current():
            self.build()
        if getattr(self, "_svecs", None) is None:
            rows = self.conn.execute("SELECT id, text, vector FROM kb_series ORDER BY rowid").fetchall()
            self._smeta = [{"id": r[0], "text": r[1]} for r in rows]
            self._svecs = np.stack([np.frombuffer(r[2], dtype=np.float32) for r in rows]) if rows else None
        if self._svecs is None:
            return []
        q = np.asarray(self.embed([QUERY_PREFIX + question])[0], dtype=np.float32)
        q /= np.linalg.norm(q) or 1.0
        scores = self._svecs @ q
        return [{**self._smeta[i], "score": round(float(scores[i]), 3)} for i in np.argsort(-scores)[:k]]

    def recall(self, question: str, k: int = TOP_K) -> list[dict]:
        if not self.is_current():
            self.build()
        meta, vecs = self._load()
        q = np.asarray(self.embed([QUERY_PREFIX + question])[0], dtype=np.float32)
        q /= np.linalg.norm(q) or 1.0
        scores = vecs @ q
        top = np.argsort(-scores)[:k]
        return [{**meta[i], "score": round(float(scores[i]), 3)} for i in top]


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("question", nargs="?")
    ap.add_argument("--build", action="store_true")
    a = ap.parse_args()
    kb = Knowledge()
    if a.build:
        print(f"indexed {kb.build(force=True)} passages")
    if a.question:
        for r in kb.recall(a.question):
            print(f"\n--- {r['source']} :: {r['heading']} (score {r['score']})\n{r['text'][:400]}")
