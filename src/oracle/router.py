"""Guess which universe a question is about, from its wording.

Simple keyword rules for now: free, instant and predictable. A later version
can ask a small LLM to classify trickier questions.
"""

import re

# Checked in order, first match wins, so specific rules go before general ones:
# "Fox films" must hit the films rule before "films" alone sends it to the MCU.
MCU_TITLES = r"endgame|infinity war|civil war|no way home|wandavision|thunderbolts|doomsday|first steps"
RULES = [
    ("films", r"\b(fox|logan \(film\)|x-men films?)\b"),
    ("comics", r"\b(comics?|comic books?|earth-616|616|vol\.? \d+)\b"),
    ("mcu", rf"\b(mcu|movies?|films?|cinematic|{MCU_TITLES}|on screen|disney\+?)\b"),
]


def detect_universe(question: str) -> str | None:
    """'How did Tony die in the movies?' -> 'mcu'. Returns None when unclear."""
    q = question.lower()
    for universe, pattern in RULES:
        if re.search(pattern, q):
            return universe
    return None
