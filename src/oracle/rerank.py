"""Re-order search candidates with a cross-encoder.

The embedding model encodes the question and each chunk *separately*, which
is fast enough to search thousands of chunks. A cross-encoder reads the
question and a chunk *together*, so it judges relevance much more
accurately, but it's too slow to run on everything. So: search cheaply
for 30 candidates, then rerank only those 30 carefully.
"""

from sentence_transformers import CrossEncoder

# bge-reranker-base (~1.1GB, free) ranks narrative wiki text far better than the
# tiny ms-marco-MiniLM-L-6-v2 (~90MB), which put Tony's death scene 13th for
# "How did Tony Stark die in the movies?" (bge: 2nd). It's slower, but only scores 30 chunks.
RERANK_MODEL = "BAAI/bge-reranker-base"

_model = None


def reranker() -> CrossEncoder:
    global _model
    if _model is None:
        _model = CrossEncoder(RERANK_MODEL)
    return _model


def rerank(question: str, chunks: list[dict], k: int = 6) -> list[dict]:
    if not chunks:
        return []
    scores = reranker().predict([(question, c["embed_text"]) for c in chunks])
    ranked = sorted(zip(chunks, scores), key=lambda pair: pair[1], reverse=True)
    return [{**c, "rerank_score": float(s)} for c, s in ranked[:k]]
