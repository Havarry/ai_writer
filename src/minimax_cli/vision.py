"""Parse mmx vision describe stdout into VisionResult.

Real mmx 1.0.19 schema (--output json):
{
    "content": "Chinese description...",
    "base_resp": {"status_code": 0, "status_msg": "success"}
}
"""
import json
from dataclasses import dataclass
from src.minimax_cli.errors import MmXParseError


@dataclass
class VisionResult:
    description: str
    base_resp_status: int


def _parse_vision_response(proc) -> VisionResult:
    raw = (proc.stdout or "").strip()
    if not raw:
        raise MmXParseError(raw="<empty stdout>", reason="empty response")
    try:
        data = json.loads(raw)
    except json.JSONDecodeError as e:
        raise MmXParseError(raw=raw, reason=f"invalid json: {e}") from e
    if not isinstance(data, dict):
        raise MmXParseError(raw=raw, reason="top-level not an object")
    if "content" not in data:
        raise MmXParseError(raw=raw, reason="missing 'content' field")
    description = str(data.get("content", ""))
    base_resp = data.get("base_resp", {}) or {}
    return VisionResult(
        description=description,
        base_resp_status=int(base_resp.get("status_code", 0)),
    )