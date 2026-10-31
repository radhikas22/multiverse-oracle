"""Cut parsed pages into small, self-contained chunks for search.

Why chunk at all? A single page (Doom's History) can be 30k+ words. Search
works best when each stored piece is about one topic, and the LLM can only
read a limited amount of context per question.

Each chunk gets a short header ("contextual chunk header") so that a piece
like "He was expelled from university..." still says *who* and *which
universe* it is about, both for the embedding model and for the LLM.
"""

import hashlib
import json
import re

from . import config

TARGET_WORDS = 300   # ~400 tokens: fits comfortably in the embedding model's 512-token limit
OVERLAP_WORDS = 40   # repeat a little text between neighbours so no sentence loses its context

# Facts worth putting on the per-page "fact card" chunk, in display order.
CARD_FACTS = [
    "Name", "CurrentAlias", "Codenames", "Aliases", "Affiliation", "Relatives", "Parents",
    "Spouses", "Children", "Leaders", "CurrentMembers", "Occupation", "Origin", "Reality",
    "PlaceOfBirth", "BaseOfOperations", "Creators", "First", "Death", "Status",
    "Protagonists", "Antagonists",
]

_SENTENCE_END = re.compile(r"(?<=[.!?])\s+")


def _id(*parts: str) -> str:
    return hashlib.sha1("|".join(parts).encode()).hexdigest()[:16]


def _header(page: dict, section: str) -> str:
    return f"{page['name']} [{page['title']}] | {section} | {page['label']}"


def split_words(text: str) -> list[str]:
    """Split text into ~TARGET_WORDS pieces on paragraph/sentence boundaries."""
    # Break into sentences, keeping paragraphs intact where possible.
    sentences = []
    for para in text.split("\n\n"):
        sentences.extend(s for s in _SENTENCE_END.split(para.strip()) if s)
        sentences.append("")  # paragraph marker

    pieces, current = [], []
    for sent in sentences:
        words = sent.split()
        if current and len(current) + len(words) > TARGET_WORDS:
            pieces.append(" ".join(current))
            current = current[-OVERLAP_WORDS:]  # start the next piece with a little overlap
        current.extend(words)
    if len(current) > OVERLAP_WORDS or not pieces:
        pieces.append(" ".join(current))
    return [p for p in pieces if p.strip()]


def fact_card(page: dict) -> str:
    lines = []
    for name in CARD_FACTS:
        if name in page["facts"]:
            value = page["facts"][name]["text"].replace("\n", "; ")
            lines.append(f"{name}: {value[:400]}")
    return "\n".join(lines)


def chunk_page(page: dict) -> list[dict]:
    base = {k: page[k] for k in ("title", "url", "type", "name", "reality", "label", "universe")}
    chunks = []

    card = fact_card(page)
    if card:
        chunks.append({**base, "id": _id(page["title"], "facts"), "section": "Facts",
                       "text": card, "embed_text": f"{_header(page, 'Key facts')}\n{card}"})

    for s in page["sections"]:
        section = s["section"] + (f" › {s['subsection']}" if s["subsection"] else "")
        for n, piece in enumerate(split_words(s["text"])):
            chunks.append({**base, "id": _id(page["title"], section, str(n)), "section": section,
                           "text": piece, "embed_text": f"{_header(page, section)}\n{piece}"})
    return chunks


def chunk_all() -> dict:
    """data/processed/pages.jsonl -> data/processed/chunks.jsonl"""
    src = config.PROCESSED_DIR / "pages.jsonl"
    dst = config.PROCESSED_DIR / "chunks.jsonl"
    count, words = 0, 0
    with src.open() as f, dst.open("w") as out:
        for line in f:
            for c in chunk_page(json.loads(line)):
                out.write(json.dumps(c, ensure_ascii=False) + "\n")
                count += 1
                words += len(c["text"].split())
    return {"chunks": count, "avg_words": words // max(count, 1)}
