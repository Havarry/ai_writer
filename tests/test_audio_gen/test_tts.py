"""Tests for TTSGenerator wrapper."""
import json
import subprocess
from pathlib import Path
from unittest.mock import patch, MagicMock
import pytest
from src.audio_gen.tts import TTSGenerator, SpeechResult
from src.minimax_cli.errors import MmxError


@pytest.fixture
def tts(tmp_path):
    return TTSGenerator(output_dir=tmp_path)


def _completed(stdout="", returncode=0, stderr=""):
    p = MagicMock(spec=subprocess.CompletedProcess)
    p.returncode = returncode
    p.stdout = stdout
    p.stderr = stderr
    return p


def _fake_mmx_writer(fake_bytes=b"FAKE_MP3"):
    """Returns fake_run that mimics mmx: writes fake_bytes to --out path."""
    def fake_run(cmd, **kwargs):
        out_idx = cmd.index("--out")
        out_path = Path(cmd[out_idx + 1])
        out_path.parent.mkdir(parents=True, exist_ok=True)
        out_path.write_bytes(fake_bytes)
        saved = str(out_path)
        return _completed(stdout=json.dumps({
            "saved": saved,
            "duration_ms": 1000,
            "size_bytes": len(fake_bytes),
            "sample_rate": 32000,
        }))
    return fake_run


# ---- happy path ----

def test_synthesize_writes_mp3_and_returns_metadata(tts):
    with patch("src.minimax_cli.runner.subprocess.run", side_effect=_fake_mmx_writer()):
        result = tts.synthesize("hello", filename="hello.mp3")
    assert isinstance(result, SpeechResult)
    assert result.saved_path.endswith("hello.mp3")
    assert Path(result.saved_path).exists()
    assert Path(result.saved_path).stat().st_size > 0


def test_synthesize_uses_mmx_speech_synthesize_cmd(tts):
    captured = {}
    def fake_run(cmd, **kwargs):
        captured["cmd"] = cmd
        out_idx = cmd.index("--out")
        Path(cmd[out_idx + 1]).write_bytes(b"x")
        return _completed(stdout=json.dumps({"saved": cmd[out_idx + 1]}))

    with patch("src.minimax_cli.runner.subprocess.run", side_effect=fake_run):
        tts.synthesize("hi", filename="x.mp3", voice="Chinese_expressive_narrator")

    cmd = captured["cmd"]
    assert cmd[0:3] == ["mmx", "speech", "synthesize"]
    assert "--text" in cmd
    assert "--voice" in cmd
    assert "--out" in cmd


# ---- error / edge cases ----

def test_synthesize_truncates_text_over_9900_chars(tts):
    long_text = "a" * 12000
    captured = {}
    def fake_run(cmd, **kwargs):
        captured["cmd"] = cmd
        out_idx = cmd.index("--out")
        Path(cmd[out_idx + 1]).write_bytes(b"x")
        return _completed(stdout=json.dumps({"saved": cmd[out_idx + 1]}))

    with patch("src.minimax_cli.runner.subprocess.run", side_effect=fake_run):
        tts.synthesize(long_text, filename="long.mp3")

    text_idx = captured["cmd"].index("--text")
    sent_text = captured["cmd"][text_idx + 1]
    assert len(sent_text) <= 10000
    assert sent_text.endswith("...")


def test_synthesize_raises_mmx_error_on_subprocess_failure(tts):
    def fake_run(cmd, **kwargs):
        raise MmxError("mmx CLI auth failure: 401")
    with patch("src.minimax_cli.runner.subprocess.run", side_effect=fake_run):
        with pytest.raises(MmxError):
            tts.synthesize("hi", filename="hi.mp3")


def test_synthesize_default_voice_used_when_not_specified(tts):
    captured = {}
    def fake_run(cmd, **kwargs):
        captured["cmd"] = cmd
        out_idx = cmd.index("--out")
        Path(cmd[out_idx + 1]).write_bytes(b"x")
        return _completed(stdout=json.dumps({"saved": cmd[out_idx + 1]}))

    with patch("src.minimax_cli.runner.subprocess.run", side_effect=fake_run):
        tts.synthesize("hi", filename="hi.mp3")

    voice_idx = captured["cmd"].index("--voice")
    assert captured["cmd"][voice_idx + 1] == "Chinese_expressive_narrator"


def test_synthesize_output_path_inside_output_dir(tts):
    """filename 含 ../ 必须被剥到 basename。"""
    with patch("src.minimax_cli.runner.subprocess.run", side_effect=_fake_mmx_writer()):
        result = tts.synthesize("x", filename="../../etc/passwd.mp3")
    assert Path(result.saved_path).parent == tts.output_dir


def test_default_voice_reads_minimax_voice_default_env(monkeypatch, tmp_path):
    """MINIMAX_VOICE_DEFAULT env var should override hardcoded default voice."""
    monkeypatch.setenv("MINIMAX_VOICE_DEFAULT", "Chinese_expressive_narrator")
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
        tts.synthesize("hi", filename="x.mp3")
    voice_idx = captured["cmd"].index("--voice")
    assert captured["cmd"][voice_idx + 1] == "Chinese_expressive_narrator"