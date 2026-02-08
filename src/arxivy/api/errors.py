"""Error types for arxivy's arXiv API integration."""

from __future__ import annotations

from typing import Any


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

