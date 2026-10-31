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


if __name__ == "__main__":
    app()
