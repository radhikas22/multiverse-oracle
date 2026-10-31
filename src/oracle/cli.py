"""The `oracle` command. Run `oracle --help` to see every step."""

import typer

from . import fetch as fetch_mod
from . import parse as parse_mod

app = typer.Typer(help="Multiverse Oracle: a continuity-aware Marvel Q&A pipeline.", no_args_is_help=True)


@app.command()
def fetch():
    """Step 1: download the pages listed in data/seeds.txt (cached, so safe to re-run)."""
    titles = fetch_mod.load_seed_titles()
    report = fetch_mod.fetch_pages(titles)
    typer.echo(f"Requested {report['requested']} | already cached {report['cached']} | newly saved {report['saved']}")
    if report["missing"]:
        typer.echo(f"Not found on the wiki ({len(report['missing'])}): " + "; ".join(report["missing"]))


@app.command()
def parse():
    """Step 2: turn raw wiki markup into clean facts + sections (data/processed/pages.jsonl)."""
    report = parse_mod.parse_all()
    typer.echo(f"Parsed {report['parsed']} pages")
    if report["skipped"]:
        typer.echo(f"Skipped (disambiguation / no template): {'; '.join(report['skipped'])}")


@app.command()
def chunk():
    """Step 3: cut sections into ~300-word chunks with headers (data/processed/chunks.jsonl)."""
    from . import chunk as chunk_mod

    report = chunk_mod.chunk_all()
    typer.echo(f"Wrote {report['chunks']} chunks (average {report['avg_words']} words)")


@app.command()
def index():
    """Step 4: embed chunks into Qdrant and build the BM25 keyword index (data/index/)."""
    from . import index as index_mod  # imported here: loading ML libraries takes a few seconds

    report = index_mod.build()
    typer.echo(f"Indexed {report['chunks']} chunks as {report['dimensions']}-dimension vectors + BM25")


if __name__ == "__main__":
    app()
