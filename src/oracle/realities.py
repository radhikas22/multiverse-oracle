"""Work out which Marvel universe ("reality") a wiki page belongs to.

The Marvel Database wiki puts the reality in the page title, e.g.
"Victor von Doom (Earth-616)". We turn that code into a friendly label
and a coarse `universe` bucket that the search can filter on.
"""

import re

# Known realities. Anything not listed here is still kept, just labelled
# as an alternate reality.
REALITIES = {
    "Earth-616": ("Main comics universe", "comics"),
    "Earth-199999": ("Marvel Cinematic Universe (MCU)", "mcu"),
    "Earth-828": ("MCU: Fantastic Four: First Steps universe", "mcu"),
    "Earth-838": ("MCU: Illuminati universe (Multiverse of Madness)", "mcu"),
    "Earth-10005": ("Fox X-Men films", "films"),
    "Earth-96283": ("Sam Raimi Spider-Man films", "films"),
    "Earth-120703": ("The Amazing Spider-Man films", "films"),
    "Earth-1610": ("Ultimate Universe (comics)", "comics-alt"),
    "Earth-6160": ("Ultimate Universe 2024 (comics)", "comics-alt"),
    "Earth-15513": ("Battleworld (Secret Wars 2015)", "comics-alt"),
    "Earth-1048": ("Marvel's Spider-Man video games", "games"),
}

# Matches "(Earth-616)", "(Earth-TRN1918)" etc. at the end of a title.
_TITLE_REALITY = re.compile(r"\((Earth-[\w-]+)\)\s*$")


def reality_from_title(title: str) -> str | None:
    """'Victor von Doom (Earth-616)' -> 'Earth-616' (or None if absent)."""
    m = _TITLE_REALITY.search(title)
    return m.group(1) if m else None


def describe(reality: str | None) -> dict:
    """Return {'reality', 'label', 'universe'} for a reality code."""
    if not reality:
        return {"reality": None, "label": "Unspecified", "universe": "other"}
    label, universe = REALITIES.get(reality, (f"Alternate reality {reality}", "comics-alt"))
    return {"reality": reality, "label": label, "universe": universe}


def base_name(title: str) -> str:
    """'Victor von Doom (Earth-616)' -> 'Victor von Doom'.

    Two pages with the same base name in different realities are variants
    of each other; the knowledge graph will link them later.
    """
    return _TITLE_REALITY.sub("", title).strip()
