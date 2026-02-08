"""Public API surface for arxivy."""

from arxivy.api.client import ArxivClient
from arxivy.api.errors import ArxivError, NetworkError, NotFoundError
from arxivy.models import Author, Paper, PaperListResult

__all__ = [
    "ArxivClient",
    "ArxivError",
    "Author",
    "NetworkError",
    "NotFoundError",
    "Paper",
    "PaperListResult",
]
