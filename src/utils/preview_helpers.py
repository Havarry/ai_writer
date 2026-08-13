"""Helpers for HTML preview panel.

Functions:
- _list_recent_dates(days): list YYYY-MM-DD dirs in OUTPUT_ROOT that have >= 1 .md
- _load_review_for_date(date_str): load Kimi review JSON from data/review_reports/
- _build_platform_card(out_dir, platform, date_str): construct preview card dict
- _extract_title(md): get first "# xxx" line
- _strip_title(md): remove first title line
- _find_images(images_dir, platform, date_str, limit=20): sorted list of URL paths
"""
from pathlib import Path
from typing import Optional
import json
import re
from src.utils.config import project_root


OUTPUT_ROOT = project_root() / "output"
DATE_RE = re.compile(r"^\d{4}-(?:0[1-9]|1[0-2])-(?:0[1-9]|[12]\d|3[01])$")


def _list_recent_dates(days: int = 14) -> list:
    """List dates in OUTPUT_ROOT that contain >= 1 .md file, newest first."""
    if not OUTPUT_ROOT.exists():
        return []
    result = []
    for p in sorted(OUTPUT_ROOT.iterdir(), reverse=True):
        if p.is_dir() and DATE_RE.match(p.name) and any(p.glob("*.md")):
            result.append(p.name)
        if len(result) >= days:
            break
    return result


def _load_review_for_date(date_str: str) -> dict:
    """Load Kimi review JSON from data/review_reports/<date_str>.json; {} if missing/invalid."""
    path = project_root() / "data" / "review_reports" / f"{date_str}.json"
    if not path.exists():
        return {}
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (json.JSONDecodeError, OSError):
        return {}


def _build_platform_card(out_dir: Path, platform: str, date_str: str) -> dict:
    """Construct one platform's preview card data.

    Returns a read_failed card on any I/O or decoding error so the dashboard
    never 500s on a corrupt output file.
    """
    try:
        md_path = out_dir / f"{platform}.md"
        md_content = md_path.read_text(encoding="utf-8")
        title = _extract_title(md_content) or "（无标题）"
        body = _strip_title(md_content)
        images = _find_images(out_dir / "images", platform, date_str)
        audio_available = (out_dir / "images" / f"{platform}_audio.mp3").exists()
        review = _load_review_for_date(date_str).get("platforms", {}).get(platform)
        return {
            "status": "ready",
            "title": title,
            "body": body,
            "images": images,
            "audio_available": audio_available,
            "review": review,
        }
    except (OSError, UnicodeDecodeError):
        return {
            "status": "read_failed",
            "title": "（读取失败）",
            "body": "",
            "images": [],
            "audio_available": False,
            "review": None,
        }


def _extract_title(md: str) -> Optional[str]:
    """Extract title from first '# xxx' line."""
    for line in md.split("\n"):
        if line.startswith("# "):
            return line[2:].strip()
    return None


def _strip_title(md: str) -> str:
    """Remove first title line, return rest of body."""
    lines = md.split("\n")
    if lines and lines[0].startswith("# "):
        return "\n".join(lines[1:]).strip()
    return md


def _find_images(images_dir: Path, platform: str, date_str: str, limit: int = 20) -> list:
    """Return URL paths to <platform>_*.png images.

    Raises ValueError if date_str is malformed. Callers should validate
    before passing user input; this is a defensive assertion.
    """
    if not DATE_RE.match(date_str):
        raise ValueError(f"invalid date_str: {date_str!r}")
    if not images_dir.exists():
        return []
    paths = sorted(images_dir.glob(f"{platform}_*.png"))[:limit]
    return [f"/output/{date_str}/images/{p.name}" for p in paths]
