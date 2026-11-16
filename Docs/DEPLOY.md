# Running and deploying Multiverse Oracle

## 1. On your Mac (development)
```bash
cd ~/Desktop/projects/MarvelGuide
source .venv/bin/activate          # or prefix each command with `uv run`
oracle serve                       # http://localhost:8000; Ctrl+C to stop
```
Only one `oracle` process can use the local index at a time: stop the server before `oracle ask`, `oracle eval` or `oracle index`.

**After changing the data** (`data/seeds.txt`):
```bash
oracle fetch && oracle parse && oracle chunk   # download and cut the new pages
oracle contextualize                           # search hints for new chunks only (free-tier LLM)
oracle index                                   # rebuild the search index (server stopped)
oracle eval                                    # check retrieval didn't get worse
```

## 2. In Docker (what the server runs)
Needs Docker Desktop running. The image contains the code, both models and the prebuilt index, so run `oracle index` first if the data changed.
```bash
docker build -t oracle .                          # first build ~5–10 min; code-only changes take seconds
docker run --rm -p 7860:7860 --env-file .env oracle
```
Open http://localhost:7860 once it prints `Uvicorn running`. `--env-file .env` passes the API key in at run time; `.dockerignore` keeps `.env` out of the image.

## 3. Hugging Face Space (the live site)
To do. Outline:
1. You create a Hugging Face account and a new **Docker** Space (free CPU).
2. In the Space settings, add `GEMINI_API_KEY` (and `ORACLE_MODEL`, `ORACLE_FALLBACKS`) as **secrets**, never in files.
3. Upload the code plus the gitignored data the image needs: `data/processed/chunks.jsonl`, `data/processed/contexts.jsonl` and `data/index/`.
4. Hugging Face builds the Dockerfile; check the build log, then open the Space on a phone.

## Settings (environment variables)
| Name | Default | What |
|---|---|---|
| `ORACLE_MODEL` | (required) | LLM in LiteLLM format, e.g. a `gemini/...` model |
| `ORACLE_FALLBACKS` | none | comma-separated backup models |
| `GEMINI_API_KEY` | (required for Gemini) | set as a secret |
| `ORACLE_RATE_LIMIT_PER_HOUR` | 10 | new questions per visitor per hour |
| `ORACLE_DAILY_LLM_CAP` | 200 | LLM calls per day, all visitors |
