"""BibTeX formatting for arXiv papers."""

from __future__ import annotations

import re
import unicodedata
from typing import Any


def _normalize_to_ascii(text: str) -> str:
    """Normalize unicode to ASCII for BibTeX keys."""
    normalized = unicodedata.normalize("NFKD", text)
    return normalized.encode("ascii", "ignore").decode("ascii")


def _escape_latex(text: str) -> str:
    """Escape special LaTeX characters in BibTeX field values."""
    if not text:
        return ""
    replacements = [
        ("&", r"\&"),
        ("%", r"\%"),
        ("$", r"\$"),
        ("#", r"\#"),
        ("_", r"\_"),
        ("{", r"\{"),
        ("}", r"\}"),
        ("~", r"\textasciitilde{}"),
        ("^", r"\textasciicircum{}"),
    ]
    result = text
    for old, new in replacements:
        result = result.replace(old, new)
    return result


def _generate_citation_key(paper: dict[str, Any]) -> str:
    """Generate a citation key: firstauthorlastname + year + firstsignificantword.

    Example: vaswani2017attention
    """
    # First author's last name
    authors = paper.get("authors", [])
    if authors:
        name = authors[0].get("name", "unknown") if isinstance(authors[0], dict) else str(authors[0])
        last_name = name.split()[-1].lower() if name else "unknown"
        last_name = re.sub(r"[^a-z]", "", _normalize_to_ascii(last_name))
    else:
        last_name = "unknown"

    # Year from published date
    published = paper.get("published", "")
    year = published[:4] if published and len(published) >= 4 else "nodate"

    # First significant word from title
    title = paper.get("title", "")
    if title:
        stopwords = {"a", "an", "the", "on", "in", "of", "for", "and", "or", "to", "with", "is", "are"}
        words = re.findall(r"\b[a-zA-Z]+\b", _normalize_to_ascii(title.lower()))
        title_word = next((w for w in words if w not in stopwords), "paper")
    else:
        title_word = "paper"

    return f"{last_name}{year}{title_word}"


def format_bibtex(paper: dict[str, Any]) -> str:
    """Convert a single arXiv paper dict to a BibTeX entry.

    Uses @article if journal_ref is present, @misc otherwise.
    """
    cite_key = _generate_citation_key(paper)
    entry_type = "article" if paper.get("journal_ref") else "misc"

    # Author string: "Name1 and Name2 and Name3"
    authors = paper.get("authors", [])
    if authors:
        author_names = [a.get("name", "") if isinstance(a, dict) else str(a) for a in authors]
        author_str = " and ".join(filter(None, author_names))
    else:
        author_str = ""

    # Year
    published = paper.get("published", "")
    year = published[:4] if published and len(published) >= 4 else ""

    # Build fields
    fields = []

    if paper.get("title"):
        fields.append(f"  title = {{{_escape_latex(paper['title'])}}}")
    if author_str:
        fields.append(f"  author = {{{_escape_latex(author_str)}}}")
    if year:
        fields.append(f"  year = {{{year}}}")
    if paper.get("arxiv_id"):
        fields.append(f"  eprint = {{{paper['arxiv_id']}}}")
        fields.append("  archiveprefix = {arXiv}")
    if paper.get("primary_category"):
        fields.append(f"  primaryclass = {{{paper['primary_category']}}}")
    if paper.get("doi"):
        fields.append(f"  doi = {{{paper['doi']}}}")
    if paper.get("journal_ref"):
        fields.append(f"  journal = {{{_escape_latex(paper['journal_ref'])}}}")
    if paper.get("summary"):
        abstract = paper["summary"]
        if len(abstract) > 1000:
            abstract = abstract[:997] + "..."
        fields.append(f"  abstract = {{{_escape_latex(abstract)}}}")
    if paper.get("abstract_url"):
        fields.append(f"  url = {{{paper['abstract_url']}}}")

    fields_str = ",\n".join(fields)
    return f"@{entry_type}{{{cite_key},\n{fields_str}\n}}"


def format_bibtex_batch(papers: list[dict[str, Any]]) -> str:
    """Format multiple papers as BibTeX entries, separated by blank lines."""
    entries = [format_bibtex(p) for p in papers if p]
    return "\n\n".join(entries)
