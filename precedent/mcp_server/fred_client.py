"""FRED HTTP client with SQLite response cache and rate limiting.

Only the MCP server and the passive collector use this module. The agent never
imports it: it reaches FRED through MCP tools.

Cache: every response is stored in SQLite keyed by its call signature (endpoint
plus sorted parameters, API key excluded) with a fetch timestamp. Fresh entries
are served without touching the network. If the network fails, a stale entry is
served and flagged, so a demo survives a dead connection.

Rate limit: FRED allows 120 requests/minute per key. We keep at least
MIN_INTERVAL_S between network calls and retry HTTP 429 with exponential
backoff.
"""
from __future__ import annotations

import json
import os
import sqlite3
import sys
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
from dataclasses import dataclass
from typing import Callable

import config

BASE_URL = "https://api.stlouisfed.org/fred"
MIN_INTERVAL_S = 0.6
MAX_429_RETRIES = 5
BACKOFF_BASE_S = 1.0

# Freshness windows per endpoint, in seconds.
TTL = {
    "series/observations": 6 * 3600,
    "series": 7 * 24 * 3600,
    "series/search": 7 * 24 * 3600,
}


class FredKeyMissing(SystemExit):
    """Raised when a network call is needed and no key is configured.

    Subclasses SystemExit so direct scripts exit with the help message. The MCP
    server catches it and returns the same message as a tool error.
    """

    def __init__(self):
        super().__init__(config.FRED_KEY_HELP)


class FredError(RuntimeError):
    pass


# transport(url) -> (status, body_text, headers_dict). Injectable for offline tests.
Transport = Callable[[str], tuple[int, str, dict]]


def urllib_transport(url: str) -> tuple[int, str, dict]:
    req = urllib.request.Request(url, headers={"User-Agent": "precedent/0.1"})
    try:
        with urllib.request.urlopen(req, timeout=30) as resp:
            return resp.status, resp.read().decode("utf-8"), dict(resp.headers)
    except urllib.error.HTTPError as e:
        body = e.read().decode("utf-8", errors="replace") if e.fp else ""
        return e.code, body, dict(e.headers or {})


@dataclass
class Response:
    data: dict
    source: str  # "cache" | "network" | "stale-cache"
    fetched_at: float


def connect(db_path=None) -> sqlite3.Connection:
    conn = sqlite3.connect(db_path or config.DB_PATH, timeout=30, check_same_thread=False)
    conn.execute("PRAGMA journal_mode=WAL")
    conn.executescript(
        """
        CREATE TABLE IF NOT EXISTS fred_cache (
            signature TEXT PRIMARY KEY,
            endpoint TEXT NOT NULL,
            params TEXT NOT NULL,
            body TEXT NOT NULL,
            fetched_at REAL NOT NULL
        );
        CREATE TABLE IF NOT EXISTS fred_call_log (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            ts REAL NOT NULL,
            endpoint TEXT NOT NULL,
            signature TEXT NOT NULL,
            source TEXT NOT NULL
        );
        """
    )
    return conn


def signature(endpoint: str, params: dict) -> str:
    clean = {k: str(v) for k, v in sorted(params.items()) if k not in ("api_key", "file_type")}
    return endpoint + "?" + urllib.parse.urlencode(clean)


class FredClient:
    _lock = threading.Lock()
    _last_network_call = 0.0

    def __init__(self, db_path=None, transport: Transport | None = None, sleep=time.sleep):
        self.conn = connect(db_path)
        if transport is None and os.getenv("PRECEDENT_FAKE_FRED") == "1":  # offline test mode only
            from tests.fake_fred import fake_transport
            transport = fake_transport
            os.environ.setdefault("FRED_API_KEY", "offline-test-not-a-key")
        self.transport = transport or urllib_transport
        self.sleep = sleep

    # ---------- cache ----------
    def _cached(self, sig: str):
        return self.conn.execute(
            "SELECT body, fetched_at FROM fred_cache WHERE signature=?", (sig,)
        ).fetchone()

    def _store(self, sig, endpoint, params, body):
        now = time.time()
        with self.conn:
            self.conn.execute(
                "INSERT OR REPLACE INTO fred_cache VALUES (?,?,?,?,?)",
                (sig, endpoint, json.dumps(params, sort_keys=True), body, now),
            )
        return now

    def _log(self, endpoint, sig, source):
        with self.conn:
            self.conn.execute(
                "INSERT INTO fred_call_log (ts, endpoint, signature, source) VALUES (?,?,?,?)",
                (time.time(), endpoint, sig, source),
            )

    # ---------- network ----------
    def _throttle(self):
        with FredClient._lock:
            wait = MIN_INTERVAL_S - (time.time() - FredClient._last_network_call)
            if wait > 0:
                self.sleep(wait)
            FredClient._last_network_call = time.time()

    def _fetch(self, endpoint: str, params: dict) -> str:
        key = config.fred_api_key()
        if not key:
            raise FredKeyMissing()
        query = urllib.parse.urlencode({**params, "api_key": key, "file_type": "json"})
        url = f"{BASE_URL}/{endpoint}?{query}"
        for attempt in range(MAX_429_RETRIES + 1):
            self._throttle()
            status, body, headers = self.transport(url)
            if status == 429:
                if attempt == MAX_429_RETRIES:
                    raise FredError(f"FRED rate limit (HTTP 429) persisted after {MAX_429_RETRIES} retries")
                delay = BACKOFF_BASE_S * (2**attempt)
                print(f"[fred] 429 on {endpoint}; backing off {delay:.1f}s", file=sys.stderr)
                self.sleep(delay)
                continue
            if status != 200:
                msg = body
                try:
                    msg = json.loads(body).get("error_message", body)
                except Exception:
                    pass
                if status in (400, 404):
                    raise FredError(f"FRED rejected {endpoint} {params}: {msg}")
                raise FredError(f"FRED HTTP {status} on {endpoint}: {msg[:200]}")
            return body
        raise AssertionError("unreachable")

    def get(self, endpoint: str, params: dict, force_refresh: bool = False) -> Response:
        sig = signature(endpoint, params)
        row = self._cached(sig)
        ttl = TTL.get(endpoint, 6 * 3600)
        if row and not force_refresh and time.time() - row[1] < ttl:
            self._log(endpoint, sig, "cache")
            return Response(json.loads(row[0]), "cache", row[1])
        try:
            body = self._fetch(endpoint, params)
        except FredKeyMissing:
            raise
        except FredError:
            raise
        except Exception as e:  # network down, DNS, timeout
            if row:
                print(f"[fred] network error ({e}); serving stale cache for {sig}", file=sys.stderr)
                self._log(endpoint, sig, "stale-cache")
                return Response(json.loads(row[0]), "stale-cache", row[1])
            raise FredError(f"FRED unreachable and no cached copy of {sig}: {e}") from e
        fetched = self._store(sig, endpoint, params, body)
        self._log(endpoint, sig, "network")
        return Response(json.loads(body), "network", fetched)

    # ---------- endpoints ----------
    def search(self, text: str, limit: int = 10) -> Response:
        return self.get(
            "series/search",
            {"search_text": text, "limit": int(limit), "order_by": "popularity", "sort_order": "desc"},
        )

    def series(self, series_id: str) -> Response:
        return self.get("series", {"series_id": series_id.upper()})

    def observations(self, series_id: str, force_refresh: bool = False) -> Response:
        # Always the full history: one cached call serves every later date slice.
        return self.get("series/observations", {"series_id": series_id.upper()}, force_refresh)


def cache_stats(conn: sqlite3.Connection, since_ts: float = 0.0) -> dict:
    rows = conn.execute(
        "SELECT source, COUNT(*) FROM fred_call_log WHERE ts >= ? GROUP BY source", (since_ts,)
    ).fetchall()
    out = {"cache": 0, "network": 0, "stale-cache": 0}
    out.update(dict(rows))
    return out
