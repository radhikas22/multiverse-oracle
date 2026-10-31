"""Guess which universe a question is about, from its wording.

Simple keyword rules for now: free, instant and predictable. A later version
can ask a small LLM to classify trickier questions.
"""

import re

RULES = [
    ("mcu", r"\b(mcu|movies?|films?|cinematic|endgame|infinity war|doomsday|first steps|on screen|disney\+?)\b"),
    ("films", r"\b(fox|logan \(film\)|deadpool (?:and|&) wolverine|x-men films?)\b"),
    ("comics", r"\b(comics?|comic books?|earth-616|616|vol\.? \d+)\b"),
]


def detect_universe(question: str) -> str | None:
    """'How did Tony die in the movies?' -> 'mcu'. Returns None when unclear."""
    q = question.lower()
    for universe, pattern in RULES:
        if re.search(pattern, q):
            return universe
    return None
