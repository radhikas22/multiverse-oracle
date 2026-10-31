# Project 1 — Multiverse Oracle: Implementation Plan

## Context
This is the first portfolio project from the roadmap (kept below as an appendix). It's a Marvel Q&A app that **knows which universe it's talking about**: comics Earth-616 vs MCU Earth-199999 vs others. It answers with citations, combining hybrid RAG with a Neo4j knowledge graph. Target: live on the web by about Nov 21, before *Avengers: Doomsday* (Dec 18). It has to run on free tiers and must not drain your $3.70 API credit when strangers use it.

Project folder: `/Users/radhika/Desktop/projects/MarvelGuide` (empty, no git yet).

## Key design decisions
- **Single data source to start: the Marvel Database wiki** (marvel.fandom.com) via its MediaWiki API. Its page titles already carry the universe, e.g. `Victor von Doom (Earth-616)` and `Victor von Doom (Earth-199999)`, so continuity tagging comes free. Its character template has structured fields (`Aliases`, `Affiliation`, `Relatives`, `Universe`, `Powers`, `History`…) that become the knowledge graph with **no LLM extraction cost**. Content is CC-BY-SA: every answer links its source pages.
- **Polite fetching:** batch 50 titles per API call, about 1 request/sec, a descriptive User-Agent, and raw JSON cached on disk so pages are never fetched twice.
- **Python 3.12 via `uv`.** The system has Python 3.14, which ML libraries (torch, onnxruntime) may not fully support yet. Install uv with `brew install uv`.
- **Local, free models for retrieval:**
  - embeddings: `BAAI/bge-small-en-v1.5` (sentence-transformers)
  - reranker: `cross-encoder/ms-marco-MiniLM-L-6-v2`
  - keyword search: BM25 (`rank-bm25`)
- **Vector DB: Qdrant** in local on-disk mode for development. The same client code points at Qdrant Cloud's free tier when deployed.
- **LLM through LiteLLM** with the model set by `ORACLE_MODEL` in `.env`, e.g.:
  - `gemini/...` (free tier, recommended for development)
  - `groq/...`
  - `ollama/...`
  - `anthropic/claude-haiku-...` (use your $3.70 sparingly)
  
  Retrieval and its evaluation need **no LLM at all**, so most of the work costs $0.
- **Graph: Neo4j**, run locally via Neo4j Desktop or straight on the AuraDB Free tier (no Docker on this Mac).
- **Serving:** FastAPI backend plus one static HTML/JS chat page, packaged in one Dockerfile and deployed as a **Hugging Face Docker Space** (free CPU tier).

## Repo layout
```
MarvelGuide/
  README.md  pyproject.toml  .env.example  .gitignore  Dockerfile
  docs/ROADMAP.md  docs/PLAN.md        ← this plan + roadmap, saved first
  data/seeds.txt                       ← curated ~250 page titles (Doomsday-relevant first)
  data/raw/ data/processed/            ← gitignored caches
  src/oracle/
    config.py       settings from .env
    realities.py    "(Earth-199999)" → {code, label:"MCU"}; alias table
    fetch.py        MediaWiki batch fetch + disk cache (+ category expansion later)
    parse.py        wikitext → infobox facts + named sections (mwparserfromhell)
    chunk.py        section chunks ~400 tokens, 50 overlap, header "Title | Section | Universe"
    index.py        embed → Qdrant (payload: title, section, reality, url) + BM25 pickle
    retrieve.py     hybrid search (vector + BM25, reciprocal-rank fusion) + reality filter
    rerank.py       cross-encoder top-30 → top-6
    router.py       detect universe/intent (rules first; small LLM JSON router later)
    generate.py     LiteLLM call, cited-answer prompt, streaming
    pipeline.py     ask(question, universe=None) → answer + sources
    graph/build.py  infobox → Neo4j (Character, Team, Reality; MEMBER_OF, RELATIVE_OF, VARIANT_OF, FROM_REALITY)
    graph/query.py  entity-anchored 1–2 hop expansion + guarded read-only text-to-Cypher
    api.py          FastAPI: POST /ask (SSE stream), GET /health; rate limit + answer cache
    static/index.html  chat UI with universe toggle + source cards
    cli.py          `oracle ingest|index|ask|eval|graph`
  eval/questions.jsonl   ~40 Qs: question, expected_titles, universe, type (fact/list/relationship)
  eval/run_eval.py       hit@5, MRR per pipeline variant; optional LLM-judge faithfulness
  tests/                 parse, realities, chunk, retrieve smoke tests (pytest)
```

## Milestones
**M0 Setup (today)**
- Save `docs/PLAN.md` + `docs/ROADMAP.md` in the folder.
- `git init`, install uv, create a Python 3.12 venv, set up `pyproject.toml`, `.env.example` and `.gitignore`.

**M1 Ingest (today)**
- Write `seeds.txt`: Doom variants, the Avengers, Fantastic Four, X-Men, Thunderbolts, key events (Secret Wars, Infinity Gauntlet) and key items, across Earth-616 and Earth-199999.
- Fetch the pages, parse them, and chunk them into `data/processed/chunks.jsonl`.
- Unit-test the parser on 3 saved pages.

**M2 Retrieve + answer (today/tomorrow)**
- Build the index: Qdrant + BM25.
- Search: hybrid retrieval with fusion → rerank → universe filter.
- `oracle ask "..."` prints a cited answer.
- Write `eval/questions.jsonl` and report hit@5 / MRR for three variants: vector only, hybrid, and hybrid + rerank. This first comparison table is your first post.

**M3 Web app + safe hosting (week 2)**
- FastAPI SSE endpoint and chat UI with a universe toggle and source cards.
- Cost protection:
  - per-IP rate limit (e.g. 10/hour)
  - SQLite answer cache
  - daily global LLM cap → friendly "demo limit reached" message
  - precomputed answers for the top questions
- Dockerfile → HF Space.
- Qdrant Cloud free tier for the hosted index.

**M4 Knowledge graph (week 3)**
- Build Neo4j from the infobox fields, with alias resolution and VARIANT_OF links between the same character's versions across universes.
- Router: list/relationship questions go to the graph (Cypher), narrative questions go to text RAG; mixed questions use both.
- Extend the eval with relationship and list questions and compare "RAG vs GraphRAG". That comparison is the second post.

**M5 Scale + polish (week 3–4)**
- Expand to roughly 3–5k pages via category members (characters, teams, events).
- Optional Langfuse tracing through a LiteLLM callback.
- README with an architecture diagram, demo GIF and eval tables; then launch posts.

## Verification
- `pytest` passes: the parser extracts universe, aliases and sections from saved sample pages.
- `oracle eval` prints hit@5 / MRR per variant. Target hybrid + rerank ≥ 0.8 hit@5 on the seed set.
- Manual: `oracle ask "Who is Doctor Doom in the comics?"` vs `--universe mcu` gives different, correctly labelled, cited answers. An off-topic or unknown question gets "I don't know".
- M3: `curl` the `/ask` stream locally, then load the HF Space URL on a phone. The 11th request in an hour from one IP gets rate-limited.
- M4: "Which X-Men have also been Avengers?" returns a graph-backed list with sources.

## What you'll need to provide
- A free **Gemini API key** (aistudio.google.com) or **Groq key** in `.env` before the first `oracle ask`. Everything before that runs without keys.
- Later, at M3/M4: free Hugging Face, Qdrant Cloud and Neo4j AuraDB accounts. You'll create those yourself; I won't sign up for anything.
