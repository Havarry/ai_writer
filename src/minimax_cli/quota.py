"""Parse mmx quota panel output.

Interface-only for now — not called by src/pipeline.py. Provides a
stable parse_quota(stdout) -> dict that the next spec (new capabilities)
can integrate as a preflight health check.

Recognized fields:
- generic_remaining_pct: int (0-100)
- video_remaining: int
- video_quota: int
"""
import re


_GENERIC_RE = re.compile(r"通用\s+剩余\s+(\d+)%")
_VIDEO_RE = re.compile(r"视频\s+剩余\s+(\d+)\s*/\s*(\d+)")


def parse_quota(stdout: str) -> dict:
    """Parse mmx quota panel stdout. Returns dict with recognized fields; missing fields are absent."""
    if not stdout or not isinstance(stdout, str):
        return {}
    result = {}
    m = _GENERIC_RE.search(stdout)
    if m:
        result["generic_remaining_pct"] = int(m.group(1))
    m = _VIDEO_RE.search(stdout)
    if m:
        result["video_remaining"] = int(m.group(1))
        result["video_quota"] = int(m.group(2))
    return result
