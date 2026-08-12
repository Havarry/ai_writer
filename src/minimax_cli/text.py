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
    """Parse a CompletedProcess into CompletionResult. Raise MmXParseError on bad JSON.

    Real mmx 1.0.19 schema (Anthropic Messages-compatible):
    {
        "id": "...",
        "type": "message",
        "role": "assistant",
        "model": "MiniMax-M3",
        "content": [{"type": "text", "text": "..."}],
        "usage": {"input_tokens": N, "output_tokens": N, ...},
        "stop_reason": "end_turn",
        "base_resp": {"status_code": 0, "status_msg": ""}
    }
    """
    raw = (proc.stdout or "").strip()
    if not raw:
        raise MmXParseError(raw="<empty stdout>", reason="empty response")
    try:
        data = json.loads(raw)
    except json.JSONDecodeError as e:
        raise MmXParseError(raw=raw, reason=f"invalid json: {e}") from e
    if not isinstance(data, dict):
        raise MmXParseError(raw=raw, reason="top-level not an object")

    # text lives in content[0]["text"] (Anthropic Messages format)
    text = None
    content = data.get("content")
    if isinstance(content, list) and content:
        first = content[0]
        if isinstance(first, dict) and isinstance(first.get("text"), str):
            text = first["text"]
    if text is None:
        # Fallback: maybe a CLI variant returns flat {"text": "..."}
        flat = data.get("text")
        if isinstance(flat, str):
            text = flat
    if text is None:
        raise MmXParseError(raw=raw, reason="missing content[0].text")

    usage = data.get("usage", {}) or {}
    model = data.get("model") or "MiniMax-M3"
    return CompletionResult(
        text=text,
        input_tokens=int(usage.get("input_tokens", 0)),
        output_tokens=int(usage.get("output_tokens", 0)),
        model=model,
    )