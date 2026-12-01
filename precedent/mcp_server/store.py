"""Named-handle store for dataframes.

Tools never return observation rows. They put the frame here under a handle
name (a valid Python identifier) and return a compact summary. The agent's
code loads the frame by handle. Backed by SQLite because the MCP server and the
agent's Python session are separate processes.
"""
from __future__ import annotations

import json
import re
import time

import pandas as pd

from mcp_server.fred_client import connect

SCHEMA = """
CREATE TABLE IF NOT EXISTS handles (
    name TEXT PRIMARY KEY,
    kind TEXT NOT NULL,
    meta TEXT NOT NULL,
    frame TEXT NOT NULL,
    index_kind TEXT NOT NULL,
    created REAL NOT NULL
);
"""


class HandleStore:
    def __init__(self, db_path=None):
        self.conn = connect(db_path)
        self.conn.executescript(SCHEMA)

    def _next_name(self, stem: str) -> str:
        stem = re.sub(r"[^a-z0-9]+", "_", stem.lower()).strip("_") or "frame"
        if stem[0].isdigit():
            stem = "s_" + stem
        n = self.conn.execute("SELECT COUNT(*) FROM handles").fetchone()[0] + 1
        name = f"{stem}_{n}"
        while self.conn.execute("SELECT 1 FROM handles WHERE name=?", (name,)).fetchone():
            n += 1
            name = f"{stem}_{n}"
        return name

    def put(self, stem: str, kind: str, df: pd.DataFrame, meta: dict) -> str:
        name = self._next_name(stem)
        index_kind = "datetime" if isinstance(df.index, pd.DatetimeIndex) else "int"
        idx = [str(i.date()) if index_kind == "datetime" else int(i) for i in df.index]
        vals = [[None if pd.isna(v) else float(v) for v in row] for row in df.to_numpy()]
        payload = json.dumps({"index": idx, "columns": [str(c) for c in df.columns], "data": vals})
        with self.conn:
            self.conn.execute(
                "INSERT INTO handles VALUES (?,?,?,?,?,?)",
                (name, kind, json.dumps(meta, default=str), payload, index_kind, time.time()),
            )
        return name

    def get(self, name: str) -> tuple[pd.DataFrame, dict]:
        row = self.conn.execute(
            "SELECT frame, meta, index_kind, kind FROM handles WHERE name=?", (name,)
        ).fetchone()
        if not row:
            raise KeyError(f"No data handle named {name!r}. Use the 'handle' value a tool returned.")
        p = json.loads(row[0])
        df = pd.DataFrame(p["data"], index=p["index"], columns=p["columns"], dtype="float64")
        if row[2] == "datetime":
            df.index = pd.DatetimeIndex(pd.to_datetime(df.index))
            df.index.name = "date"
        else:
            df.index = df.index.astype(int)
            df.index.name = "t"
        meta = json.loads(row[1])
        meta["kind"] = row[3]
        return df, meta

    def purge_older_than(self, seconds: float):
        with self.conn:
            self.conn.execute("DELETE FROM handles WHERE created < ?", (time.time() - seconds,))
