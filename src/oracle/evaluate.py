"""Score retrieval against a labelled question set (no LLM needed, so it's free).

Each question in eval/questions.jsonl lists the page titles that hold its answer
and, optionally, `contains` phrases that pin down the exact chunk. A retrieved
chunk is a *hit* if it comes from one of those pages and (when given) contains
one of the phrases.

Metrics, per search mode:
- hit@5: share of questions with a hit in the top 5 (roughly what the LLM sees)
- MRR:   mean of 1/rank of the first hit in the top 10 (1st = 1, 2nd = 0.5, missing = 0);
         rewards putting the right chunk *first*, not just somewhere
"""

import json

from . import config, router
from .retrieve import Retriever

QUESTIONS_FILE = config.ROOT / "eval" / "questions.jsonl"
RESULTS_FILE = config.ROOT / "eval" / "latest_results.json"
MODES = ["vector", "keyword", "hybrid", "rerank"]
DEPTH = 10


def load_questions() -> list[dict]:
    return [json.loads(line) for line in QUESTIONS_FILE.read_text().splitlines() if line.strip()]


def is_hit(chunk: dict, q: dict) -> bool:
    if chunk["title"] not in q["titles"]:
        return False
    phrases = q.get("contains")
    return not phrases or any(p.lower() in chunk["text"].lower() for p in phrases)


def first_hit_rank(chunks: list[dict], q: dict) -> int | None:
    return next((n for n, c in enumerate(chunks, start=1) if is_hit(c, q)), None)


def run(modes: list[str] = MODES) -> dict:
    questions = load_questions()
    r = Retriever()
    rows = []
    try:
        for q in questions:
            guessed = router.detect_universe(q["q"])  # filter exactly like the real pipeline does
            row = {"q": q["q"], "router_ok": guessed == q["universe"], "guessed": guessed, "ranks": {}}
            for mode in modes:
                row["ranks"][mode] = first_hit_rank(r.search(q["q"], universe=guessed, mode=mode, k=DEPTH), q)
            rows.append(row)
    finally:
        r.close()

    summary = {}
    for mode in modes:
        ranks = [row["ranks"][mode] for row in rows]
        summary[mode] = {
            "hit@5": sum(1 for x in ranks if x and x <= 5) / len(rows),
            "mrr": sum(1 / x for x in ranks if x) / len(rows),
        }
    result = {
        "questions": len(rows),
        "router_accuracy": sum(row["router_ok"] for row in rows) / len(rows),
        "summary": summary,
        "rows": rows,
    }
    RESULTS_FILE.write_text(json.dumps(result, indent=1))
    return result
