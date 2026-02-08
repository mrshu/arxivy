"""JSON output formatting."""

from __future__ import annotations

import json
import sys
from typing import Any


def format_json(
    data: dict[str, Any] | list[dict[str, Any]],
    meta: dict[str, Any] | None = None,
) -> str:
    """Format data as JSON.

    Pretty-prints when stdout is a TTY, compact otherwise.

    Args:
        data: Paper data — a single paper dict, list of papers, or
              a dict with "results" and "meta" keys.
        meta: Optional metadata to include.

    Returns:
        JSON string.
    """
    indent = 2 if sys.stdout.isatty() else None

    if isinstance(data, list):
        output: dict[str, Any] = {"results": data}
        if meta:
            output["meta"] = meta
    elif isinstance(data, dict) and "results" in data:
        output = data
        if meta:
            output.setdefault("meta", {}).update(meta)
    elif isinstance(data, dict):
        output = {"result": data}
        if meta:
            output["meta"] = meta
    else:
        output = data

    return json.dumps(output, indent=indent, ensure_ascii=False)


def format_error_json(error_dict: dict[str, Any]) -> str:
    """Format an error dict as JSON.

    Args:
        error_dict: Error dict from ArxivError.to_dict().

    Returns:
        JSON string.
    """
    indent = 2 if sys.stdout.isatty() else None
    return json.dumps(error_dict, indent=indent, ensure_ascii=False)
