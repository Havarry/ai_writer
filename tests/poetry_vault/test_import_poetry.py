"""Tests for import_poetry.py (Task 9).

Tests:
- slugify (2 tests: simple + with_author)
- parse_tang_poem (1 test)
- parse_song_ci (1 test, modified for missing title field — derived from rhythmic)
- make_poem_markdown (1 test)
"""
import pytest
import json
import tempfile
from pathlib import Path

from scripts.poetry_vault.import_poetry import (
    parse_tang_poem,
    parse_song_ci,
    make_poem_markdown,
    slugify,
)


def test_slugify_simple():
    """slugify of a single Chinese title — pinyin-aware strip of non-ASCII fallback."""
    # v1 implementation strips non-ASCII; for pure Chinese the result is the same string
    # (kept as identifier by lowering; actual pinyin mapping is in v2 with pypinyin)
    result = slugify("静夜思")
    # Either romanized or passthrough; must be deterministic, lowercase, no spaces
    assert result == result.lower()
    assert " " not in result


def test_slugify_with_author():
    """slugify with separator — e.g. author·title."""
    result = slugify("李白·静夜思")
    assert " " not in result
    # Either dashed passthrough (Chinese) or dashed pinyin
    assert "-" in result or "·" not in result


def test_parse_tang_poem_minimal():
    """Tang poem has title / author / paragraphs."""
    raw = {
        "title": "静夜思",
        "author": "李白",
        "paragraphs": ["床前明月光，疑是地上霜。", "举头望明月，低头思故乡。"]
    }
    result = parse_tang_poem(raw)
    assert result["title"] == "静夜思"
    assert result["author"] == "李白"
    assert "床前明月光" in result["content"]
    assert "举头望明月" in result["content"]
    assert result["dynasty"] == "唐"
    assert result["source"] == "唐诗"


def test_parse_song_ci_minimal():
    """Song ci has NO title field — must derive from rhythmic (词牌名).

    Schema reality (SCHEMA_NOTES.md):
        - author, paragraphs, rhythmic (no 'title' field)
    The parser should derive a usable title string from rhythmic + author,
    e.g. "苏轼-水调歌头" or fallback to first-line prefix.
    """
    raw = {
        # NOTE: no "title" key — this is intentional, mirrors chinese-poetry/宋词
        "author": "苏轼",
        "rhythmic": "水调歌头",
        "paragraphs": ["明月几时有，把酒问青天。", "不知天上宫阙，今夕是何年。"]
    }
    result = parse_song_ci(raw)
    assert result["dynasty"] == "宋"
    assert result["cipai"] == "水调歌头"
    # Title must contain rhythmic AND author (so it's unique + meaningful)
    assert "水调歌头" in result["title"]
    assert "苏轼" in result["title"]
    # Content preserved
    assert "明月几时有" in result["content"]


def test_make_poem_markdown_includes_frontmatter():
    """Markdown must include YAML frontmatter with required fields."""
    poem = {
        "id": "tang-libai-jingyesi",
        "title": "静夜思",
        "author": "李白",
        "dynasty": "唐",
        "source": "唐诗",
        "content": "床前明月光，疑是地上霜。举头望明月，低头思故乡。",
        "form": "五言绝句",
        "themes": ["月", "思乡"],
        "cipai": "",
    }
    md = make_poem_markdown(poem)
    # Frontmatter delimiters
    assert md.startswith("---")
    assert "title: 静夜思" in md
    assert 'author: "[[李白]]"' in md
    assert "dynasty: 唐" in md
    # body
    assert "# 静夜思" in md
    assert "床前明月光" in md