"""Tests that app.py renders 2-platform grid."""
import datetime
from pathlib import Path
import pytest


def test_preview_date_returns_2_platform_grid(tmp_path, monkeypatch):
    """Verify /preview/<date> renders only 2 cards."""
    monkeypatch.setattr("src.utils.preview_helpers.OUTPUT_ROOT", tmp_path)
    monkeypatch.setattr("src.app.OUTPUT_ROOT", tmp_path)
    out_dir = tmp_path / "2026-08-13"
    out_dir.mkdir()
    for p in ["wechat", "toutiao"]:
        (out_dir / f"{p}.md").write_text(f"# {p} t\n\nbody")
        img_dir = out_dir / "images"
        img_dir.mkdir(exist_ok=True)
        (img_dir / f"{p}_1.png").write_bytes(b"\x89PNG_FAKE")
    from tests.test_app import client
    resp = client.get("/preview/2026-08-13")
    assert resp.status_code == 200
    assert "wechat" in resp.text
    assert "toutiao" in resp.text
    assert "xiaohongshu" not in resp.text
    assert "zhihu" not in resp.text
    assert "douyin" not in resp.text


def test_api_today_returns_2_platforms(tmp_path, monkeypatch):
    """Verify /api/today lists only 2 platforms."""
    monkeypatch.setattr("src.utils.preview_helpers.OUTPUT_ROOT", tmp_path)
    monkeypatch.setattr("src.app.OUTPUT_ROOT", tmp_path)
    today = datetime.date.today().isoformat()
    out_dir = tmp_path / today
    out_dir.mkdir()
    (out_dir / "wechat.md").write_text("# t\n\nb")
    (out_dir / "toutiao.md").write_text("# t\n\nb")
    from tests.test_app import client
    resp = client.get("/api/today")
    assert resp.status_code == 200
    data = resp.json()
    assert "date" in data
    assert "platforms" in data
    platforms = data["platforms"]
    assert "xiaohongshu" not in platforms
    assert "zhihu" not in platforms
    assert "douyin" not in platforms
