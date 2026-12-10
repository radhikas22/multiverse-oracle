# Multiverse Oracle as one container: the web page, the API, both models and the search index.
# Deployed on Google Cloud Run (deploy/cloudrun.sh); runs anywhere Docker does.
#
#   docker build -t oracle .
#   docker run -p 7860:7860 --env-file .env oracle      # then open http://localhost:7860
#
# Layers go from least to most often changed, so a code edit rebuilds in seconds
# instead of re-downloading ~2 GB of libraries and models.

FROM python:3.12-slim

# uv, pinned, copied from its official image.
COPY --from=ghcr.io/astral-sh/uv:0.13.6 /uv /usr/local/bin/uv

# Hugging Face Spaces run containers as user 1000; never run the app as root.
RUN useradd -m -u 1000 user
USER user
ENV HOME=/home/user \
    PATH=/home/user/app/.venv/bin:$PATH \
    HF_HOME=/home/user/.cache/huggingface \
    UV_COMPILE_BYTECODE=1 \
    UV_LINK_MODE=copy \
    UV_NO_CACHE=1
# (UV_NO_CACHE: uv normally keeps a copy of every downloaded package for next time;
#  inside an image that's 1.2 GB of duplicates nobody reuses.)
# Made as `user` before anything else, so the app can write its cache database here.
RUN mkdir -p /home/user/app/data/state
WORKDIR /home/user/app

# 1. Libraries, exactly as locked in uv.lock (CPU-only torch on Linux).
COPY --chown=user pyproject.toml uv.lock ./
RUN uv sync --frozen --no-dev --no-install-project

# 2. Both models, downloaded once at build time instead of on every start.
#    Names match EMBED_MODEL in index.py and RERANK_MODEL in rerank.py.
RUN python -c "from sentence_transformers import SentenceTransformer, CrossEncoder; \
SentenceTransformer('BAAI/bge-small-en-v1.5'); CrossEncoder('BAAI/bge-reranker-base')"

# 3. The prebuilt search index and the chunks it points into (built locally with `oracle index`).
COPY --chown=user data/processed/chunks.jsonl data/processed/contexts.jsonl data/processed/
COPY --chown=user data/index data/index

# 4. The code, last: it changes most often.
COPY --chown=user src src
RUN uv sync --frozen --no-dev

# HF_HUB_OFFLINE: the models are already here, so don't ask the Hub for updates at start-up.
# FORWARDED_ALLOW_IPS: behind the host's proxy every request arrives from the proxy's address;
# trusting its X-Forwarded-For header gives the per-visitor rate limit the visitor's real IP.
# OMP_NUM_THREADS / MKL_NUM_THREADS: PyTorch sizes its thread pool from the machine's cores,
# not the 1 CPU the container is given, and many threads fighting over one CPU made the
# reranker ~20x slower on Cloud Run. One thread per CPU we actually get.
ENV HF_HUB_OFFLINE=1 \
    FORWARDED_ALLOW_IPS="*" \
    OMP_NUM_THREADS=1 \
    MKL_NUM_THREADS=1

EXPOSE 7860
# 0.0.0.0, not 127.0.0.1: inside a container, "localhost" is unreachable from outside.
CMD ["uvicorn", "oracle.api:app", "--host", "0.0.0.0", "--port", "7860"]
