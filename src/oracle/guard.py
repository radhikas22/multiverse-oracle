"""Protect the free LLM quota from a public website's visitors.

Three layers, cheapest first:

1. Answer cache (SQLite): a repeated question replays its saved answer and
   costs nothing. Fans ask the same things, so this absorbs most traffic.
2. Rate limit per visitor (in memory): at most N *new* questions per hour per IP.
   Best-effort only, since IPs can be shared or changed; layer 3 is the real backstop.
3. Daily cap (SQLite): at most N LLM calls per day across all visitors. After
   that the site still shows the relevant sources, just without a written answer.

The cache and the daily count live in a file so they survive server restarts.
"""

import json
import re
import sqlite3
import threading
import time
from collections import defaultdict, deque
from datetime import datetime, timezone

from . import config

DB_PATH = config.DATA / "state" / "oracle.db"
CACHE_DAYS = 7  # old answers expire, so improvements to the index show up eventually


def _db() -> sqlite3.Connection:
    # A fresh connection per call: simple, and safe across FastAPI's worker threads.
    DB_PATH.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(DB_PATH, timeout=10)
    conn.execute("CREATE TABLE IF NOT EXISTS answers (key TEXT PRIMARY KEY, saved REAL, data TEXT)")
    conn.execute("CREATE TABLE IF NOT EXISTS usage (day TEXT PRIMARY KEY, llm_calls INTEGER)")
    return conn


# --- 1. Answer cache ---------------------------------------------------------


def cache_key(question: str, universe: str | None) -> str:
    """'How did Tony die?' and 'how did tony die' are the same question."""
    words = re.findall(r"[a-z0-9]+", question.lower())
    return f"{universe or 'auto'}|{' '.join(words)}"


def _index_built() -> float:
    """When `oracle index` last ran. Answers saved before that may cite pages that were missing then."""
    bm25 = config.INDEX_DIR / "bm25.pkl"
    return bm25.stat().st_mtime if bm25.exists() else 0.0


def cached_answer(question: str, universe: str | None) -> dict | None:
    with _db() as conn:
        row = conn.execute("SELECT saved, data FROM answers WHERE key = ?", (cache_key(question, universe),)).fetchone()
    if row and time.time() - row[0] < CACHE_DAYS * 86400 and row[0] > _index_built():
        return json.loads(row[1])
    return None


def save_answer(question: str, universe: str | None, data: dict) -> None:
    with _db() as conn:
        conn.execute(
            "INSERT OR REPLACE INTO answers VALUES (?, ?, ?)",
            (cache_key(question, universe), time.time(), json.dumps(data)),
        )


# --- 2. Rate limit per visitor -----------------------------------------------

_recent: dict[str, deque] = defaultdict(deque)  # ip -> times of their recent questions
_recent_lock = threading.Lock()


def seconds_until_allowed(ip: str) -> int:
    """0 if this visitor may ask now (and records the question), else seconds to wait.

    Sliding window: keep the times of each visitor's questions in the last hour;
    if there are already RATE_LIMIT_PER_HOUR of them, they wait until the oldest expires.
    """
    now = time.time()
    with _recent_lock:
        times = _recent[ip]
        while times and now - times[0] > 3600:
            times.popleft()
        if len(times) >= config.RATE_LIMIT_PER_HOUR:
            return int(3600 - (now - times[0])) + 1
        times.append(now)
        return 0


# --- 3. Daily cap --------------------------------------------------------------


def take_daily_llm_call() -> bool:
    """Count one LLM call for today (UTC). False once today's cap is used up.

    Checking and counting happen in one SQL statement, so two visitors at the
    same moment can't both slip in as call number DAILY_LLM_CAP.
    """
    day = datetime.now(timezone.utc).date().isoformat()
    with _db() as conn:
        conn.execute("INSERT OR IGNORE INTO usage VALUES (?, 0)", (day,))
        taken = conn.execute(
            "UPDATE usage SET llm_calls = llm_calls + 1 WHERE day = ? AND llm_calls < ?",
            (day, config.DAILY_LLM_CAP),
        ).rowcount
    return taken == 1


def llm_calls_today() -> int:
    day = datetime.now(timezone.utc).date().isoformat()
    with _db() as conn:
        row = conn.execute("SELECT llm_calls FROM usage WHERE day = ?", (day,)).fetchone()
    return row[0] if row else 0
