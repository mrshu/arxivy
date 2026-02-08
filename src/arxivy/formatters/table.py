"""Rich table formatting for arXiv papers."""

from __future__ import annotations

from typing import Any

from rich.console import Console
from rich.panel import Panel
from rich.table import Table
from rich.text import Text


def _truncate(text: str, max_length: int = 60) -> str:
    if not text:
        return ""
    if len(text) <= max_length:
        return text
    return text[: max_length - 3] + "..."


def _format_authors(authors: list[dict[str, Any]], max_length: int = 30) -> str:
    if not authors:
        return ""
    names = [a.get("name", "") for a in authors]
    if len(names) > 2:
        result = f"{names[0]} et al."
    else:
        result = ", ".join(names)
    return _truncate(result, max_length)


def _year_from_date(date_str: str) -> str:
    if date_str and len(date_str) >= 4:
        return date_str[:4]
    return ""


def format_papers_table(
    papers: list[dict[str, Any]],
    meta: dict[str, Any] | None = None,
    console: Console | None = None,
    show_abstract: bool = False,
) -> None:
    """Print papers as a Rich table to the console.

    Args:
        papers: List of paper dicts to display.
        meta: Optional pagination metadata.
        console: Rich console instance.
        show_abstract: If True, include the abstract/summary column.
    """
    if console is None:
        console = Console()

    table = Table(show_header=True, header_style="bold", show_lines=show_abstract)
    table.add_column("arXiv ID", style="dim", no_wrap=True)
    table.add_column("Year", justify="right", no_wrap=True)
    table.add_column("Category", no_wrap=True)
    table.add_column("Title")
    table.add_column("Authors", max_width=30)
    if show_abstract:
        table.add_column("Abstract")

    for paper in papers:
        if not paper:
            continue
        row = [
            paper.get("arxiv_id", ""),
            _year_from_date(paper.get("published", "")),
            paper.get("primary_category", ""),
            paper.get("title", ""),
            _format_authors(paper.get("authors", [])),
        ]
        if show_abstract:
            row.append(paper.get("summary", ""))
        table.add_row(*row)

    console.print(table)

    if meta:
        total = meta.get("total_results", 0)
        start = meta.get("start_index", 0)
        count = meta.get("items_per_page", len(papers))
        if total:
            console.print(f"\n[dim]Showing {count} of {total} results (offset {start})[/dim]")


def format_paper_detail(
    paper: dict[str, Any],
    console: Console | None = None,
) -> None:
    """Print a detailed single-paper view as a Rich Panel."""
    if console is None:
        console = Console()

    lines = Text()
    lines.append(paper.get("title", ""), style="bold")
    lines.append("\n\n")

    # Authors
    authors = paper.get("authors", [])
    if authors:
        author_strs = []
        for a in authors:
            name = a.get("name", "")
            affil = a.get("affiliation", "")
            if affil:
                author_strs.append(f"{name} ({affil})")
            else:
                author_strs.append(name)
        lines.append("Authors: ", style="bold")
        lines.append(", ".join(author_strs))
        lines.append("\n")

    # Dates
    lines.append("Published: ", style="bold")
    lines.append(paper.get("published", ""))
    lines.append("\n")
    if paper.get("updated") and paper["updated"] != paper.get("published"):
        lines.append("Updated: ", style="bold")
        lines.append(paper["updated"])
        lines.append("\n")

    # Categories
    lines.append("Categories: ", style="bold")
    categories = paper.get("categories", [])
    primary = paper.get("primary_category", "")
    cat_strs = []
    for c in categories:
        if c == primary:
            cat_strs.append(f"[{c}]")
        else:
            cat_strs.append(c)
    lines.append(" ".join(cat_strs))
    lines.append("\n")

    # Optional fields
    if paper.get("doi"):
        lines.append("DOI: ", style="bold")
        lines.append(paper["doi"])
        lines.append("\n")

    if paper.get("journal_ref"):
        lines.append("Journal: ", style="bold")
        lines.append(paper["journal_ref"])
        lines.append("\n")

    if paper.get("comment"):
        lines.append("Comment: ", style="bold")
        lines.append(paper["comment"])
        lines.append("\n")

    # Links
    lines.append("\n")
    lines.append("PDF: ", style="bold")
    lines.append(paper.get("pdf_url", ""))
    lines.append("\n")
    lines.append("Abstract page: ", style="bold")
    lines.append(paper.get("abstract_url", ""))
    lines.append("\n")

    # Abstract
    if paper.get("summary"):
        lines.append("\n")
        lines.append("Abstract: ", style="bold")
        lines.append(paper["summary"])

    panel = Panel(lines, title=f"arXiv:{paper.get('arxiv_id', '')}", expand=False)
    console.print(panel)
