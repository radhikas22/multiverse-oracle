"""Write the final answer from the retrieved chunks, using any LLM via LiteLLM."""

import time
from collections.abc import Iterator

from . import config

SYSTEM_PROMPT = """You are the Multiverse Oracle, an expert on Marvel across all its universes.

Rules:
- Answer ONLY from the numbered sources provided. Never use outside knowledge.
- Cite sources inline like [1] or [2][4] after each claim.
- Always say which universe you are describing (e.g. "In the main comics (Earth-616)..." or "In the MCU...").
  If sources cover several universes, answer for each separately instead of blending them.
- If the sources don't contain the answer, say so plainly (e.g. "My sources don't cover that yet.").
  This also applies when a character hasn't appeared in the universe being asked about.
- Stick to the facts in the sources; don't speculate or embellish.
- Be concise: a short paragraph or a few bullets."""

ATTEMPTS_PER_MODEL = 2  # first try + one retry
RETRY_WAIT_SECONDS = 2


class LLMUnavailable(RuntimeError):
    """No configured model could answer right now (overloaded, rate-limited, bad key...)."""


def build_context(chunks: list[dict]) -> str:
    blocks = []
    for n, c in enumerate(chunks, start=1):
        blocks.append(f"[{n}] {c['title']} | {c['section']} | {c['label']}\n{c['text']}")
    return "\n\n".join(blocks)


def _start_stream(model: str, messages: list[dict]) -> Iterator[str]:
    """Open a stream and pull its first piece, so connection errors surface *here*.

    LiteLLM streams are lazy: the HTTP request is only sent when you first read
    from them. Reading the first piece inside the retry loop means a 503 is
    caught and retried, instead of exploding later halfway through printing.
    """
    import litellm  # imported lazily: it's slow to load and not needed for search-only commands

    litellm.suppress_debug_info = True  # we handle errors ourselves; skip its "Give Feedback" banners
    litellm.drop_params = True  # models that don't support reasoning_effort just ignore it

    # Thinking models spend part of max_tokens on hidden reasoning before writing,
    # so a tight limit can cut the answer off. Answering from given sources needs
    # little reasoning: keep it low, and leave room for both.
    response = litellm.completion(
        model=model, messages=messages, max_tokens=2000, reasoning_effort="low", stream=True
    )
    pieces = (part.choices[0].delta.content for part in response)
    pieces = (text for text in pieces if text)
    first = next(pieces, "")

    def stream():
        yield first
        yield from pieces

    return stream()


def answer_stream(question: str, chunks: list[dict], universe: str | None) -> Iterator[str]:
    """Yield the answer piece by piece as the LLM writes it (streaming).

    Tries ORACLE_MODEL first, then each ORACLE_FALLBACKS model. Temporary
    problems (overloaded, rate limit, network) get one retry per model.
    """
    if not config.ORACLE_MODEL:
        raise LLMUnavailable("No LLM configured. Copy .example.env to .env and set ORACLE_MODEL + its API key.")

    from litellm import exceptions as llm_errors

    temporary = (
        llm_errors.ServiceUnavailableError,  # 503 "high demand" (also covers MidStreamFallbackError)
        llm_errors.RateLimitError,  # 429: free-tier quota used up for now
        llm_errors.InternalServerError,  # 500 on the provider's side
        llm_errors.APIConnectionError,  # network problems and timeouts
    )

    focus = f"The user is asking about the {universe} universe." if universe else "The user didn't name a universe."
    messages = [
        {"role": "system", "content": SYSTEM_PROMPT},
        {"role": "user", "content": f"Sources:\n\n{build_context(chunks)}\n\n{focus}\nQuestion: {question}"},
    ]

    failures = []
    for model in [config.ORACLE_MODEL, *config.ORACLE_FALLBACKS]:
        for attempt in range(1, ATTEMPTS_PER_MODEL + 1):
            try:
                stream = _start_stream(model, messages)
            except temporary as err:
                failures.append(f"{model}: {type(err).__name__}")
                if attempt < ATTEMPTS_PER_MODEL:
                    time.sleep(RETRY_WAIT_SECONDS)
                continue
            except llm_errors.AuthenticationError as err:
                raise LLMUnavailable(f"{model}: the API key was rejected. Check the key in .env.") from err
            except (llm_errors.NotFoundError, llm_errors.BadRequestError) as err:
                failures.append(f"{model}: {type(err).__name__} (wrong model name?)")
                break  # retrying the same bad request won't help; try the next model
            if model != config.ORACLE_MODEL:
                yield f"(answered by fallback model {model})\n\n"
            yield from stream
            return

    raise LLMUnavailable("No model could answer right now. Tried: " + "; ".join(failures))
