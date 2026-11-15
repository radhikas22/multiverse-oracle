"""The web API: the same pipeline as `oracle ask`, served over HTTP.

POST /ask streams its answer as Server-Sent Events (SSE): a plain HTTP
response that stays open and sends small "event: ... / data: ..." messages,
so the browser can show words as the LLM writes them. Events, in order:

    sources  {"universe": "mcu", "sources": [{title, section, url}, ...]}
    token    {"text": "In the MCU..."}         (many of these)
    error    {"message": "..."}                (only if no LLM could answer)
    done     {}

Run it with `oracle serve`, then open http://localhost:8000/docs to try it.
"""

import json
import threading
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field

from . import config, pipeline
from .generate import LLMUnavailable

UNIVERSES = ("comics", "mcu", "films", "comics-alt")

# Local Qdrant is a folder on disk, not a server, so let one request search at a time.
# Searching takes ~1s; the slow part (the LLM writing) runs outside the lock.
_search_lock = threading.Lock()


@asynccontextmanager
async def lifespan(app: FastAPI):
    # Load the indexes and both models at startup, so the first visitor doesn't wait ~10s.
    with _search_lock:
        pipeline.prepare("warm up", mode=config.DEFAULT_MODE)
    yield
    pipeline.close()


app = FastAPI(title="Multiverse Oracle", lifespan=lifespan)


class Question(BaseModel):
    question: str = Field(min_length=3, max_length=300)
    universe: str | None = Field(default=None, pattern=f"^({'|'.join(UNIVERSES)})$")


def _event(name: str, data: dict) -> str:
    return f"event: {name}\ndata: {json.dumps(data)}\n\n"


@app.get("/health")
def health():
    return {"ok": True, "model": config.ORACLE_MODEL, "mode": config.DEFAULT_MODE}


@app.post("/ask")
def ask(q: Question):
    with _search_lock:
        universe, chunks = pipeline.prepare(q.question, q.universe, mode=config.DEFAULT_MODE)

    def events():
        sources = [{"title": c["title"], "section": c["section"], "url": c["url"]} for c in chunks]
        yield _event("sources", {"universe": universe, "sources": sources})
        try:
            for text in pipeline.generate.answer_stream(q.question, chunks, universe):
                yield _event("token", {"text": text})
        except LLMUnavailable as err:
            yield _event("error", {"message": str(err)})
        yield _event("done", {})

    # A plain (non-async) generator: FastAPI runs it in a worker thread, so a slow
    # LLM answer for one visitor doesn't freeze the server for everyone else.
    return StreamingResponse(events(), media_type="text/event-stream")
