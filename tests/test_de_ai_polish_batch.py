"""Tests for batched de-AI polish."""
import json
from unittest.mock import patch, MagicMock
import pytest
from src.writer.platforms.base import PlatformContent
from src.writer.de_ai_polish import polish_all_batched


def _pc(platform, body, title="T"):
    return PlatformContent(platform=platform, title=title, body=body, tags=["x"], image_prompts=["x"])


def test_polish_all_batched_calls_m3_once():
    """5 platforms → 1 M3 call (not 5)."""
    contents = {p: _pc(p, f"{p} body") for p in ["wechat", "xiaohongshu", "toutiao", "zhihu", "douyin"]}

    call_count = [0]
    def fake_complete(*args, **kwargs):
        call_count[0] += 1
        ret = MagicMock()
        ret.text = json.dumps({
            "polished": {p: f"polished {p} body" for p in contents.keys()}
        }, ensure_ascii=False)
        return ret

    with patch("src.writer.de_ai_polish.MinimaxClient") as mock_cls:
        mock_cls.return_value.complete.side_effect = fake_complete
        result = polish_all_batched(contents)

    assert call_count[0] == 1
    assert result["wechat"].body == "polished wechat body"
    assert result["xiaohongshu"].body == "polished xiaohongshu body"


def test_polish_all_batched_modifies_contents_in_place():
    """Return value should be the same dict object (mutates in place)."""
    contents = {p: _pc(p, f"{p} body") for p in ["wechat"]}

    with patch("src.writer.de_ai_polish.MinimaxClient") as mock_cls:
        mock_cls.return_value.complete.return_value = MagicMock(text=json.dumps({
            "polished": {"wechat": "new wechat body"}
        }))
        result = polish_all_batched(contents)
    assert result is contents
    assert contents["wechat"].body == "new wechat body"


def test_polish_all_batched_skips_unchanged_body():
    """If M3 polished == original body, don't modify (avoid double-degrading)."""
    contents = {"wechat": _pc("wechat", "same body")}

    with patch("src.writer.de_ai_polish.MinimaxClient") as mock_cls:
        mock_cls.return_value.complete.return_value = MagicMock(text=json.dumps({
            "polished": {"wechat": "same body"}
        }))
        polish_all_batched(contents)
    assert contents["wechat"].body == "same body"


def test_polish_all_batched_falls_back_to_per_platform_on_failure():
    """If batched M3 call raises, fall back to per-platform polish_all."""
    contents = {p: _pc(p, f"{p} body") for p in ["wechat", "xiaohongshu"]}

    def fake_complete(*args, **kwargs):
        raise RuntimeError("batched call failed")

    with patch("src.writer.de_ai_polish.MinimaxClient") as mock_cls:
        mock_cls.return_value.complete.side_effect = fake_complete
        with patch("src.writer.de_ai_polish.polish_all") as mock_per_platform:
            mock_per_platform.side_effect = lambda c: c  # return contents as-is
            polish_all_batched(contents)
    # Verify per-platform fallback was called
    assert mock_per_platform.called


def test_polish_all_batched_writes_meta():
    """polish_all_batched must write meta['de_ai_polish'] like polish_all does."""
    contents = {"wechat": _pc("wechat", "李白是诗人。")}  # no AI phrases → unchanged
    with patch("src.writer.de_ai_polish.MinimaxClient") as mock_cls:
        mock_cls.return_value.complete.return_value = MagicMock(text=json.dumps({
            "polished": {"wechat": "李白是诗人。"}
        }))
        polish_all_batched(contents)
    assert "de_ai_polish" in contents["wechat"].meta


def test_polish_all_batched_handles_fenced_json():
    """M3 sometimes wraps JSON in ```json ... ``` fences; batched should still parse."""
    contents = {"wechat": _pc("wechat", "old")}
    fenced_response = '```json\n{"polished": {"wechat": "new"}}\n```'
    with patch("src.writer.de_ai_polish.MinimaxClient") as mock_cls:
        mock_cls.return_value.complete.return_value = MagicMock(text=fenced_response)
        polish_all_batched(contents)
    assert contents["wechat"].body == "new"