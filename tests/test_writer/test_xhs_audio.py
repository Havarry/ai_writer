"""Tests for xiaohongshu adapter with_audio=True."""
import json
import subprocess
from pathlib import Path
from unittest.mock import patch, MagicMock
import pytest
from src.writer.platforms.xiaohongshu import XiaohongshuAdapter
from tests.test_writer.test_remaining_platforms import make_seed


def _completed(stdout="", returncode=0, stderr=""):
    p = MagicMock(spec=subprocess.CompletedProcess)
    p.returncode = returncode
    p.stdout = stdout
    p.stderr = stderr
    return p


def _sample_body():
    return "床前明月光，疑是地上霜。这床不是床！\n\n#李白 #唐诗\n" * 5


def _fake_image_cards():
    return [
        {"text": f"卡 {i}", "visual": f"现代国风：图 {i}"} for i in range(9)
    ]


def test_with_audio_true_generates_mp3_and_sets_meta(tmp_path):
    sample = {
        "title": "测试标题 🎉",
        "body": _sample_body(),
        "tags": ["李白"],
        "image_cards": _fake_image_cards(),
    }
    mock_resp = MagicMock(text=json.dumps(sample, ensure_ascii=False))

    def fake_mmx_tts(cmd, **kwargs):
        out_idx = cmd.index("--out")
        path = Path(cmd[out_idx + 1])
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(b"FAKE_MP3")
        return _completed(stdout=json.dumps({"saved": str(path)}))

    adapter = XiaohongshuAdapter(with_audio=True)
    with patch.object(adapter.client, "complete", return_value=mock_resp):
        with patch("src.minimax_cli.runner.subprocess.run", side_effect=fake_mmx_tts):
            content = adapter.render(make_seed(), tone="脑洞")

    assert content.meta.get("audio_path") is not None
    assert content.meta["audio_path"].endswith(".mp3")
    assert Path(content.meta["audio_path"]).exists()


def test_with_audio_false_skips_mp3():
    sample = {"title": "测试", "body": _sample_body(), "tags": ["x"], "image_cards": _fake_image_cards()}
    mock_resp = MagicMock(text=json.dumps(sample, ensure_ascii=False))

    tts_called = []
    def fake_mmx_tts(cmd, **kwargs):
        tts_called.append(True)
        return _completed(stdout=json.dumps({"saved": "/tmp/x.mp3"}))

    adapter = XiaohongshuAdapter(with_audio=False)
    with patch.object(adapter.client, "complete", return_value=mock_resp):
        with patch("src.minimax_cli.runner.subprocess.run", side_effect=fake_mmx_tts):
            content = adapter.render(make_seed(), tone="脑洞")

    assert content.meta.get("audio_path") is None
    assert tts_called == []


def test_to_markdown_includes_audio_link():
    sample = {"title": "测试", "body": _sample_body(), "tags": ["x"], "image_cards": _fake_image_cards()}
    mock_resp = MagicMock(text=json.dumps(sample, ensure_ascii=False))

    def fake_mmx_tts(cmd, **kwargs):
        out_idx = cmd.index("--out")
        path = Path(cmd[out_idx + 1])
        path.write_bytes(b"x")
        return _completed(stdout=json.dumps({"saved": str(path)}))

    adapter = XiaohongshuAdapter(with_audio=True)
    with patch.object(adapter.client, "complete", return_value=mock_resp):
        with patch("src.minimax_cli.runner.subprocess.run", side_effect=fake_mmx_tts):
            content = adapter.render(make_seed(), tone="脑洞")
            md = adapter.to_markdown(content)

    assert ".mp3" in md
