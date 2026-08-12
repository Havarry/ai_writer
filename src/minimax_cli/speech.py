"""Parse mmx speech synthesize stdout into SpeechResult.

Real mmx 1.0.19 schema (--output json):
{
    "saved": "/path/to/file.mp3",
    "duration_ms": 3240,
    "size_bytes": 53556,
    "sample_rate": 32000
}
"""
import json
from dataclasses import dataclass
from src.minimax_cli.errors import MmXParseError


@dataclass
class SpeechResult:
    saved_path: str
    duration_ms: int
    size_bytes: int
    sample_rate: int


def _parse_speech_response(proc) -> SpeechResult:
    raw = (proc.stdout or "").strip()
    if not raw:
        raise MmXParseError(raw="<empty stdout>", reason="empty response")
    try:
        data = json.loads(raw)
    except json.JSONDecodeError as e:
        raise MmXParseError(raw=raw, reason=f"invalid json: {e}") from e
    if not isinstance(data, dict):
        raise MmXParseError(raw=raw, reason="top-level not an object")
    if "saved" not in data:
        raise MmXParseError(raw=raw, reason="missing 'saved' field")
    return SpeechResult(
        saved_path=str(data.get("saved", "")),
        duration_ms=int(data.get("duration_ms", 0)),
        size_bytes=int(data.get("size_bytes", 0)),
        sample_rate=int(data.get("sample_rate", 0)),
    )