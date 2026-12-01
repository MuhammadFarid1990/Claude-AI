"""Shared configuration for all Precedent layers.

Reads the four settings below from .env (python-dotenv). Nothing here calls
the network.
"""
from __future__ import annotations

import os
from pathlib import Path

from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parent
load_dotenv(ROOT / ".env")

FRED_KEY_HELP = (
    "FRED_API_KEY is missing or empty. Get a free key at "
    "https://fredaccount.stlouisfed.org/apikeys and put it in .env as "
    "FRED_API_KEY=your_key"
)

OLLAMA_MODEL = os.getenv("OLLAMA_MODEL", "qwen2.5-coder:7b")
OLLAMA_BASE_URL = os.getenv("OLLAMA_BASE_URL", "http://localhost:11434").rstrip("/")
OLLAMA_EMBED_MODEL = os.getenv("OLLAMA_EMBED_MODEL", "nomic-embed-text")

DATA_DIR = Path(os.getenv("PRECEDENT_DATA_DIR", ROOT / "data"))
CHART_DIR = Path(os.getenv("PRECEDENT_CHART_DIR", ROOT / "charts"))
DB_PATH = DATA_DIR / "precedent.db"
CORPUS_DIR = ROOT / "knowledge" / "corpus"

DATA_DIR.mkdir(parents=True, exist_ok=True)
CHART_DIR.mkdir(parents=True, exist_ok=True)


def fred_api_key() -> str:
    """Read the key at call time so a freshly edited .env is picked up."""
    load_dotenv(ROOT / ".env", override=False)
    return (os.getenv("FRED_API_KEY") or "").strip()
