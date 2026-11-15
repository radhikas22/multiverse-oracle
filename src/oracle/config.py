"""Paths and settings, read once from the environment / .env file."""

import os
from pathlib import Path

from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parents[2]
load_dotenv(ROOT / ".env")

DATA = ROOT / "data"
RAW_DIR = DATA / "raw"              # one JSON file per downloaded wiki page
PROCESSED_DIR = DATA / "processed"  # parsed pages and chunks
INDEX_DIR = DATA / "index"          # vector DB + keyword index
SEEDS_FILE = DATA / "seeds.txt"

WIKI_API = "https://marvel.fandom.com/api.php"
WIKI_PAGE_URL = "https://marvel.fandom.com/wiki/"
# Wikis ask bots to identify themselves; a clear User-Agent is good manners.
USER_AGENT = "MultiverseOracle/0.1 (educational RAG project; low request rate)"

ORACLE_MODEL = os.getenv("ORACLE_MODEL")
# Backup models, tried in order when ORACLE_MODEL is overloaded: "gemini/a, groq/b"
ORACLE_FALLBACKS = [m.strip() for m in os.getenv("ORACLE_FALLBACKS", "").split(",") if m.strip()]  # e.g. "gemini/<model>", see .env.example

# Chosen by `oracle eval`: with contextual hints, rerank scores 96% hit@5 vs hybrid 91%
# on 46 questions. Only the cross-encoder links "die" to "sacrificed herself" (Black
# Widow) or "proves fatal" (Tony). Costs ~1-2s per question once the model is loaded.
DEFAULT_MODE = "rerank"

# Limits for the public website (see guard.py). Keep the daily cap under your
# provider's free-tier daily request limit, which AI Studio shows for Gemini.
RATE_LIMIT_PER_HOUR = int(os.getenv("ORACLE_RATE_LIMIT_PER_HOUR", "10"))  # new questions per visitor
DAILY_LLM_CAP = int(os.getenv("ORACLE_DAILY_LLM_CAP", "200"))  # LLM calls per day, all visitors
