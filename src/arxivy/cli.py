"""Main CLI application for arxivy."""

from __future__ import annotations

import json
import sys
from typing import Annotated, Optional

import typer
from rich.console import Console

from arxivy import __version__
from arxivy.api.client import ArxivClient, ArxivError
from arxivy.formatters.bibtex import format_bibtex, format_bibtex_batch
from arxivy.formatters.json_fmt import format_error_json, format_json
from arxivy.formatters.table import format_paper_detail, format_papers_table

app = typer.Typer(
    name="arxivy",
    help="""CLI for the arXiv API, for humans and agents alike.

Search papers, fetch metadata, and export BibTeX from arXiv.

Typical workflow:
  1. Search: arxivy search "attention" --json
  2. Get details: arxivy paper 1706.03762
  3. Export BibTeX: arxivy bibtex 1706.03762

Output formats:
  Default (TTY): human-readable Rich table
  Piped / --json: structured JSON
  --bibtex / -b: BibTeX entries

JSON output structure:
  Search/new: {"results": [...], "meta": {"total_results": N, ...}}
  Single paper: {"result": {...}}
  Errors: {"error": {"code": "...", "message": "..."}}
""",
    no_args_is_help=True,
)

console = Console()


def _version_callback(value: bool) -> None:
    if value:
        typer.echo(f"arxivy {__version__}")
        raise typer.Exit()


def is_interactive() -> bool:
    """Check if stdout is connected to a terminal."""
    return sys.stdout.isatty()


def output_results(
    data: dict | list,
    meta: dict | None = None,
    use_json: bool = False,
    use_bibtex: bool = False,
    single: bool = False,
    show_abstract: bool = False,
) -> None:
    """Dispatch output to the appropriate formatter.

    Priority: bibtex > json/piped > table.
    """
    if use_bibtex:
        if isinstance(data, dict) and "results" in data:
            papers = data["results"]
        elif isinstance(data, list):
            papers = data
        else:
            papers = [data]
        print(format_bibtex_batch(papers))

    elif use_json or not is_interactive():
        output = format_json(data, meta=meta)
        if not is_interactive() and not use_json:
            # Compact JSON when piped without explicit --json
            try:
                parsed = json.loads(output)
                output = json.dumps(parsed, ensure_ascii=False)
            except json.JSONDecodeError:
                pass
        print(output)

    else:
        # Rich table / detail view
        if single and isinstance(data, dict) and "results" not in data:
            format_paper_detail(data, console=console)
        elif isinstance(data, dict) and "results" in data:
            format_papers_table(
                data["results"], meta=data.get("meta"), console=console, show_abstract=show_abstract,
            )
        elif isinstance(data, list):
            format_papers_table(data, meta=meta, console=console, show_abstract=show_abstract)
        else:
            format_paper_detail(data, console=console)


def output_error(e: ArxivError) -> None:
    """Output an error in the appropriate format."""
    if is_interactive():
        console.print(f"[red]Error:[/red] {e.message}")
        if e.suggestion:
            console.print(f"[dim]{e.suggestion}[/dim]")
    else:
        print(json.dumps(e.to_dict(), ensure_ascii=False))
    raise typer.Exit(1)


@app.callback()
def main(
    version: Annotated[
        bool,
        typer.Option("--version", "-v", callback=_version_callback, is_eager=True, help="Show version and exit."),
    ] = False,
) -> None:
    """CLI for the arXiv API, for humans and agents alike."""


@app.command()
def search(
    query: Annotated[str, typer.Argument(help="Search query")],
    limit: Annotated[int, typer.Option("-n", "--limit", help="Maximum number of results")] = 10,
    offset: Annotated[int, typer.Option("--offset", help="Pagination offset")] = 0,
    category: Annotated[Optional[str], typer.Option("-c", "--category", help="Filter by category (e.g. cs.AI)")] = None,
    sort: Annotated[
        Optional[str],
        typer.Option("--sort", help="Sort by: relevance, lastUpdatedDate, submittedDate"),
    ] = None,
    order: Annotated[
        Optional[str],
        typer.Option("--order", help="Sort order: ascending, descending"),
    ] = None,
    json_output: Annotated[bool, typer.Option("--json", help="Output as JSON")] = False,
    bibtex_output: Annotated[bool, typer.Option("--bibtex", "-b", help="Output as BibTeX")] = False,
    abstract: Annotated[bool, typer.Option("--abstract", "-a", help="Show abstracts in table output")] = False,
) -> None:
    """Search papers on arXiv.

    Examples:
        arxivy search "attention is all you need"
        arxivy search "transformers" --category cs.CL --limit 20
        arxivy search "diffusion models" --sort submittedDate --json
        arxivy search "reinforcement learning" --abstract
    """
    try:
        with ArxivClient() as api:
            result = api.search(
                query=query,
                limit=limit,
                offset=offset,
                category=category,
                sort_by=sort,
                sort_order=order,
            )
            output_results(result, use_json=json_output, use_bibtex=bibtex_output, show_abstract=abstract)
    except ArxivError as e:
        output_error(e)


@app.command()
def paper(
    ids: Annotated[list[str], typer.Argument(help="One or more arXiv IDs (e.g. 1706.03762)")],
    json_output: Annotated[bool, typer.Option("--json", help="Output as JSON")] = False,
    bibtex_output: Annotated[bool, typer.Option("--bibtex", "-b", help="Output as BibTeX")] = False,
    abstract: Annotated[bool, typer.Option("--abstract", "-a", help="Show abstracts in table output")] = False,
) -> None:
    """Fetch paper(s) by arXiv ID.

    Single ID shows a detailed view (always includes abstract).
    Multiple IDs show a table; use --abstract to include abstracts.
    Supports full URLs (https://arxiv.org/abs/...) and old-style IDs.

    Examples:
        arxivy paper 1706.03762
        arxivy paper 1706.03762 2010.11929 --json
        arxivy paper https://arxiv.org/abs/1706.03762
    """
    try:
        with ArxivClient() as api:
            if len(ids) == 1:
                result = api.get_paper(ids[0])
                output_results(result, use_json=json_output, use_bibtex=bibtex_output, single=True)
            else:
                results = api.get_papers(ids)
                output_results(results, use_json=json_output, use_bibtex=bibtex_output, show_abstract=abstract)
    except ArxivError as e:
        output_error(e)


@app.command()
def bibtex(
    ids: Annotated[list[str], typer.Argument(help="One or more arXiv IDs")],
) -> None:
    """Export BibTeX for arXiv papers.

    Shortcut for: arxivy paper <ids> --bibtex

    Examples:
        arxivy bibtex 1706.03762
        arxivy bibtex 1706.03762 2010.11929
    """
    try:
        with ArxivClient() as api:
            if len(ids) == 1:
                result = api.get_paper(ids[0])
                print(format_bibtex(result))
            else:
                results = api.get_papers(ids)
                print(format_bibtex_batch(results))
    except ArxivError as e:
        output_error(e)


@app.command()
def new(
    category: Annotated[str, typer.Argument(help="arXiv category (e.g. cs.AI, math.CO, hep-ph)")],
    limit: Annotated[int, typer.Option("-n", "--limit", help="Maximum number of results")] = 10,
    json_output: Annotated[bool, typer.Option("--json", help="Output as JSON")] = False,
    bibtex_output: Annotated[bool, typer.Option("--bibtex", "-b", help="Output as BibTeX")] = False,
    abstract: Annotated[bool, typer.Option("--abstract", "-a", help="Show abstracts in table output")] = False,
) -> None:
    """Show recent papers in an arXiv category.

    Papers are sorted by submission date (newest first).

    Examples:
        arxivy new cs.AI
        arxivy new cs.CL --limit 20 --json
        arxivy new math.CO -n 5 --bibtex
        arxivy new cs.LG -n 3 --abstract
    """
    try:
        with ArxivClient() as api:
            result = api.get_new(category=category, limit=limit)
            output_results(result, use_json=json_output, use_bibtex=bibtex_output, show_abstract=abstract)
    except ArxivError as e:
        output_error(e)


if __name__ == "__main__":
    app()
