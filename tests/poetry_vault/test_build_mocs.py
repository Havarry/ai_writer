"""Tests for build_mocs.py (Task 9).

Tests:
- scan_poets: counts unique authors across markdown files
- make_poet_page: includes Dataview query block
- make_top_moc: includes six knowledge axes
"""
import tempfile
from pathlib import Path

from scripts.poetry_vault.build_mocs import (
    scan_poets,
    make_poet_page,
    make_top_moc,
)


def test_scan_poets_returns_unique_authors(tmp_path):
    """scan_poets counts each author once per file (and dedupes across files)."""
    poetry_root = tmp_path / "02 Resources" / "诗"
    poetry_root.mkdir(parents=True)

    (poetry_root / "诗1.md").write_text(
        "---\nauthor: \"[[李白]]\"\n---\n# 静夜思",
        encoding="utf-8",
    )
    (poetry_root / "诗2.md").write_text(
        "---\nauthor: \"[[李白]]\"\n---\n# 月下独酌",
        encoding="utf-8",
    )
    (poetry_root / "诗3.md").write_text(
        "---\nauthor: \"[[杜甫]]\"\n---\n# 春望",
        encoding="utf-8",
    )

    poets = scan_poets(tmp_path)
    assert poets == {"李白": 2, "杜甫": 1}


def test_make_poet_page_includes_dataview():
    """Poet page must contain a Dataview block referencing the author link."""
    md = make_poet_page("李白", count=5)
    assert "type: 诗人" in md
    assert "title: 李白" in md
    assert "dataview" in md
    assert "[[李白]]" in md
    # frontmatter delimiters
    assert md.startswith("---")


def test_make_top_moc_includes_six_axes():
    """Top MOC must link to all six knowledge axes (诗/词/曲/诗人/主题/意象/典故)."""
    md = make_top_moc()
    # Frontmatter
    assert md.startswith("---")
    assert "type: MOC" in md
    # Six axes linked somewhere
    assert "诗" in md
    assert "词" in md
    assert "诗人" in md
    assert "主题" in md
    assert "意象" in md
    assert "典故" in md