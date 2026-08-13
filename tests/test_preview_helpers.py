"""Tests for preview_helpers functions."""
from pathlib import Path
import json
import pytest
from src.utils.preview_helpers import (
    _list_recent_dates, _load_review_for_date, _build_platform_card,
    _extract_title, _strip_title, _find_images, OUTPUT_ROOT, DATE_RE,
)


# ---- DATE_RE ----

def test_date_re_accepts_valid_format():
    assert DATE_RE.match("2026-08-12")


def test_date_re_rejects_invalid_format():
    assert not DATE_RE.match("2026-8-12")
    assert not DATE_RE.match("2026-13-01")
    assert not DATE_RE.match("not-a-date")


# ---- _list_recent_dates ----

def test_list_recent_dates_returns_empty_when_no_output(tmp_path, monkeypatch):
    monkeypatch.setattr("src.utils.preview_helpers.OUTPUT_ROOT", tmp_path / "missing")
    assert _list_recent_dates() == []


def test_list_recent_dates_filters_invalid_dirs(tmp_path, monkeypatch):
    monkeypatch.setattr("src.utils.preview_helpers.OUTPUT_ROOT", tmp_path)
    (tmp_path / "2026-08-12").mkdir()
    (tmp_path / "2026-08-12" / "wechat.md").write_text("x")
    (tmp_path / "not-a-date").mkdir()
    (tmp_path / "not-a-date" / "wechat.md").write_text("x")
    dates = _list_recent_dates()
    assert "2026-08-12" in dates
    assert "not-a-date" not in dates


def test_list_recent_dates_caps_at_limit(tmp_path, monkeypatch):
    monkeypatch.setattr("src.utils.preview_helpers.OUTPUT_ROOT", tmp_path)
    for i in range(20):
        d = f"2026-08-{i+1:02d}"
        (tmp_path / d).mkdir()
        (tmp_path / d / "wechat.md").write_text("x")
    dates = _list_recent_dates(days=5)
    assert len(dates) == 5


def test_list_recent_dates_only_dirs_with_md(tmp_path, monkeypatch):
    monkeypatch.setattr("src.utils.preview_helpers.OUTPUT_ROOT", tmp_path)
    (tmp_path / "2026-08-12").mkdir()  # no .md
    (tmp_path / "2026-08-13").mkdir()
    (tmp_path / "2026-08-13" / "wechat.md").write_text("x")
    dates = _list_recent_dates()
    assert "2026-08-13" in dates
    assert "2026-08-12" not in dates


# ---- _load_review_for_date ----

def test_load_review_returns_empty_when_file_missing(tmp_path, monkeypatch):
    monkeypatch.setattr("src.utils.preview_helpers.project_root", lambda: tmp_path)
    assert _load_review_for_date("2026-08-12") == {}


def test_load_review_handles_invalid_json(tmp_path, monkeypatch):
    monkeypatch.setattr("src.utils.preview_helpers.project_root", lambda: tmp_path)
    review_dir = tmp_path / "data" / "review_reports"
    review_dir.mkdir(parents=True)
    (review_dir / "2026-08-12.json").write_text("not json")
    assert _load_review_for_date("2026-08-12") == {}


def test_load_review_parses_valid_json(tmp_path, monkeypatch):
    monkeypatch.setattr("src.utils.preview_helpers.project_root", lambda: tmp_path)
    review_dir = tmp_path / "data" / "review_reports"
    review_dir.mkdir(parents=True)
    payload = {"date": "2026-08-12", "platforms": {"wechat": {"sensitivity": {"pass": True}}}}
    (review_dir / "2026-08-12.json").write_text(json.dumps(payload))
    result = _load_review_for_date("2026-08-12")
    assert result["platforms"]["wechat"]["sensitivity"]["pass"] is True


# ---- _extract_title / _strip_title ----

def test_extract_title():
    md = "# 静夜思\n\nbody content"
    assert _extract_title(md) == "静夜思"


def test_extract_title_returns_none_without_hash():
    assert _extract_title("no title here") is None


def test_strip_title_removes_first_line():
    md = "# Title\n\nbody\n\nmore body"
    assert _strip_title(md) == "body\n\nmore body"


def test_strip_title_returns_full_when_no_title():
    md = "no title here\n\nbody"
    assert _strip_title(md) == md


# ---- _find_images ----

def test_find_images_returns_sorted_paths(tmp_path):
    (tmp_path / "xiaohongshu_2.png").write_bytes(b"x")
    (tmp_path / "xiaohongshu_1.png").write_bytes(b"x")
    (tmp_path / "wechat_1.png").write_bytes(b"x")
    paths = _find_images(tmp_path, "xiaohongshu", "2026-08-12")
    assert paths == [
        "/output/2026-08-12/images/xiaohongshu_1.png",
        "/output/2026-08-12/images/xiaohongshu_2.png",
    ]


def test_find_images_empty_when_dir_missing(tmp_path):
    assert _find_images(tmp_path / "nope", "wechat", "2026-08-12") == []


def test_find_images_caps_at_limit(tmp_path):
    for i in range(30):
        (tmp_path / f"wechat_{i+1}.png").write_bytes(b"x")
    paths = _find_images(tmp_path, "wechat", "2026-08-12", limit=5)
    assert len(paths) == 5


# ---- _build_platform_card ----

def test_build_platform_card_returns_ready(tmp_path, monkeypatch):
    monkeypatch.setattr("src.utils.preview_helpers.project_root", lambda: tmp_path)
    out_dir = tmp_path
    (out_dir / "wechat.md").write_text("# 静夜思\n\n李白写了静夜思。", encoding="utf-8")
    images = out_dir / "images"
    images.mkdir()
    (images / "wechat_1.png").write_bytes(b"\x89PNG_FAKE")
    (images / "wechat_audio.mp3").write_bytes(b"FAKE_MP3")

    card = _build_platform_card(out_dir, "wechat", "2026-08-12")
    assert card["status"] == "ready"
    assert card["title"] == "静夜思"
    assert "李白写了静夜思" in card["body"]
    assert card["images"] == ["/output/2026-08-12/images/wechat_1.png"]
    assert card["audio_available"] is True
    assert card["review"] is None  # no review JSON


def test_build_platform_card_returns_read_failed_on_corrupt_file(tmp_path, monkeypatch):
    """Corrupt markdown file should not crash; return safe read_failed card."""
    monkeypatch.setattr("src.utils.preview_helpers.project_root", lambda: tmp_path)
    out_dir = tmp_path
    # Create a binary file with .md extension that can't be decoded as UTF-8
    (out_dir / "wechat.md").write_bytes(b"\xff\xfe\x00\x01invalid utf-8")
    card = _build_platform_card(out_dir, "wechat", "2026-08-12")
    assert card["status"] == "read_failed"
    assert card["title"] == "（读取失败）"
    assert card["body"] == ""
    assert card["images"] == []
    assert card["audio_available"] is False
    assert card["review"] is None


def test_build_platform_card_returns_read_failed_when_md_missing(tmp_path, monkeypatch):
    """Simulate race: .md deleted between exists() check and read_text()."""
    monkeypatch.setattr("src.utils.preview_helpers.project_root", lambda: tmp_path)
    out_dir = tmp_path

    def fake_read_text(self, **kwargs):
        raise FileNotFoundError(f"No such file: {self}")

    monkeypatch.setattr(Path, "read_text", fake_read_text)
    card = _build_platform_card(out_dir, "wechat", "2026-08-12")
    assert card["status"] == "read_failed"


def test_find_images_rejects_malformed_date(tmp_path):
    """DATE_RE guard: invalid date_str should raise ValueError."""
    with pytest.raises(ValueError, match="invalid date_str"):
        _find_images(tmp_path, "wechat", "not-a-date")
