"""The `oracle` command. Run `oracle --help` to see every step."""

import typer

from . import config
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


MODE_HELP = "vector | keyword | hybrid | rerank"


@app.command()
def contextualize(
    limit: int = typer.Option(None, help="Only run this many batches (for a quick trial)"),
    title: list[str] = typer.Option(None, help="Only these pages (repeatable)"),
):
    """Step 3b: LLM writes a one-line search hint per chunk (uses ORACLE_MODEL; resumable)."""
    from . import contextualize as ctx

    report = ctx.run(limit_batches=limit, titles=title or None, on_progress=typer.echo)
    typer.echo(f"Wrote {report['written']} contexts | batches still to do: {report['batches_left']}")
    typer.echo("Run `oracle index` afterwards so the search indexes include them.")


UNIVERSE_HELP = "Limit to one universe: comics | mcu | films | comics-alt (default: guessed from the question)"


@app.command()
def search(
    question: str,
    universe: str = typer.Option(None, help=UNIVERSE_HELP),
    mode: str = typer.Option(config.DEFAULT_MODE, help=MODE_HELP),
    k: int = typer.Option(6, help="How many results to show"),
):
    """Show which chunks would be retrieved for a question (no LLM, free)."""
    from . import router
    from .retrieve import Retriever

    universe = universe or router.detect_universe(question)
    r = Retriever()
    typer.echo(f"universe filter: {universe or 'none'} | mode: {mode}\n")
    for n, c in enumerate(r.search(question, universe=universe, mode=mode, k=k), start=1):
        score = f"  (rerank {c['rerank_score']:.1f})" if "rerank_score" in c else ""
        typer.echo(f"[{n}] {c['title']} | {c['section']}{score}\n    {c['text'][:160]}...\n")
    r.close()


@app.command()
def ask(
    question: str,
    universe: str = typer.Option(None, help=UNIVERSE_HELP),
    mode: str = typer.Option(config.DEFAULT_MODE, help=MODE_HELP),
):
    """Answer a question with cited sources (needs ORACLE_MODEL in .env)."""
    from . import pipeline

    from .generate import LLMUnavailable

    try:
        universe, sources, stream = pipeline.ask(question, universe, mode)
        typer.echo(f"(universe: {universe or 'any'})\n")
        try:
            for text in stream:
                typer.echo(text, nl=False)
            typer.echo()
        except LLMUnavailable as err:  # no key, or every model busy: still show what was retrieved
            typer.echo(f"{err}\n")
        typer.echo("\nSources:")
        for n, c in enumerate(sources, start=1):
            typer.echo(f"  [{n}] {c['title']} | {c['section']} | {c['url']}")
    finally:
        pipeline.close()  # always release Qdrant, even after an error


@app.command()
def serve(port: int = typer.Option(8000), reload: bool = typer.Option(False, help="Restart when code changes")):
    """Run the web API on http://localhost:PORT (try /docs in a browser)."""
    import uvicorn

    uvicorn.run("oracle.api:app", host="127.0.0.1", port=port, reload=reload)


@app.command(name="eval")
def eval_(misses: bool = typer.Option(True, help="List the questions the default mode got wrong")):
    """Score every search mode on eval/questions.jsonl: hit@5 and MRR (no LLM, free)."""
    from . import evaluate

    result = evaluate.run()
    typer.echo(f"\n{result['questions']} questions | router picked the right universe: {result['router_accuracy']:.0%}\n")
    typer.echo(f"{'mode':10}{'hit@5':>8}{'MRR':>8}")
    for mode, s in result["summary"].items():
        typer.echo(f"{mode:10}{s['hit@5']:>8.0%}{s['mrr']:>8.2f}")
    if misses:
        default = config.DEFAULT_MODE
        typer.echo(f"\nNot in {default}'s top 5 (rank in each mode, '-' = not in top 10):")
        for row in result["rows"]:
            if not row["ranks"][default] or row["ranks"][default] > 5:
                ranks = "  ".join(f"{m}:{r or '-'}" for m, r in row["ranks"].items())
                typer.echo(f"  {row['q']}\n      {ranks}")
    typer.echo(f"\nFull results: {evaluate.RESULTS_FILE.relative_to(evaluate.config.ROOT)}")


if __name__ == "__main__":
    app()
