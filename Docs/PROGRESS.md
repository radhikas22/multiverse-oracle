# Progress: Multiverse Oracle

Where Project 1 stands against [PLAN.md](PLAN.md). Updated 2026-12-10.
Live at https://multiverse-oracle-54020698006.us-central1.run.app (*Avengers: Doomsday* opens Dec 18).

| Milestone | Status |
|---|---|
| M0 Setup | Done |
| M1 Ingest | Done |
| M2 Retrieve + answer | Done |
| M3 Web app + safe hosting | Live on Google Cloud Run; phone and rate-limit checks left |
| M4 Knowledge graph (Neo4j) | Not started |
| M5 Scale + polish | Not started |

## M0–M2: the RAG pipeline (Oct 31 – Nov 1)
- 111 wiki pages → 5,032 chunks, each with an LLM-written search hint (contextual retrieval).
- Hybrid search (bge-small vectors + BM25, fused with RRF), then bge-reranker-base.
- Retrieval eval, 48 questions (`oracle eval`):

  | Mode | hit@5 | MRR |
  |---|---|---|
  | vector | 88% | 0.79 |
  | keyword | 73% | 0.63 |
  | hybrid | 92% | 0.78 |
  | **rerank (default)** | **96%** | **0.82** |

  Router picks the right universe for 100% of them. Known misses: "How was Vision created in the MCU?" and "What happened to Magneto as a child in the comics?".

## M3: web app + safe hosting (Nov 15 – Dec 2)
Done:
- FastAPI streaming API: `POST /ask` (SSE), `GET /realities`, `GET /health`.
- Quota protection: answer cache (expires after 7 days or on an index rebuild), 10 new questions per visitor per hour, 200 LLM calls per day in total.
- The page: official trailers behind a live, streaming Oracle; realities browser; Doomsday catch-up.
- Doctor Doom coverage: the MCU's Doom (Earth-828) and the *Avengers: Doomsday* film page.
- Dockerfile with the index and models inside the image; CPU-only torch; real visitor IP behind a proxy.

To do:
- [x] Test the image locally (`docker build` / `docker run`, see [DEPLOY.md](DEPLOY.md)): works; image 4.76 GB on disk.
- [x] Deploy to Google Cloud Run (moved from Hugging Face Spaces, see DECISIONS.md #14): `deploy/cloudrun.sh`, key in Secret Manager.
- [x] Cold start: the first deploy took ~2 min to start and Cloud Run answered "Rate exceeded" meanwhile. PyTorch now uses one thread and the warm-up only loads the models (3.5 s locally); timings are logged. Not yet confirmed on Cloud Run.
- [x] Keep-warm ping: Cloud Scheduler calls `/health` every 10 minutes (DECISIONS.md #16). App start-up on Cloud Run: 18 s, down from 73 s.
- [ ] Budget alert on the billing account.
- [ ] Phone check on the live URL; the 11th new question in an hour gets rate-limited.
- [ ] Precompute answers for the top questions.

## Ideas parked for later
- **Confidence score + web fallback:** when the best reranker score is low, answer from Wikipedia instead, clearly labelled. Right pages score 0.96–0.99, which gives a threshold to measure against.
- Look into the two eval misses (Vision, Magneto).

## Commits
| Date | Commit | What |
|---|---|---|
| Oct 31 | c113458 | Fetch and parse Marvel wiki pages |
| Oct 31 | 59ba302 | Chunk pages and build vector + keyword indexes |
| Oct 31 | 2eb3be7 | Hybrid search, reranking, universe routing, cited answers |
| Oct 31 | 6dd46d6 | Retrieval eval; hybrid search the default |
| Nov 1 | 9ffe9d1 | Contextual retrieval; reranking the default |
| Nov 15 | e66798f | Streaming web API; clear error when the index is locked |
| Nov 15 | 0bc5bff | Answer cache, per-visitor limit, daily cap |
| Nov 15 | 357bbc2 | The page: official trailers behind a live Oracle |
| Nov 16 | a584ec7 | Index the MCU's Doom and the Doomsday film pages |
| Nov 16 | 8a3fd22 | Oracle on the page, not in a box; stale answers expire |
| Nov 16 | d72f83c | Package the Oracle as one Docker image |
| Nov 18 | ff26646 | Plans moved into Docs; progress, decisions and deployment recorded |
| Dec 10 | 7b8c366 | Deploy to Cloud Run, faster start-up, README |
