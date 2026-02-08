"""arxivy - CLI for the arXiv API, for humans and agents alike."""

from importlib.metadata import PackageNotFoundError, version

try:
    __version__ = version("arxivy")
except PackageNotFoundError:
    __version__ = "0.0.0-dev"
