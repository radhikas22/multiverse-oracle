#!/usr/bin/env bash
# Deploy the Oracle to Google Cloud Run. Run from anywhere: ./deploy/cloudrun.sh
#
# Google Cloud Build builds the Dockerfile on Google's machines (Intel, as Cloud Run
# needs), so only the ~50 MB of code and data is uploaded, not the 3 GB image.
# First-time setup (account, budget alert, the API-key secret) is in Docs/DEPLOY.md.
set -euo pipefail
cd "$(dirname "$0")/.."

SERVICE=multiverse-oracle
REGION=us-central1  # a region in Cloud Run's free tier

# The image carries the prebuilt index, so it must exist (run `oracle index` after data changes).
for f in data/index/bm25.pkl data/processed/chunks.jsonl data/processed/contexts.jsonl; do
  [[ -e $f ]] || { echo "Missing $f: run the oracle pipeline first (Docs/DEPLOY.md)."; exit 1; }
done

# Non-secret settings come from .env. The API key does NOT: it lives in Secret Manager.
setting() { grep -E "^$1=" .env | tail -1 | cut -d= -f2- || true; }
env_file=$(mktemp)
trap 'rm -f "$env_file"' EXIT
echo "ORACLE_MODEL: \"$(setting ORACLE_MODEL)\"" >> "$env_file"
fallbacks=$(setting ORACLE_FALLBACKS)
[[ -n $fallbacks ]] && echo "ORACLE_FALLBACKS: \"$fallbacks\"" >> "$env_file"

# --max-instances 1: one copy of the app, so the rate limit, cache and daily cap
#   (all kept inside the app) see every visitor; it also caps the bill.
# --memory 4Gi: PyTorch, both models and the index passed 2 GiB at start-up on the
#   first deploy (2077 MiB), so 2Gi crashed. 4Gi is the most Cloud Run allows with 1 CPU.
# --cpu-boost: extra CPU while starting, so a cold start loads the models faster.
# --timeout 300: answers stream for a while; don't cut them off.
gcloud run deploy "$SERVICE" \
  --source . \
  --region "$REGION" \
  --port 7860 \
  --memory 4Gi --cpu 1 --cpu-boost \
  --min-instances 0 --max-instances 1 \
  --concurrency 20 --timeout 300 \
  --allow-unauthenticated \
  --env-vars-file "$env_file" \
  --set-secrets GEMINI_API_KEY=gemini-api-key:latest
