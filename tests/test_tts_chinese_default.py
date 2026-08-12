"""Test TTS default voice is Chinese, not English."""
import subprocess
from pathlib import Path
from unittest.mock import patch, MagicMock
import pytest
from src.audio_gen.tts import TTSGenerator


def test_default_voice_is_chinese(tmp_path, monkeypatch):
    """Hardcoded default (no env var) should be Chinese_expressive_narrator."""
    monkeypatch.delenv("MINIMAX_VOICE_DEFAULT", raising=False)
    captured = {}
    def fake_run(cmd, **kwargs):
        captured["cmd"] = cmd
        out_idx = cmd.index("--out")
        Path(cmd[out_idx + 1]).write_bytes(b"x")
        p = MagicMock(spec=subprocess.CompletedProcess)
        p.returncode = 0
        p.stdout = '{"saved": "' + cmd[out_idx + 1] + '"}'
        p.stderr = ""
        return p
    tts = TTSGenerator(output_dir=tmp_path)
    with patch("src.minimax_cli.runner.subprocess.run", side_effect=fake_run):
        tts.synthesize("你好", filename="x.mp3")
    voice_idx = captured["cmd"].index("--voice")
    assert captured["cmd"][voice_idx + 1] == "Chinese_expressive_narrator"


def test_explicit_voice_still_works(tmp_path, monkeypatch):
    """Passing voice= explicitly should still override default."""
    monkeypatch.delenv("MINIMAX_VOICE_DEFAULT", raising=False)
    captured = {}
    def fake_run(cmd, **kwargs):
        captured["cmd"] = cmd
        out_idx = cmd.index("--out")
        Path(cmd[out_idx + 1]).write_bytes(b"x")
        p = MagicMock(spec=subprocess.CompletedProcess)
        p.returncode = 0
        p.stdout = '{"saved": "' + cmd[out_idx + 1] + '"}'
        p.stderr = ""
        return p
    tts = TTSGenerator(output_dir=tmp_path)
    with patch("src.minimax_cli.runner.subprocess.run", side_effect=fake_run):
        tts.synthesize("hi", filename="x.mp3", voice="English_expressive_narrator")
    voice_idx = captured["cmd"].index("--voice")
    assert captured["cmd"][voice_idx + 1] == "English_expressive_narrator"
