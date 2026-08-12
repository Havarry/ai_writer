"""Parse mmx text chat stdout into CompletionResult.

The dataclass shape mirrors the existing MinimaxClient.CompletionResult
so adapters in src/writer/platforms/ don't need changes.
"""
import json
from dataclasses import dataclass
from typing import Any
from src.minimax_cli.errors import MmXParseError


@dataclass
class CompletionResult:
    text: str
    input_tokens: int
    output_tokens: int
    model: str


def _parse_text_response(proc) -> CompletionResult:
    """Parse a CompletedProcess into CompletionResult. Raise MmXParseError on bad JSON."""
    raw = (proc.stdout or "").strip()
    if not raw:
        raise MmXParseError(raw="<empty stdout>", reason="empty response")
    try:
        data = json.loads(raw)
    except json.JSONDecodeError as e:
        raise MmXParseError(raw=raw, reason=f"invalid json: {e}") from e
    if not isinstance(data, dict):
        raise MmXParseError(raw=raw, reason="top-level not an object")
    text = data.get("text")
    if not isinstance(text, str):
        raise MmXParseError(raw=raw, reason="missing or non-string 'text' field")
    usage = data.get("usage", {}) or {}
    return CompletionResult(
        text=text,
        input_tokens=int(usage.get("input_tokens", 0)),
        output_tokens=int(usage.get("output_tokens", 0)),
        model="MiniMax-M3",
    )