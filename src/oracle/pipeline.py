"""The whole RAG flow in one place: route -> retrieve (hybrid, optional rerank) -> generate."""

from . import generate, router
from .retrieve import DEFAULT_MODE, Retriever

_retriever = None


def retriever() -> Retriever:
    global _retriever
    if _retriever is None:
        _retriever = Retriever()
    return _retriever


def close():
    """Release the index if it was opened (never opens it just to close it)."""
    global _retriever
    if _retriever is not None:
        _retriever.close()
        _retriever = None


def prepare(question: str, universe: str | None = None, k: int = 6, mode: str = DEFAULT_MODE) -> tuple[str | None, list[dict]]:
    """Pick the universe (given, or guessed from the question) and fetch the best chunks."""
    universe = universe or router.detect_universe(question)
    return universe, retriever().search(question, universe=universe, mode=mode, k=k)


def ask(question: str, universe: str | None = None, mode: str = DEFAULT_MODE):
    """Returns (universe, sources, answer_stream)."""
    universe, chunks = prepare(question, universe, mode=mode)
    return universe, chunks, generate.answer_stream(question, chunks, universe)
