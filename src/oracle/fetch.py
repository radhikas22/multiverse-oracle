"""Download wiki pages from the Marvel Database via the MediaWiki API.

Design choices:
- Batch 50 titles per request (the API's limit for page content).
- Pause between requests so we don't hammer a free community wiki.
- Cache every page on disk; a page already downloaded is never fetched again.
"""

import json
import re
import time
from pathlib import Path

import requests

from . import config

BATCH_SIZE = 50
PAUSE_SECONDS = 1.0


def cache_path(title: str) -> Path:
    """Turn a page title into a safe filename."""
    safe = re.sub(r"[^\w().,'-]+", "_", title).strip("_")
    return config.RAW_DIR / f"{safe}.json"


def _request_batch(session: requests.Session, titles: list[str]) -> dict:
    params = {
        "action": "query",
        "prop": "revisions",
        "rvprop": "content",
        "rvslots": "main",
        "redirects": 1,          # follow "Doom" -> "Victor von Doom (Earth-616)" style redirects
        "format": "json",
        "formatversion": 2,
        "titles": "|".join(titles),
    }
    resp = session.get(config.WIKI_API, params=params, timeout=60)
    resp.raise_for_status()
    return resp.json()["query"]


def fetch_pages(titles: list[str]) -> dict:
    """Download any titles not already cached. Returns a small report."""
    config.RAW_DIR.mkdir(parents=True, exist_ok=True)
    todo = [t for t in titles if not cache_path(t).exists()]
    report = {"requested": len(titles), "cached": len(titles) - len(todo), "saved": 0, "missing": []}

    session = requests.Session()
    session.headers["User-Agent"] = config.USER_AGENT

    for i in range(0, len(todo), BATCH_SIZE):
        batch = todo[i : i + BATCH_SIZE]
        query = _request_batch(session, batch)

        # The API tells us which titles were redirected (e.g. a nickname to the
        # real page). We save under the title we asked for, but record the target.
        redirected = {r["to"]: r["from"] for r in query.get("redirects", [])}

        for page in query["pages"]:
            if page.get("missing") or "revisions" not in page:
                report["missing"].append(page["title"])
                continue
            asked_as = redirected.get(page["title"], page["title"])
            record = {
                "title": page["title"],
                "asked_as": asked_as,
                "pageid": page["pageid"],
                "url": config.WIKI_PAGE_URL + page["title"].replace(" ", "_"),
                "wikitext": page["revisions"][0]["slots"]["main"]["content"],
            }
            cache_path(asked_as).write_text(json.dumps(record, ensure_ascii=False))
            report["saved"] += 1

        time.sleep(PAUSE_SECONDS)
    return report


def load_seed_titles() -> list[str]:
    """Read data/seeds.txt: one title per line, '#' starts a comment."""
    lines = config.SEEDS_FILE.read_text().splitlines()
    return [ln.split("#", 1)[0].strip() for ln in lines if ln.split("#", 1)[0].strip()]
