"""Core data models for arxivy.

This module intentionally contains no network/parsing logic.
"""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from typing import Any


@dataclass
class Author:
    """An arXiv paper author."""

    name: str = ""
    affiliation: str = ""


@dataclass
class Paper:
    """A parsed arXiv paper entry."""

    arxiv_id: str = ""
    title: str = ""
    summary: str = ""
    authors: list[Author] = field(default_factory=list)
    published: str = ""
    updated: str = ""
    categories: list[str] = field(default_factory=list)
    primary_category: str = ""
    comment: str = ""
    journal_ref: str = ""
    doi: str = ""
    pdf_url: str = ""
    abstract_url: str = ""

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass
class PaperListResult:
    """A list of papers along with optional metadata."""

    results: list[Paper]

    # Keep this optional so we can omit it from JSON when empty.
    meta: dict[str, Any] | None = None

    def to_dict(self) -> dict[str, Any]:
        output: dict[str, Any] = {"results": [asdict(p) for p in self.results]}
        if self.meta:
            output["meta"] = self.meta
        return output
