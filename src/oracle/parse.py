"""Turn raw wiki markup into clean, structured data.

A Marvel Database page is one big template, e.g.

    {{Marvel Database:Character Template
    | CurrentAlias = Emperor Doom
    | Aliases      = * [[God]]{{r|Secret Wars Vol 1 2}} ...
    | History      = ===Early Life=== ...thousands of words...
    }}

We split its fields into two kinds:
- **facts**: short labelled fields (Aliases, Affiliation, Relatives...).
  These later become nodes and edges in the knowledge graph.
- **sections**: long prose fields (Overview, History, Powers...).
  These get chunked and embedded for search.
"""

import json
import re

import mwparserfromhell as mwp

from . import config, realities

# Which template means which kind of page.
PAGE_TYPES = {
    "marvel database:character template": "character",
    "marvel database:organization template": "team",
    "marvel database:event template": "event",
    "marvel database:item template": "item",
    "marvel database:location template": "location",
    "marvel database:race template": "species",
    "marvel database:film template": "film",
    "disambiguation": "disambiguation",
}

# Long prose fields: these become searchable text.
SECTION_FIELDS = [
    "Overview", "Origin", "Synopsis", "History", "Personality", "Powers",
    "Abilities", "Weaknesses", "Equipment", "Weapons", "Transportation",
    "TieIns", "Notes", "Trivia",
    "Plot", "Cast",  # film pages; a film's cast list runs to thousands of characters
]

# Fields that are only presentation or bookkeeping; not useful for answers.
SKIP_FIELDS = {"Image", "Quotation", "Speaker", "QuoteSource", "Marvel", "Wikipedia", "Links", "Title"}
SKIP_FIELD_PATTERN = re.compile(r"(Ref$|^Part\d+$|^\d+$)")

# Templates whose text should be kept. {{m|Avengers (Earth-616)|Avengers}} shows "Avengers".
DISPLAY_TEMPLATES = {"m", "ml", "cl", "sld", "wp", "wc", "ability", "g", "c", "mc"}

HEADING = re.compile(r"^(=+)\s*(.*?)\s*\1\s*$", re.MULTILINE)


def _display_text(tpl) -> str:
    positional = [str(p.value).strip() for p in tpl.params if not p.showkey]
    if not positional:
        return ""
    return positional[-1] if len(positional) > 1 else realities.base_name(positional[0])


def clean(wikitext: str) -> str:
    """Wiki markup -> readable plain text."""
    code = mwp.parse(wikitext)

    for tag in code.filter_tags(recursive=True):
        if str(tag.tag).lower() in {"ref", "gallery"}:
            try:
                code.remove(tag)
            except ValueError:  # already removed together with a parent node
                pass

    for tpl in code.filter_templates(recursive=True):
        name = str(tpl.name).strip().lower()
        try:
            if name in DISPLAY_TEMPLATES:
                code.replace(tpl, _display_text(tpl))
            else:
                code.remove(tpl)  # citations {{r|...}}, navboxes, message boxes...
        except ValueError:
            pass

    for link in code.filter_wikilinks(recursive=True):
        target = str(link.title).strip()
        try:
            if target.split(":", 1)[0].lower() in {"file", "image", "category"}:
                code.remove(link)
            else:
                text = str(link.text) if link.text else realities.base_name(target)
                code.replace(link, text)
        except ValueError:
            pass

    text = code.strip_code(normalize=True, collapse=True)
    text = re.sub(r"[ \t]+", " ", text)
    text = re.sub(r"\n\s*\n+", "\n\n", text)
    return text.strip()


def linked_titles(wikitext: str) -> list[str]:
    """Pages a field links to, e.g. Affiliation -> ['Avengers (Earth-616)', ...]."""
    code = mwp.parse(wikitext)
    found = []
    for link in code.filter_wikilinks():
        target = str(link.title).strip()
        if ":" not in target:
            found.append(target)
    for tpl in code.filter_templates():
        if str(tpl.name).strip().lower() in {"m", "ml"} and tpl.params:
            found.append(str(tpl.params[0].value).strip())
    return list(dict.fromkeys(found))  # de-duplicate, keep order


def split_by_heading(wikitext: str) -> list[tuple[str | None, str]]:
    """Split '===Early Life=== ... ===Fantastic Four=== ...' into pieces."""
    pieces, last_heading, last_end = [], None, 0
    for m in HEADING.finditer(wikitext):
        pieces.append((last_heading, wikitext[last_end : m.start()]))
        last_heading, last_end = m.group(2), m.end()
    pieces.append((last_heading, wikitext[last_end:]))
    return [(h, body) for h, body in pieces if body.strip()]


def parse_page(record: dict) -> dict | None:
    """One raw page record (from fetch.py) -> structured page, or None to skip."""
    code = mwp.parse(record["wikitext"])
    top = code.filter_templates(recursive=False)
    if not top:
        return None
    main = top[0]
    page_type = PAGE_TYPES.get(str(main.name).strip().lower(), "other")
    if page_type == "disambiguation":
        return None  # just a list of other pages, not content

    fields = {str(p.name).strip(): str(p.value).strip() for p in main.params if str(p.value).strip()}

    # The title is the most reliable source of the reality; fall back to the field.
    reality = realities.reality_from_title(record["title"]) or clean(fields.get("Reality", "")) or None
    info = realities.describe(reality)

    facts = {}
    for name, raw in fields.items():
        if name in SECTION_FIELDS or name in SKIP_FIELDS or SKIP_FIELD_PATTERN.search(name):
            continue
        text = clean(raw)
        if text:
            facts[name] = {"text": text[:1500], "links": linked_titles(raw)}

    sections = []
    for name in SECTION_FIELDS:
        if name not in fields:
            continue
        for heading, body in split_by_heading(fields[name]):
            text = clean(body)
            if len(text) > 40:  # skip leftovers like a lone image caption
                sections.append({"section": name, "subsection": heading and clean(heading), "text": text})

    display = facts.get("CurrentAlias", {}).get("text") or facts.get("Name", {}).get("text") or realities.base_name(record["title"])
    return {
        "title": record["title"],
        "url": record["url"],
        "type": page_type,
        "name": display,
        "base_name": realities.base_name(record["title"]),
        **info,
        "facts": facts,
        "sections": sections,
    }


def parse_all() -> dict:
    """Parse every cached raw page into data/processed/pages.jsonl."""
    config.PROCESSED_DIR.mkdir(parents=True, exist_ok=True)
    out_path = config.PROCESSED_DIR / "pages.jsonl"
    report = {"parsed": 0, "skipped": []}
    with out_path.open("w") as out:
        for path in sorted(config.RAW_DIR.glob("*.json")):
            record = json.loads(path.read_text())
            page = parse_page(record)
            if page is None:
                report["skipped"].append(record["title"])
                continue
            out.write(json.dumps(page, ensure_ascii=False) + "\n")
            report["parsed"] += 1
    return report
