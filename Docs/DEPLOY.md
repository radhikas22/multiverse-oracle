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

## 2. In Docker (the same image Cloud Run runs)
Needs Docker Desktop running. The image contains the code, both models and the prebuilt index, so run `oracle index` first if the data changed.
```bash
docker build -t oracle .                          # first build ~5–10 min; code-only changes take seconds
docker run --rm -p 7860:7860 --env-file .env oracle
```
Open http://localhost:7860 once it prints `Uvicorn running`. `--env-file .env` passes the API key in at run time; `.dockerignore` keeps `.env` out of the image.

## 3. Google Cloud Run (the live site)
Live at https://multiverse-oracle-54020698006.us-central1.run.app. Deploys run from your Mac with `./deploy/cloudrun.sh`.

**How a deploy works:**
- `gcloud run deploy --source .` uploads the code and data (about 50 MB, filtered by `.gcloudignore`).
- **Cloud Build** builds the Dockerfile on Google's Intel machines and stores the image in Artifact Registry.
- Cloud Run starts it.
- The Gemini key comes from **Secret Manager**, never from a file.
- `ORACLE_MODEL` and `ORACLE_FALLBACKS` are read from your `.env`.

### One-time setup
1. Install the Google Cloud CLI (`brew install --cask gcloud-cli`), run `gcloud init`, and choose the project that has billing enabled. Turn on a **budget alert** in the billing console before the first deploy.
2. Turn on the services:
   ```bash
   gcloud services enable run.googleapis.com cloudbuild.googleapis.com artifactregistry.googleapis.com secretmanager.googleapis.com
   ```
3. Store the API key as a secret. This pipes it straight from `.env`, so it is never shown on screen:
   ```bash
   grep '^GEMINI_API_KEY=' .env | cut -d= -f2- | tr -d '\n' | gcloud secrets create gemini-api-key --data-file=-
   ```
4. Let the default compute service account read the secret and run builds (`PROJECT_NUMBER` from `gcloud projects list`):
   ```bash
   SA=PROJECT_NUMBER-compute@developer.gserviceaccount.com
   gcloud secrets add-iam-policy-binding gemini-api-key --member=serviceAccount:$SA --role=roles/secretmanager.secretAccessor
   gcloud projects add-iam-policy-binding PROJECT_ID --member=serviceAccount:$SA --role=roles/run.builder
   ```

### Deploy
```bash
./deploy/cloudrun.sh      # first build ~10 min; ends with "Service URL: ..."
```
The script refuses to run if the index files are missing. The settings, with the reason for each written in the script:

| Flag | Why |
|---|---|
| `--max-instances 1` | One copy of the app, so the cache, rate limit and daily cap (all kept inside the app) see every visitor. It also caps the bill. |
| `--min-instances 0` | The app sleeps when idle, so it costs nothing. The first visit afterwards waits for a cold start. |
| `--memory 4Gi` | PyTorch, both models and the index used 2,077 MiB at start-up; 2 GiB crashed. |
| `--cpu-boost` | Extra CPU while starting, so the models load faster. |
| `--timeout 300` | Streamed answers aren't cut off. |

### Keep it warm (Cloud Scheduler)
A Cloud Scheduler job calls `/health` every 10 minutes so the app rarely sleeps. A cold start still takes about 70 s, and Cloud Run gives up on visitors' requests long before that.
```bash
gcloud services enable cloudscheduler.googleapis.com
gcloud scheduler jobs create http oracle-keep-warm --location us-central1 --schedule "*/10 * * * *" --uri https://multiverse-oracle-54020698006.us-central1.run.app/health --http-method GET --attempt-deadline 180s
gcloud scheduler jobs describe oracle-keep-warm --location us-central1 --format='value(state,lastAttemptTime,status)'   # check
gcloud scheduler jobs pause oracle-keep-warm --location us-central1                                                      # turn it off
```
`/health` never calls the LLM and isn't rate-limited. Each ping takes milliseconds of billed server time, and Scheduler gives 3 free jobs per billing account.

### Checking it
```bash
curl https://multiverse-oracle-54020698006.us-central1.run.app/health
gcloud logging read 'resource.type="cloud_run_revision" AND resource.labels.service_name="multiverse-oracle" AND (textPayload:"Oracle ready" OR textPayload:"search took")' --limit 5 --format='value(timestamp,textPayload)'
```
`Oracle ready: … loaded in Xs` shows how long start-up took, and `search took Xs` is logged for each question.

### Troubleshooting
| Symptom | Cause | Fix |
|---|---|---|
| Deploy fails: `storage.objects.get` denied | The build's service account can't read the uploaded source | The `roles/run.builder` binding in setup step 4 |
| "Container failed to start and listen on the port" | Out of memory at start-up | Check `gcloud logging read` for "Memory limit exceeded"; raise `--memory` |
| "Rate exceeded" (429) or 500 on the first visit | Cloud Run's own error: requests waited too long during a cold start, with no second instance to take them | The keep-warm job above prevents most cold starts; `--min-instances 1` removes them entirely but costs money around the clock |

## Settings (environment variables)
| Name | Default | What |
|---|---|---|
| `ORACLE_MODEL` | (required) | LLM in LiteLLM format, e.g. a `gemini/...` model |
| `ORACLE_FALLBACKS` | none | comma-separated backup models |
| `GEMINI_API_KEY` | (required for Gemini) | Secret Manager on Cloud Run; `.env` locally |
| `ORACLE_RATE_LIMIT_PER_HOUR` | 10 | new questions per visitor per hour |
| `ORACLE_DAILY_LLM_CAP` | 200 | LLM calls per day, all visitors |
