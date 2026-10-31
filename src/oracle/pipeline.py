"""The whole RAG flow in one place: route -> retrieve -> rerank -> generate."""

from . import generate, router
from .retrieve import Retriever

_retriever = None


def retriever() -> Retriever:
    global _retriever
    if _retriever is None:
        _retriever = Retriever()
    return _retriever


def prepare(question: str, universe: str | None = None, k: int = 6) -> tuple[str | None, list[dict]]:
    """Pick the universe (given, or guessed from the question) and fetch the best chunks."""
    universe = universe or router.detect_universe(question)
    return universe, retriever().search(question, universe=universe, mode="rerank", k=k)


def ask(question: str, universe: str | None = None):
    """Returns (universe, sources, answer_stream)."""
    universe, chunks = prepare(question, universe)
    return universe, chunks, generate.answer_stream(question, chunks, universe)
