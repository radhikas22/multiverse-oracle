# Decisions: Multiverse Oracle

Choices made while building, especially where we changed [PLAN.md](PLAN.md), and why.
Newest last. Each one names what would make us revisit it.

## Retrieval

**1. Reranker: bge-reranker-base, not ms-marco-MiniLM-L-6-v2** (Oct 31)
The plan's tiny reranker ranked Tony Stark's death scene 13th for "How did Tony Stark die in the movies?"; bge-reranker-base ranks it 2nd. It's ~1.1 GB instead of ~90 MB, but only scores 30 candidates per question.

**2. Contextual retrieval (not in the plan)** (Nov 1)
Chunks cut from the middle of a section often never name their event (Tony's death chunk says the surge "proves fatal", never "death" or "Endgame"). An LLM writes one search hint per chunk; it's added to the text we *search*, while answers still quote only the wiki. Cost: ~400 free-tier Gemini calls, once.

**3. Rerank is the default search mode** (Nov 1)
With contextual hints, rerank reaches 96% hit@5 against hybrid's 91%. It also fixed the Black Widow answer ("sacrificed" never matched "died" by keywords).

**4. Universe filters** (Oct 31)
"Concept" pages (Multiverse, Infinity Stones, film pages) have universe `other` and are searched for every question. Alternate comic realities (`comics-alt`) are searched with `comics`.

## Data coverage

**5. Fix coverage before adding a confidence score** (Nov 16)
"Who is Doctor Doom before *Avengers: Doomsday*?" got "no information". The cause was missing data, not an unsure model: the wiki files Robert Downey Jr.'s Doom under **Earth-828**, which we had never fetched. Adding 14 pages (Doom, cast members, five film pages) fixed it. Film pages ("Film Template") are parsed, and their `Cast` and `Plot` fields are searchable.
*Revisit:* questions about things the wiki doesn't cover → the confidence score + Wikipedia fallback in PROGRESS.md.

## Protecting the free LLM quota

**6. Three layers, cheapest first** (Nov 15)
1. Answer cache (SQLite): repeated questions cost nothing.
2. 10 new questions per visitor per hour: best-effort only, since IPs can be shared or faked.
3. 200 LLM calls per day across everyone: the real backstop. After it, visitors still get the relevant sources, just no written answer.

**7. Cached answers expire when the index is rebuilt** (Nov 16)
New pages can change the right answer. A wrong Doom answer was cached and would have replayed for a week after the fix.

## The page

**8. No hosted Marvel images** (Nov 15)
Copyright: the page embeds official trailers from YouTube (muted, looping) and uses NASA public-domain photos. No Marvel stills, posters or fan art are stored on our site.

**9. The Oracle sits on the page, not in a chat box** (Nov 16)
It looked like a generic chatbot. The question and answer now use the page's headline type, citations are footnotes, and the LLM's markdown renders as italics and bullets. Answers are always added as text, never HTML.

## Deployment

**10. The search index ships inside the Docker image, not on Qdrant Cloud** (Nov 16)
The index is small (5,032 vectors, 28 MB) and the server is one process, so local Qdrant's one-process limit never applies. This means no extra account, no network hop per search and nothing to keep in sync.
*Revisit:* several server processes, or a much bigger index (M5).

**11. CPU-only PyTorch on Linux** (Nov 16)
The default Linux build bundles ~3 GB of NVIDIA libraries that a CPU-only server can never use. `pyproject.toml` takes torch from PyTorch's CPU index on Linux only; Macs keep the normal build.

**12. The visitor's real IP comes from the proxy's header** (Nov 16)
On the hosting platform every request arrives via a proxy. `FORWARDED_ALLOW_IPS="*"` makes uvicorn read the real IP from `X-Forwarded-For`. A visitor can fake that header to dodge the per-IP limit; the daily cap still holds.

**13. Container state resets on restart** (Nov 16)
The answer cache and the daily counter live in the container, so a restart (including Cloud Run scaling to zero) clears them. Acceptable for a demo; a managed database would keep them.

**14. Google Cloud Run instead of a Hugging Face Space** (Nov 18)
A Google Cloud free trial ($300 credit) was available, and Cloud Run builds the same Dockerfile, keeps the key in Secret Manager and scales to zero when idle. Settings: one instance at most (the in-app cache and limits must see every visitor, and it caps the bill), 4 GiB (2 GiB ran out of memory at start-up).
*Revisit:* when the trial credit ends, compare the monthly bill against a free Hugging Face Space.

**15. Faster cold start: one PyTorch thread, small warm-up** (Dec 2)
Waking from zero took ~2 minutes: about 50 s fetching and booting the image, then 65 s for a warm-up question. The reranker scoring 30 passages took 1.2 s on a Mac but 65 s on Cloud Run's single CPU, most likely because PyTorch sized its thread pool from the host's cores. Fix: `OMP_NUM_THREADS=1` in the Dockerfile, and the warm-up now only loads the models (3.5 s locally). Visitors who arrive during a cold start still wait while the image loads.
*Revisit:* if the logged start-up or search times stay high, shrink the image or keep one instance warm (`--min-instances 1`, paid).

**16. A keep-warm ping instead of an always-on instance** (Dec 10)
After decision 15, start-up inside the app took 18 s on Cloud Run (it used to take 73 s). Booting the 4.7 GB image still took about 53 s, so the first visitor after a quiet spell still got "Server Error". A Cloud Scheduler job now calls `/health` every 10 minutes. Requests are billed only while they run, so a ping costs almost nothing, unlike `--min-instances 1`, which bills an idle 4 GiB instance around the clock. Google doesn't promise to keep an idle instance, so a rare cold start can still happen.
*Revisit:* if cold starts still show up in the logs, shrink the image (ONNX Runtime instead of PyTorch, a quantized reranker).
