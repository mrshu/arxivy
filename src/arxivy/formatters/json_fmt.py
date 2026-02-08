"""JSON output formatting."""

from __future__ import annotations

import json
from dataclasses import asdict, is_dataclass
from typing import Any


def _make_serializable(obj: Any) -> Any:
    """Recursively convert dataclass instances to dicts for JSON serialization."""
    if is_dataclass(obj) and not isinstance(obj, type):
        return asdict(obj)
    if isinstance(obj, list):
        return [_make_serializable(item) for item in obj]
    if isinstance(obj, dict):
        return {k: _make_serializable(v) for k, v in obj.items()}
    return obj


def format_json(
    data: Any,
    meta: dict[str, Any] | None = None,
    pretty: bool = False,
) -> str:
    """Format data as JSON.

    Args:
        data: Paper data — a single Paper, list of Papers, or
              a dict with "results" and "meta" keys.
        meta: Optional metadata to include.
        pretty: If True, pretty-print with indentation.

    Returns:
        JSON string.
    """
    indent = 2 if pretty else None

    data = _make_serializable(data)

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


def format_error_json(error_dict: dict[str, Any], pretty: bool = False) -> str:
    """Format an error dict as JSON.

    Args:
        error_dict: Error dict from ArxivError.to_dict().
        pretty: If True, pretty-print with indentation.

    Returns:
        JSON string.
    """
    indent = 2 if pretty else None
    return json.dumps(error_dict, indent=indent, ensure_ascii=False)
