"""Build two search indexes over the chunks.

1. Vector index (Qdrant): finds chunks with similar *meaning*, even when the
   words differ ("Doom's childhood" matches "Early Life ... born in Latveria").
2. Keyword index (BM25): finds chunks containing the exact *words*. Better for
   names and rare terms ("Rabum Alal", "Earth-828") that embeddings can blur.

retrieve.py combines both ("hybrid search").
"""

import json
import pickle
import re

import Stemmer
from qdrant_client import QdrantClient, models
from sentence_transformers import SentenceTransformer

from . import config

EMBED_MODEL = "BAAI/bge-small-en-v1.5"  # small (130MB), free, runs on a laptop; 384-number vectors
COLLECTION = "marvel"
QDRANT_PATH = config.INDEX_DIR / "qdrant"
BM25_PATH = config.INDEX_DIR / "bm25.pkl"

# bge models work best when *questions* (not documents) get this instruction prefix.
QUERY_PREFIX = "Represent this sentence for searching relevant passages: "

_TOKEN = re.compile(r"[a-z0-9]+(?:-[a-z0-9]+)*")
_STEMMER = Stemmer.Stemmer("english")


def tokenize(text: str) -> list[str]:
    """Lowercase, stemmed words; keeps 'earth-616' and 'x-men' as single tokens.

    Stemming cuts words to their root so 'die', 'died' and 'dying' all become
    'die'. Without it, BM25 can't match "How did Tony die?" to "Tony had died".
    """
    return _STEMMER.stemWords(_TOKEN.findall(text.lower()))


_model = None


def embedder() -> SentenceTransformer:
    """Load the embedding model once and reuse it."""
    global _model
    if _model is None:
        _model = SentenceTransformer(EMBED_MODEL)
    return _model


def qdrant() -> QdrantClient:
    # Local mode stores everything in a folder. Later, QdrantClient(url=..., api_key=...)
    # points the same code at Qdrant Cloud.
    try:
        return QdrantClient(path=str(QDRANT_PATH))
    except RuntimeError as err:
        if "already accessed" not in str(err):
            raise
        # Local mode allows one process at a time; a Qdrant server or Qdrant Cloud allows many.
        raise RuntimeError(
            "The local search index is in use by another oracle process (often a running "
            "`oracle serve`). Stop it with Ctrl+C in its terminal, then try again."
        ) from None


def load_chunks(with_context: bool = True) -> list[dict]:
    """All chunks. With context, each chunk's search hint from contextualize.py
    goes between its header line and its text, so both indexes search it."""
    with (config.PROCESSED_DIR / "chunks.jsonl").open() as f:
        chunks = [json.loads(line) for line in f]
    if with_context:
        from .contextualize import load_contexts

        contexts = load_contexts()
        for c in chunks:
            if c["id"] in contexts:
                header, _, body = c["embed_text"].partition("\n")
                c["embed_text"] = f"{header}\nContext: {contexts[c['id']]}\n{body}"
    return chunks


def build(batch_size: int = 64) -> dict:
    chunks = load_chunks()
    config.INDEX_DIR.mkdir(parents=True, exist_ok=True)

    # --- 1. Vectors ---
    vectors = embedder().encode(
        [c["embed_text"] for c in chunks],
        batch_size=batch_size,
        normalize_embeddings=True,  # unit length, so cosine similarity = dot product
        show_progress_bar=True,
    )
    client = qdrant()
    if client.collection_exists(COLLECTION):
        client.delete_collection(COLLECTION)
    client.create_collection(
        COLLECTION,
        vectors_config=models.VectorParams(size=vectors.shape[1], distance=models.Distance.COSINE),
    )
    client.upload_points(
        COLLECTION,
        points=[
            models.PointStruct(id=i, vector=vec.tolist(), payload={k: v for k, v in c.items() if k != "embed_text"})
            for i, (c, vec) in enumerate(zip(chunks, vectors))
        ],
        batch_size=256,
    )
    client.close()

    # --- 2. Keywords ---
    # Store tokenized text; BM25 statistics are cheap to recompute when loading.
    with BM25_PATH.open("wb") as f:
        pickle.dump({"ids": list(range(len(chunks))), "tokens": [tokenize(c["embed_text"]) for c in chunks]}, f)

    return {"chunks": len(chunks), "dimensions": int(vectors.shape[1])}
