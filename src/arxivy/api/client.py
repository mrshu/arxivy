"""arXiv API client with proactive throttling and Atom XML parsing."""

from __future__ import annotations

import random
import re
import sys
import time
from dataclasses import asdict, dataclass, field
from typing import Any, Callable
from xml.etree.ElementTree import Element

import defusedxml.ElementTree as DefusedET
import httpx

from arxivy import __version__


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

# arXiv API base URL
BASE_URL = "https://export.arxiv.org/api/query"

# Atom XML namespaces
ATOM_NS = "http://www.w3.org/2005/Atom"
OPENSEARCH_NS = "http://a9.com/-/spec/opensearch/1.1/"
ARXIV_NS = "http://arxiv.org/schemas/atom"

# Throttle: arXiv asks for 3s between requests
THROTTLE_SECONDS = 3.0

# Retry defaults
DEFAULT_MAX_RETRIES = 3
DEFAULT_MAX_RETRY_WAIT = 60  # seconds


class ArxivError(Exception):
    """Base error for arXiv API issues."""

    def __init__(
        self,
        message: str,
        code: str = "ARXIV_ERROR",
        suggestion: str | None = None,
    ):
        self.message = message
        self.code = code
        self.suggestion = suggestion
        super().__init__(message)

    def to_dict(self) -> dict[str, Any]:
        result: dict[str, Any] = {
            "error": {
                "code": self.code,
                "message": self.message,
            }
        }
        if self.suggestion:
            result["error"]["suggestion"] = self.suggestion
        result["error"]["documentation"] = "https://info.arxiv.org/help/api/index.html"
        return result


class NotFoundError(ArxivError):
    """Paper not found on arXiv."""

    def __init__(self, arxiv_id: str):
        self.arxiv_id = arxiv_id
        super().__init__(
            message=f"Paper not found: {arxiv_id}",
            code="NOT_FOUND",
            suggestion="Check the arXiv ID format (e.g. 1706.03762 or hep-ph/0601001)",
        )


class NetworkError(ArxivError):
    """Network-level error contacting arXiv."""

    def __init__(self, message: str):
        super().__init__(
            message=message,
            code="NETWORK_ERROR",
            suggestion="Check your internet connection and try again",
        )


def _normalize_arxiv_id(raw_id: str) -> str:
    """Normalize an arXiv ID by stripping URLs and version suffixes.

    Handles:
        https://arxiv.org/abs/1706.03762v1 -> 1706.03762
        http://arxiv.org/abs/hep-ph/0601001 -> hep-ph/0601001
        1706.03762v2 -> 1706.03762
        hep-ph/0601001 -> hep-ph/0601001
    """
    raw_id = raw_id.strip()
    # Strip URL prefix
    raw_id = re.sub(r"^https?://arxiv\.org/abs/", "", raw_id)
    # Strip version suffix (e.g. v1, v2)
    raw_id = re.sub(r"v\d+$", "", raw_id)
    return raw_id


def _default_status_callback(message: str) -> None:
    if sys.stderr.isatty():
        print(f"\r{message}", end="", file=sys.stderr, flush=True)
    else:
        print(message, file=sys.stderr)


def _default_status_clear() -> None:
    if sys.stderr.isatty():
        print("\r\033[K", end="", file=sys.stderr, flush=True)


def _parse_entry(entry: Element) -> Paper:
    """Parse a single Atom <entry> element into a Paper dict."""
    def _text(tag: str, ns: str = ATOM_NS) -> str:
        el = entry.find(f"{{{ns}}}{tag}")
        return (el.text or "").strip() if el is not None else ""

    # arXiv ID from the <id> element (URL form)
    raw_id = _text("id")
    arxiv_id = re.sub(r"^https?://arxiv\.org/abs/", "", raw_id)
    # Strip version for the canonical ID
    arxiv_id_no_version = re.sub(r"v\d+$", "", arxiv_id)

    # Authors
    authors: list[Author] = []
    for author_el in entry.findall(f"{{{ATOM_NS}}}author"):
        name_el = author_el.find(f"{{{ATOM_NS}}}name")
        affil_el = author_el.find(f"{{{ARXIV_NS}}}affiliation")
        authors.append(Author(
            name=(name_el.text or "").strip() if name_el is not None else "",
            affiliation=(affil_el.text or "").strip() if affil_el is not None else "",
        ))

    # Categories
    categories = []
    for cat_el in entry.findall(f"{{{ATOM_NS}}}category"):
        term = cat_el.get("term", "")
        if term:
            categories.append(term)

    # Primary category
    primary_cat_el = entry.find(f"{{{ARXIV_NS}}}primary_category")
    primary_category = primary_cat_el.get("term", "") if primary_cat_el is not None else ""

    # Links
    pdf_url = ""
    abstract_url = ""
    for link_el in entry.findall(f"{{{ATOM_NS}}}link"):
        href = link_el.get("href", "")
        title = link_el.get("title", "")
        link_type = link_el.get("type", "")
        if title == "pdf" or link_type == "application/pdf":
            pdf_url = href
        elif link_el.get("rel") == "alternate":
            abstract_url = href

    # Clean up title and summary (arXiv includes newlines)
    title = re.sub(r"\s+", " ", _text("title")).strip()
    summary = re.sub(r"\s+", " ", _text("summary")).strip()

    return Paper(
        arxiv_id=arxiv_id_no_version,
        title=title,
        summary=summary,
        authors=authors,
        published=_text("published"),
        updated=_text("updated"),
        categories=categories,
        primary_category=primary_category,
        comment=_text("comment", ARXIV_NS),
        journal_ref=_text("journal_ref", ARXIV_NS),
        doi=_text("doi", ARXIV_NS),
        pdf_url=pdf_url,
        abstract_url=abstract_url,
    )


def _parse_feed(xml_text: str) -> tuple[list[Paper], dict[str, Any]]:
    """Parse an Atom feed response into (entries, meta)."""
    root = DefusedET.fromstring(xml_text)

    # OpenSearch metadata
    total_el = root.find(f"{{{OPENSEARCH_NS}}}totalResults")
    start_el = root.find(f"{{{OPENSEARCH_NS}}}startIndex")
    per_page_el = root.find(f"{{{OPENSEARCH_NS}}}itemsPerPage")

    meta = {
        "total_results": int(total_el.text) if total_el is not None and total_el.text else 0,
        "start_index": int(start_el.text) if start_el is not None and start_el.text else 0,
        "items_per_page": int(per_page_el.text) if per_page_el is not None and per_page_el.text else 0,
    }

    entries = []
    for entry_el in root.findall(f"{{{ATOM_NS}}}entry"):
        parsed = _parse_entry(entry_el)
        # arXiv returns an entry with no title for empty results / not-found
        if parsed.title:
            entries.append(parsed)

    return entries, meta


class ArxivClient:
    """Client for the arXiv API.

    Implements proactive throttling (3s between requests) as requested by arXiv,
    and exponential backoff retry for network errors and 5xx responses.

    Usage::

        with ArxivClient() as api:
            results = api.search("attention is all you need")
    """

    def __init__(
        self,
        max_retries: int = DEFAULT_MAX_RETRIES,
        max_retry_wait: int = DEFAULT_MAX_RETRY_WAIT,
        status_callback: Callable[[str], None] | None = None,
        throttle_seconds: float = THROTTLE_SECONDS,
    ):
        self.max_retries = max_retries
        self.max_retry_wait = max_retry_wait
        self.status_callback = status_callback or _default_status_callback
        self.throttle_seconds = throttle_seconds
        self._client: httpx.Client | None = None
        self._last_request_time: float = 0.0

    @property
    def client(self) -> httpx.Client:
        if self._client is None:
            self._client = httpx.Client(
                headers={"User-Agent": f"arxivy/{__version__} (https://github.com/mrshu/arxivy)"},
                timeout=30.0,
            )
        return self._client

    def __enter__(self) -> ArxivClient:
        return self

    def __exit__(self, *args: Any) -> None:
        self.close()

    def close(self) -> None:
        if self._client is not None:
            self._client.close()
            self._client = None

    def _throttle(self) -> None:
        """Enforce minimum delay between requests (arXiv asks for 3s)."""
        if self._last_request_time > 0:
            elapsed = time.monotonic() - self._last_request_time
            remaining = self.throttle_seconds - elapsed
            if remaining > 0:
                time.sleep(remaining)

    def _request(self, params: dict[str, Any]) -> str:
        """Make a throttled, retried GET request to the arXiv API.

        Returns the raw XML response text.
        """
        last_error: Exception | None = None

        for attempt in range(self.max_retries + 1):
            try:
                self._throttle()
                self._last_request_time = time.monotonic()

                response = self.client.get(BASE_URL, params=params)

                if response.status_code == 200:
                    return response.text

                # Retry on 5xx
                if response.status_code >= 500:
                    last_error = ArxivError(
                        message=f"arXiv API returned {response.status_code}",
                        code="SERVER_ERROR",
                    )
                    if attempt < self.max_retries:
                        wait = self._backoff_wait(attempt)
                        self._report_retry(wait, attempt)
                        time.sleep(wait)
                        continue
                    raise last_error

                # Non-retryable HTTP error
                raise ArxivError(
                    message=f"arXiv API returned {response.status_code}",
                    code="API_ERROR",
                    suggestion="Check the query parameters",
                )

            except httpx.RequestError as e:
                last_error = NetworkError(str(e))
                if attempt < self.max_retries:
                    wait = self._backoff_wait(attempt)
                    self._report_retry(wait, attempt)
                    time.sleep(wait)
                    continue
                raise last_error

        # Should not reach here
        if last_error:
            raise last_error
        raise ArxivError(message="Request failed", code="UNKNOWN")

    def _backoff_wait(self, attempt: int) -> float:
        """Calculate exponential backoff with jitter."""
        wait = min(2.0 ** attempt, self.max_retry_wait)
        jitter = wait * 0.25 * (random.random() * 2 - 1)
        return max(0.5, wait + jitter)

    def _report_retry(self, wait_seconds: float, attempt: int) -> None:
        self.status_callback(
            f"Retrying ({attempt + 1}/{self.max_retries}) in {int(wait_seconds)}s..."
        )

    # ── Public API ──────────────────────────────────────────────

    def search(
        self,
        query: str,
        limit: int = 10,
        offset: int = 0,
        category: str | None = None,
        sort_by: str | None = None,
        sort_order: str | None = None,
    ) -> dict[str, Any]:
        """Search arXiv papers.

        Args:
            query: Free-text search query.
            limit: Maximum number of results (default 10).
            offset: Pagination offset.
            category: Filter by arXiv category (e.g. "cs.AI").
            sort_by: One of "relevance", "lastUpdatedDate", "submittedDate".
            sort_order: "ascending" or "descending".

        Returns:
            Dict with "results" (list of paper dicts) and "meta".
        """
        search_query = f"all:{query}"
        if category:
            search_query = f"cat:{category} AND {search_query}"

        params: dict[str, Any] = {
            "search_query": search_query,
            "start": offset,
            "max_results": limit,
        }
        if sort_by:
            params["sortBy"] = sort_by
        if sort_order:
            params["sortOrder"] = sort_order

        xml_text = self._request(params)
        entries, meta = _parse_feed(xml_text)
        meta["query"] = query
        if category:
            meta["category"] = category
        return {"results": entries, "meta": meta}

    def get_paper(self, arxiv_id: str) -> Paper:
        """Fetch a single paper by arXiv ID.

        Args:
            arxiv_id: arXiv identifier (e.g. "1706.03762", URL, or old-style).

        Returns:
            Paper dict.

        Raises:
            NotFoundError: If the paper doesn't exist.
        """
        normalized = _normalize_arxiv_id(arxiv_id)
        params: dict[str, Any] = {"id_list": normalized, "max_results": 1}

        xml_text = self._request(params)
        entries, _ = _parse_feed(xml_text)

        if not entries:
            raise NotFoundError(arxiv_id)

        return entries[0]

    def get_papers(self, arxiv_ids: list[str]) -> list[Paper]:
        """Fetch multiple papers by arXiv IDs (batch).

        Args:
            arxiv_ids: List of arXiv identifiers.

        Returns:
            List of paper dicts.
        """
        normalized = [_normalize_arxiv_id(aid) for aid in arxiv_ids]
        id_list = ",".join(normalized)
        params: dict[str, Any] = {"id_list": id_list, "max_results": len(normalized)}

        xml_text = self._request(params)
        entries, _ = _parse_feed(xml_text)
        return entries

    def get_new(
        self,
        category: str,
        limit: int = 10,
        offset: int = 0,
    ) -> dict[str, Any]:
        """Get recent papers in a category.

        Args:
            category: arXiv category (e.g. "cs.AI").
            limit: Maximum number of results.
            offset: Pagination offset.

        Returns:
            Dict with "results" and "meta".
        """
        params: dict[str, Any] = {
            "search_query": f"cat:{category}",
            "start": offset,
            "max_results": limit,
            "sortBy": "submittedDate",
            "sortOrder": "descending",
        }

        xml_text = self._request(params)
        entries, meta = _parse_feed(xml_text)
        meta["category"] = category
        return {"results": entries, "meta": meta}
