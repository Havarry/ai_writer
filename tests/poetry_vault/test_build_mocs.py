"""Tests for build_mocs.py (Task 9).

Tests:
- scan_poets: counts unique authors across markdown files
- scan_poets: strips stray []/[[]] chars from malformed author names
- get_dynasty: maps known poets to 唐/宋, unknown to 历代
- build_all_mocs: writes poet pages into dynasty subdirs (唐代/宋代/历代)
- make_poet_page: includes Dataview query block
- make_top_moc: includes six knowledge axes
"""
import tempfile
from pathlib import Path

from scripts.poetry_vault.build_mocs import (
    scan_poets,
    make_poet_page,
    make_top_moc,
    build_all_mocs,
    get_dynasty,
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


def test_scan_poets_strips_stray_brackets(tmp_path):
    """Author names with stray []/[[]] chars are cleaned to a clean name.

    Before fix: filenames like `李[白.md` and `[[王维]].md` were produced.
    After fix: all bracket characters are stripped → clean Chinese name.
    """
    poetry_root = tmp_path / "02 Resources" / "诗"
    poetry_root.mkdir(parents=True)

    # Malformed: bracket inside the name
    (poetry_root / "诗1.md").write_text(
        '---\nauthor: "[[李[白]]]"\n---\n# 静夜思',
        encoding="utf-8",
    )
    # Bare-name fallback would keep [[]]  (unmatched brackets in frontmatter)
    (poetry_root / "诗2.md").write_text(
        '---\nauthor: "[[王维]]"\n---\n# 山居秋暝',
        encoding="utf-8",
    )

    poets = scan_poets(tmp_path)
    # No bracket chars in the resulting author name
    for name in poets.keys():
        assert "[" not in name, f"name '{name}' should not contain '['"
        assert "]" not in name, f"name '{name}' should not contain ']'"
    # Both authors map to clean names
    assert "李白" in poets
    assert "王维" in poets


def test_get_dynasty_known_poets():
    """Known poets map to their actual dynasty bucket."""
    assert get_dynasty("李白") == "唐"
    assert get_dynasty("杜甫") == "唐"
    assert get_dynasty("王维") == "唐"
    assert get_dynasty("苏轼") == "宋"
    assert get_dynasty("辛弃疾") == "宋"
    assert get_dynasty("李清照") == "宋"


def test_get_dynasty_unknown_falls_back_to_lidai():
    """Unknown authors fall through to the 历代 bucket."""
    assert get_dynasty("无名氏") == "历代"
    assert get_dynasty("Some Unknown Poet") == "历代"


def test_build_all_mocs_creates_dynasty_subdirs(tmp_path):
    """Poet pages are written under 诗人/<dynasty>/ subdirs, not flat."""
    poetry_root = tmp_path / "02 Resources" / "诗"
    poetry_root.mkdir(parents=True)
    (poetry_root / "诗1.md").write_text(
        '---\nauthor: "[[李白]]"\n---\n', encoding="utf-8"
    )
    (poetry_root / "诗2.md").write_text(
        '---\nauthor: "[[苏轼]]"\n---\n', encoding="utf-8"
    )
    (poetry_root / "诗3.md").write_text(
        '---\nauthor: "[[无名氏]]"\n---\n', encoding="utf-8"
    )

    n = build_all_mocs(tmp_path, verbose=False)
    assert n == 3

    poets_root = tmp_path / "02 Resources" / "诗人"
    assert (poets_root / "唐代" / "李白.md").exists()
    assert (poets_root / "宋代" / "苏轼.md").exists()
    assert (poets_root / "历代" / "无名氏.md").exists()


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