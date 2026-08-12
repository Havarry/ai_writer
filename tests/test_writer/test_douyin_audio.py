"""Tests for douyin adapter with_audio=True."""
import json
import subprocess
from pathlib import Path
from unittest.mock import patch, MagicMock
import pytest
from src.writer.platforms.douyin import DouyinAdapter
from tests.test_writer.test_remaining_platforms import make_seed


def _completed(stdout="", returncode=0, stderr=""):
    p = MagicMock(spec=subprocess.CompletedProcess)
    p.returncode = returncode
    p.stdout = stdout
    p.stderr = stderr
    return p


def _sample_douyin_body():
    # douyin body must be 50-100 chars per adapter validation
    return "这是 50 字符的合规抖音正文，能通过长度校验。" + "补" * 30


def test_with_audio_true_generates_mp3():
    sample = {
        "title": "测试抖音",
        "body": _sample_douyin_body(),
        "tags": ["李白"],
        "first_image_visual": "月光下胡床",
    }
    mock_resp = MagicMock(text=json.dumps(sample, ensure_ascii=False))

    def fake_mmx_tts(cmd, **kwargs):
        out_idx = cmd.index("--out")
        path = Path(cmd[out_idx + 1])
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(b"FAKE_MP3")
        return _completed(stdout=json.dumps({"saved": str(path)}))

    adapter = DouyinAdapter(with_audio=True)
    with patch.object(adapter.client, "complete", return_value=mock_resp):
        with patch("src.minimax_cli.runner.subprocess.run", side_effect=fake_mmx_tts):
            content = adapter.render(make_seed(), tone="脑洞")
    assert content.meta.get("audio_path") is not None
    assert content.meta["audio_path"].endswith(".mp3")


def test_with_audio_false_skips_mp3():
    sample = {
        "title": "测试",
        "body": _sample_douyin_body(),
        "tags": ["x"],
        "first_image_visual": "x",
    }
    mock_resp = MagicMock(text=json.dumps(sample, ensure_ascii=False))

    tts_called = []
    def fake_mmx_tts(cmd, **kwargs):
        tts_called.append(True)
        return _completed(stdout=json.dumps({"saved": "/tmp/x.mp3"}))

    adapter = DouyinAdapter(with_audio=False)
    with patch.object(adapter.client, "complete", return_value=mock_resp):
        with patch("src.minimax_cli.runner.subprocess.run", side_effect=fake_mmx_tts):
            content = adapter.render(make_seed(), tone="脑洞")
    assert content.meta.get("audio_path") is None
    assert tts_called == []


def test_to_markdown_includes_audio_link():
    sample = {
        "title": "测试",
        "body": _sample_douyin_body(),
        "tags": ["x"],
        "first_image_visual": "x",
    }
    mock_resp = MagicMock(text=json.dumps(sample, ensure_ascii=False))

    def fake_mmx_tts(cmd, **kwargs):
        out_idx = cmd.index("--out")
        path = Path(cmd[out_idx + 1])
        path.write_bytes(b"x")
        return _completed(stdout=json.dumps({"saved": str(path)}))

    adapter = DouyinAdapter(with_audio=True)
    with patch.object(adapter.client, "complete", return_value=mock_resp):
        with patch("src.minimax_cli.runner.subprocess.run", side_effect=fake_mmx_tts):
            content = adapter.render(make_seed(), tone="脑洞")
            md = adapter.to_markdown(content)
    assert ".mp3" in md
