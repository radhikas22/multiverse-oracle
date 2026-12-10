"""The web API: the same pipeline as `oracle ask`, served over HTTP.

POST /ask streams its answer as Server-Sent Events (SSE): a plain HTTP
response that stays open and sends small "event: ... / data: ..." messages,
so the browser can show words as the LLM writes them. Events, in order:

    sources  {"universe": "mcu", "sources": [{title, section, url}, ...], "cached": false}
    token    {"text": "In the MCU..."}         (many of these)
    error    {"message": "..."}                (no LLM could answer, or the daily cap is reached)
    done     {}

Too many questions from one visitor get HTTP 429 instead (see guard.py).

GET / serves the chat page (static/index.html); GET /realities lists what's indexed.

Run it with `oracle serve`, then open http://localhost:8000 (or /docs to try the API).
"""

import json
import re
import threading
import time
from collections import Counter
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, Request
from fastapi.responses import FileResponse, JSONResponse, StreamingResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from . import config, guard, index, pipeline, rerank
from .generate import LLMUnavailable

UNIVERSES = ("comics", "mcu", "films", "comics-alt")
STATIC_DIR = Path(__file__).parent / "static"
# The realities the page shows as tabs; every other page is grouped under "Multiverse".
MAIN_REALITIES = ("Earth-616", "Earth-199999", "Earth-828", "Earth-10005")

# Local Qdrant is a folder on disk, not a server, so let one request search at a time.
# Searching takes ~1s; the slow part (the LLM writing) runs outside the lock.
_search_lock = threading.Lock()


@asynccontextmanager
async def lifespan(app: FastAPI):
    # Load the indexes and both models at startup, so the first visitor doesn't wait ~10s.
    # The port only opens after this, and a sleeping Cloud Run app can't answer anyone
    # until then, so keep it to loading: one tiny pair warms the reranker, not a full
    # 30-passage search (that alone took 65s on Cloud Run's single CPU).
    started = time.perf_counter()
    with _search_lock:
        pipeline.retriever()
        index.embedder().encode("warm up")
        if config.DEFAULT_MODE == "rerank":
            rerank.rerank("warm up", [{"embed_text": "warm up"}])
    print(f"Oracle ready: indexes and models loaded in {time.perf_counter() - started:.1f}s", flush=True)
    yield
    pipeline.close()


app = FastAPI(title="Multiverse Oracle", lifespan=lifespan)
app.mount("/static", StaticFiles(directory=STATIC_DIR), name="static")


class Question(BaseModel):
    question: str = Field(min_length=3, max_length=300)
    universe: str | None = Field(default=None, pattern=f"^({'|'.join(UNIVERSES)})$")


def _event(name: str, data: dict) -> str:
    return f"event: {name}\ndata: {json.dumps(data)}\n\n"


@app.get("/", include_in_schema=False)
def page():
    return FileResponse(STATIC_DIR / "index.html")


@app.get("/realities")
def realities():
    """Every indexed page, grouped by reality, with how many passages it has."""
    chunks = pipeline.retriever().chunks
    passages = Counter(c["title"] for c in chunks)
    pages: dict[str, dict] = {}
    for c in chunks:
        if c["title"] in pages:
            continue
        reality = c["reality"] if c["reality"] in MAIN_REALITIES else "Multiverse"
        name = re.sub(r"\s*\(.*\)$", "", c["title"]).removeprefix("Glossary:")
        pages[c["title"]] = {
            "reality": reality,
            "name": name,
            "alias": c["name"] if c["name"] and c["name"] != name else None,
            "universe": c["universe"],
            "label": c["label"],
            "url": c["url"],
            "passages": passages[c["title"]],
        }
    groups = {r: [] for r in (*MAIN_REALITIES, "Multiverse")}
    for page in sorted(pages.values(), key=lambda p: -p["passages"]):
        groups[page["reality"]].append(page)
    return {"pages": len(pages), "passages": len(chunks), "realities": groups}


@app.get("/health")
def health():
    return {
        "ok": True,
        "model": config.ORACLE_MODEL,
        "mode": config.DEFAULT_MODE,
        "llm_calls_today": guard.llm_calls_today(),
        "daily_llm_cap": config.DAILY_LLM_CAP,
    }


DAILY_CAP_MESSAGE = (
    "The demo has used today's free AI answers, so here are the most relevant wiki pages instead. "
    "Written answers come back tomorrow."
)


def _replay(saved: dict):
    """A cached answer, sent as the same events a fresh one would be."""
    yield _event("sources", {"universe": saved["universe"], "sources": saved["sources"], "cached": True})
    yield _event("token", {"text": saved["answer"]})
    yield _event("done", {})


@app.post("/ask")
def ask(q: Question, request: Request):
    # 1. Cache: free, so it's checked before any limit.
    saved = guard.cached_answer(q.question, q.universe)
    if saved:
        return StreamingResponse(_replay(saved), media_type="text/event-stream")

    # 2. Per-visitor limit. Behind a hosting proxy, uvicorn fills request.client from the
    # X-Forwarded-For header (FORWARDED_ALLOW_IPS in the Dockerfile).
    wait = guard.seconds_until_allowed(request.client.host)
    if wait:
        return JSONResponse(
            {"detail": f"You've asked a lot of new questions. Try again in {wait // 60 + 1} minutes."},
            status_code=429,
            headers={"Retry-After": str(wait)},
        )

    started = time.perf_counter()
    with _search_lock:
        universe, chunks = pipeline.prepare(q.question, q.universe, mode=config.DEFAULT_MODE)
    print(f"search took {time.perf_counter() - started:.1f}s", flush=True)
    sources = [{"title": c["title"], "section": c["section"], "url": c["url"]} for c in chunks]

    def events():
        yield _event("sources", {"universe": universe, "sources": sources, "cached": False})
        # 3. Daily cap: searching is local and free, so visitors still get the sources.
        if not guard.take_daily_llm_call():
            yield _event("error", {"message": DAILY_CAP_MESSAGE})
            yield _event("done", {})
            return
        answer = []
        try:
            for text in pipeline.generate.answer_stream(q.question, chunks, universe):
                answer.append(text)
                yield _event("token", {"text": text})
        except LLMUnavailable as err:
            yield _event("error", {"message": str(err)})
        else:  # only complete answers are worth replaying
            guard.save_answer(q.question, q.universe, {"universe": universe, "sources": sources, "answer": "".join(answer)})
        yield _event("done", {})

    # A plain (non-async) generator: FastAPI runs it in a worker thread, so a slow
    # LLM answer for one visitor doesn't freeze the server for everyone else.
    return StreamingResponse(events(), media_type="text/event-stream")
