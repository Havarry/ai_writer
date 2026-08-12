"""Parse mmx image generate stdout into a dict with 'b64' key.

Supports two output shapes:
- Raw base64 string (preferred for --output-format base64)
- JSON object {"image_base64": "..."} (fallback)
"""
import base64
import json
import re
from src.minimax_cli.errors import MmXParseError


def _parse_image_response(proc) -> dict:
    """Return {'b64': '...'} or raise MmXParseError."""
    raw = (proc.stdout or "").strip()
    if not raw:
        raise MmXParseError(raw="<empty stdout>", reason="empty response")
    b64 = None
    try:
        data = json.loads(raw)
        if isinstance(data, dict):
            b64 = data.get("image_base64") or data.get("base64") or data.get("b64")
    except json.JSONDecodeError:
        pass
    if b64 is None:
        b64 = raw
    if not re.fullmatch(r"[A-Za-z0-9+/=\s]+", b64):
        raise MmXParseError(raw=raw[:80], reason="not valid base64 alphabet")
    try:
        base64.b64decode(b64, validate=True)
    except (ValueError, TypeError) as e:
        raise MmXParseError(raw=raw[:80], reason=f"base64 decode failed: {e}") from e
    return {"b64": b64}