# Multiverse Oracle

> *Avengers: Doomsday* opens on 18 December 2026, and I had questions. Is Doctor Doom a variant? Which Earth is which? Does anything from *Loki* matter now? Rather than watch 17 years of films in three weeks, I built an AI that answers them, with sources, and keeps the comics and the MCU in separate universes. This way I can walk into Doomsday with no doubts.

**Live:** https://multiverse-oracle-54020698006.us-central1.run.app
(The first visit after a quiet spell can take about a minute while the server wakes up.)

Ask something like *"How did Tony Stark die in the movies?"* or *"Who is Doctor Doom in the comics?"*. The Oracle works out which continuity you mean (Earth-616 comics, Earth-199999 MCU, …), searches 101 wiki pages split into 5,032 passages, and streams back an answer that cites every source.

---

## How it works

```
                 OFFLINE (build the index once)
  seeds.txt ─▶ fetch ─▶ parse ─▶ chunk ─▶ contextualize ─▶ index
              (wiki API) (infobox, (~400 tokens, (LLM adds a   (vectors in Qdrant
                         sections,  50 overlap)  one-line hint)  + BM25 keywords)
                         universe)

                 ONLINE (each question)
  question ─▶ guards ─▶ router ─▶ hybrid search ─▶ rerank ─▶ LLM ─▶ streamed answer
            (cache, rate  (which     (vectors + BM25,  (cross-encoder,  (Gemini via    + sources
             limit, daily universe?)  fused with RRF)   30 → 6)          LiteLLM)
             cap)
```

## Concepts used

| Concept | Where it shows up |
|---|---|
| **RAG** (retrieval-augmented generation) | The LLM answers only from passages it was given, and cites them |
| **Chunking** | Pages split into ~400-token passages with 50 tokens of overlap, each carrying a `Title \| Section \| Universe` header |
| **Contextual retrieval** | An LLM writes a one-line summary of where each passage fits in its page, so passages make sense on their own |
| **Embeddings and vector search** | `bge-small-en-v1.5` vectors stored in Qdrant |
| **Keyword search (BM25)** | Catches exact names and terms that vector search misses |
| **Hybrid search with RRF** | The two result lists are merged by reciprocal rank fusion, score = Σ 1/(60 + rank) |
| **Reranking** | The `bge-reranker-base` cross-encoder rereads the top 30 passages together with the question and keeps the best 6 |
| **Metadata filtering / routing** | A rule-based router detects the universe, and search is limited to it, so MCU questions never get comics answers |
| **Evaluation** | A 48-question gold set scored with hit@5 and MRR, comparing each retrieval mode (below) |
| **LLM gateway and fallbacks** | LiteLLM: one config line switches between Gemini, Groq, Ollama or Claude, with automatic fallbacks |
| **Streaming** | FastAPI Server-Sent Events, so the answer appears word by word |
| **Cost and abuse guards** | Answer cache (expires after 7 days or when the index is rebuilt), 10 new questions per visitor per hour, 200 LLM calls per day |
| **Safe rendering** | Model output is inserted as text, never as HTML, so it can't run scripts on the page |
| **Containers and cloud** | A single Docker image (non-root, CPU-only PyTorch, models included) on Google Cloud Run, with the API key in Secret Manager |

## Results

Retrieval on 48 hand-written questions (did the right page appear in the top 5, and how high):

| Mode | hit@5 | MRR |
|---|---|---|
| Vector only | 88% | 0.79 |
| Keyword (BM25) only | 73% | 0.63 |
| Hybrid (RRF) | 92% | 0.78 |
| **Hybrid + reranker** | **96%** | **0.82** |

Each layer had to earn its place. The reranker added 4 points of hit@5 over hybrid search alone.

## Stack

Python 3.12 · uv · mwparserfromhell · sentence-transformers · Qdrant · rank-bm25 · LiteLLM · Gemini · FastAPI · Docker · Google Cloud Run · Secret Manager

## Run it yourself

```bash
uv sync
cp .example.env .env           # then add your own free Gemini API key
uv run oracle fetch && uv run oracle parse && uv run oracle chunk
uv run oracle contextualize && uv run oracle index
uv run oracle eval             # retrieval scores
uv run oracle ask "Who is Kang?"
uv run oracle serve            # http://localhost:8000
```

To deploy to Cloud Run, see `deploy/cloudrun.sh`. Design notes, decisions and progress are in [`Docs/`](Docs/).

## Data and credits

Text comes from the Marvel Database and Marvel Cinematic Universe wikis on Fandom, under CC BY-SA. The page shows official trailers as YouTube embeds only. No Marvel images or footage are hosted here. This is a fan project and is not affiliated with Marvel or Disney.
