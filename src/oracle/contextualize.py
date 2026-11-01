"""Contextual retrieval: give every chunk a one-line summary of what it's about.

A chunk cut from the middle of a long section often never names its event.
Tony's death chunk says the power surge "proves fatal" but never says "death"
or "Endgame", so neither search method can tell what it's about. Here an LLM
reads each chunk (with its neighbours) and writes one searchable sentence,
e.g. "Tony Stark dies after using the Infinity Stones to destroy Thanos in
Avengers: Endgame." index.load_chunks() adds it to the text we *search*;
answers still quote only the original wiki text.

Cost control: ~12 consecutive chunks of one page go in each call (about 400
calls instead of 4,881), calls are paced, and every result is saved at once
so a run stopped by a rate limit resumes where it left off.
"""

import json
import time

from . import config

CONTEXTS_FILE = config.PROCESSED_DIR / "contexts.jsonl"
BATCH_SIZE = 12
SECONDS_BETWEEN_CALLS = 4  # stays under typical free-tier requests-per-minute limits
MAX_FAILURES_IN_A_ROW = 10

PROMPT = """You write search hints for chunks of a Marvel wiki page.
Page: {title} ({label})

For EACH numbered chunk below, write ONE sentence (max 30 words) saying what happens in it,
using the words a fan would search with. Name the main characters and the key event
(e.g. death, origin, first appearance, battle, betrayal). If you are confident which film,
show or comic storyline it belongs to, name it.

Return only JSON mapping chunk number to sentence, like {{"1": "...", "2": "..."}}.

{chunks}"""


def load_contexts() -> dict[str, str]:
    if not CONTEXTS_FILE.exists():
        return {}
    with CONTEXTS_FILE.open() as f:
        return {row["id"]: row["context"] for row in map(json.loads, f)}


def _batches(chunks: list[dict], done: set[str]) -> list[list[dict]]:
    """Group consecutive not-yet-done chunks of the same page. Fact cards already describe themselves."""
    batches, current = [], []
    for c in chunks:
        if c["section"] == "Facts" or c["id"] in done:
            continue
        if current and (current[0]["title"] != c["title"] or len(current) == BATCH_SIZE):
            batches.append(current)
            current = []
        current.append(c)
    if current:
        batches.append(current)
    return batches


def _describe(batch: list[dict], model: str) -> dict[str, str]:
    import litellm

    litellm.suppress_debug_info = True
    litellm.drop_params = True
    listing = "\n\n".join(f"[{n}] Section: {c['section']}\n{c['text']}" for n, c in enumerate(batch, start=1))
    prompt = PROMPT.format(title=batch[0]["title"], label=batch[0]["label"], chunks=listing)
    response = litellm.completion(
        model=model,
        messages=[{"role": "user", "content": prompt}],
        response_format={"type": "json_object"},
        reasoning_effort="low",
        max_tokens=4000,
        timeout=120,  # seconds; a stuck call is skipped and retried on the next run
    )
    answer = json.loads(response.choices[0].message.content)
    return {c["id"]: str(answer[str(n)]).strip() for n, c in enumerate(batch, start=1) if str(n) in answer}


def run(limit_batches: int | None = None, titles: list[str] | None = None, on_progress=print) -> dict:
    """Describe every chunk that has no context yet. Safe to stop and re-run."""
    from litellm import exceptions as llm_errors

    from .index import load_chunks

    models = [config.ORACLE_MODEL, *config.ORACLE_FALLBACKS] if config.ORACLE_MODEL else []
    if not models:
        raise RuntimeError("Set ORACLE_MODEL in .env first.")
    chunks = load_chunks(with_context=False)
    if titles:
        chunks = [c for c in chunks if c["title"] in titles]
    batches = _batches(chunks, set(load_contexts()))[:limit_batches]

    written, failed_in_a_row = 0, 0
    with CONTEXTS_FILE.open("a") as out:
        for n, batch in enumerate(batches, start=1):
            contexts, errors, rate_limited = None, [], 0
            for model in models:  # each free model has its own quota, so a busy one can be skipped
                try:
                    contexts = _describe(batch, model)
                    break
                # Catch everything: a batch job should survive one bad call. (LiteLLM can also
                # re-raise timeouts from inside its own error handling, past narrower excepts.)
                except Exception as err:  # noqa: BLE001
                    errors.append(f"{model.split('/')[-1]}: {type(err).__name__}")
                    rate_limited += isinstance(err, llm_errors.RateLimitError)
            if contexts is None:
                if rate_limited == len(models):
                    on_progress("Every model hit its free-tier rate limit. Progress is saved: re-run later.")
                    break
                failed_in_a_row += 1
                on_progress(f"  batch {n} skipped ({'; '.join(errors)}); retried on the next run")
                if failed_in_a_row == MAX_FAILURES_IN_A_ROW:
                    on_progress("Too many failures in a row; the service seems down. Re-run later.")
                    break
                time.sleep(SECONDS_BETWEEN_CALLS)
                continue
            failed_in_a_row = 0
            for chunk_id, context in contexts.items():
                out.write(json.dumps({"id": chunk_id, "context": context, "model": model}) + "\n")
            out.flush()
            written += len(contexts)
            on_progress(f"  batch {n}/{len(batches)}: {batch[0]['title']} ({len(contexts)} chunks, {model})")
            time.sleep(SECONDS_BETWEEN_CALLS)

    remaining = len(_batches(load_chunks(with_context=False), set(load_contexts())))
    return {"written": written, "batches_left": remaining}
