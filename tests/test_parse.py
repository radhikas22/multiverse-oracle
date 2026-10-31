from oracle import parse, realities

SAMPLE = """{{Marvel Database:Character Template
| Image        = Doom.jpg
| CurrentAlias = Emperor Doom
| CurrentAliasRef = {{r|Fantastic Four Vol 7 28}}
| Aliases      = * [[God]]{{r|Secret Wars Vol 1 2}}
* Rabum Alal<ref>New Avengers Vol 3 31</ref>
| Affiliation  = * {{m|Avengers (Earth-616)|Avengers}}
* [[Thors (Earth-15513)|Thors]] (leader)
| Overview     = '''Victor von Doom''' rules the nation of [[Latveria]] with an iron fist.[[File:Doom.jpg|thumb]]
| History      = ===Early Life===
Born in a [[Romani]] camp to [[Cynthia von Doom (Earth-616)|Cynthia]], a witch who made a deal with Mephisto.
===Fantastic Four===
Doom met [[Reed Richards (Earth-616)|Reed Richards]] at university and blamed him for the accident.
}}"""


def page():
    return parse.parse_page({"title": "Victor von Doom (Earth-616)", "url": "u", "wikitext": SAMPLE})


def test_reality_comes_from_title():
    p = page()
    assert p["reality"] == "Earth-616"
    assert p["universe"] == "comics"
    assert realities.describe("Earth-199999")["universe"] == "mcu"


def test_facts_are_clean_and_keep_links():
    p = page()
    assert p["name"] == "Emperor Doom"
    assert "God" in p["facts"]["Aliases"]["text"]
    assert "{{" not in p["facts"]["Aliases"]["text"]          # citation templates removed
    assert "New Avengers" not in p["facts"]["Aliases"]["text"]  # <ref> removed
    assert p["facts"]["Affiliation"]["links"] == ["Thors (Earth-15513)", "Avengers (Earth-616)"]
    assert "Image" not in p["facts"]


def test_history_is_split_into_subsections():
    p = page()
    subs = [(s["section"], s["subsection"]) for s in p["sections"]]
    assert ("History", "Early Life") in subs
    assert ("History", "Fantastic Four") in subs
    overview = next(s for s in p["sections"] if s["section"] == "Overview")
    assert overview["text"] == "Victor von Doom rules the nation of Latveria with an iron fist."


def test_disambiguation_pages_are_skipped():
    rec = {"title": "Doctor Doom", "url": "u", "wikitext": "{{Disambiguation\n| main = Victor von Doom (Earth-616)\n}}"}
    assert parse.parse_page(rec) is None
