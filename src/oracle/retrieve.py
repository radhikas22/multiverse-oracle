"""Find the chunks most likely to answer a question.

Pipeline:  question ─┬─ vector search (meaning) ─┐
                     └─ BM25 search (keywords) ──┴─ fuse rankings ─→ rerank ─→ top chunks

Both searches respect the universe filter, so an MCU question never
retrieves comics pages (and vice versa).
"""

import pickle

import numpy as np
from qdrant_client import models
from rank_bm25 import BM25Okapi

from . import index

CANDIDATES = 30  # how many results each search method contributes
RRF_K = 60       # standard constant for reciprocal rank fusion
# Chosen by `oracle eval`: hybrid scored 91% hit@5 vs rerank 89% on 46 questions,
# and skips loading the 1.1GB reranker. Re-check when the eval set grows.
DEFAULT_MODE = "hybrid"

# "Concept" pages (Multiverse, Infinity Stones...) have no single universe;
# they are useful context for any filter.
ALWAYS_INCLUDE = {"other"}
# Alternate comic realities (Kang's Earth-6311, Ultimate Earth-1610...) are still
# comics, so "in the comics" should search them too.
ALSO_INCLUDE = {"comics": {"comics-alt"}}


def allowed_universes(universe: str) -> list[str]:
    return [universe, *ALSO_INCLUDE.get(universe, ()), *ALWAYS_INCLUDE]


class Retriever:
    def __init__(self):
        self.chunks = index.load_chunks()  # position in this list == Qdrant point id
        self.client = index.qdrant()
        with index.BM25_PATH.open("rb") as f:
            self.bm25 = BM25Okapi(pickle.load(f)["tokens"])
        self.universes = np.array([c["universe"] for c in self.chunks])

    def close(self):
        self.client.close()

    # --- the two search methods -------------------------------------------

    def vector_search(self, question: str, universe: str | None = None, k: int = CANDIDATES) -> list[int]:
        vec = index.embedder().encode(index.QUERY_PREFIX + question, normalize_embeddings=True).tolist()
        flt = None
        if universe:
            allowed = allowed_universes(universe)
            flt = models.Filter(must=[models.FieldCondition(key="universe", match=models.MatchAny(any=allowed))])
        points = self.client.query_points(index.COLLECTION, query=vec, query_filter=flt, limit=k).points
        return [p.id for p in points]

    def keyword_search(self, question: str, universe: str | None = None, k: int = CANDIDATES) -> list[int]:
        scores = self.bm25.get_scores(index.tokenize(question))
        if universe:
            allowed = np.isin(self.universes, allowed_universes(universe))
            scores = np.where(allowed, scores, -1.0)  # hide chunks from other universes
        top = np.argsort(scores)[::-1][:k]
        return [int(i) for i in top if scores[i] > 0]

    # --- combining them ---------------------------------------------------

    @staticmethod
    def fuse(*rankings: list[int]) -> list[int]:
        """Reciprocal rank fusion: score = sum of 1 / (60 + rank) across methods.

        Uses only positions, not raw scores, so it doesn't matter that cosine
        similarity and BM25 scores are on completely different scales.
        """
        scores: dict[int, float] = {}
        for ranking in rankings:
            for rank, chunk_id in enumerate(ranking, start=1):
                scores[chunk_id] = scores.get(chunk_id, 0.0) + 1.0 / (RRF_K + rank)
        return sorted(scores, key=scores.get, reverse=True)

    def search(self, question: str, universe: str | None = None, mode: str = DEFAULT_MODE, k: int = 6) -> list[dict]:
        """mode: 'vector' | 'keyword' | 'hybrid' | 'rerank' (hybrid + reranker)."""
        if mode == "vector":
            ids = self.vector_search(question, universe)
        elif mode == "keyword":
            ids = self.keyword_search(question, universe)
        else:
            ids = self.fuse(self.vector_search(question, universe), self.keyword_search(question, universe))

        candidates = [self.chunks[i] for i in ids[:CANDIDATES]]
        if mode == "rerank":
            from . import rerank

            return rerank.rerank(question, candidates, k)
        return candidates[:k]
