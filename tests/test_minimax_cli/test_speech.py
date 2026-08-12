"""Tests for mmx speech synthesize response parser."""
import json
from unittest.mock import MagicMock
import subprocess
import pytest
from src.minimax_cli.speech import _parse_speech_response, SpeechResult
from src.minimax_cli.errors import MmXParseError


def _fake_proc(stdout, returncode=0):
    p = MagicMock(spec=subprocess.CompletedProcess)
    p.returncode = returncode
    p.stdout = stdout
    p.stderr = ""
    return p


def test_parse_speech_returns_full_metadata():
    payload = json.dumps({
        "saved": "/tmp/audio.mp3",
        "duration_ms": 3240,
        "size_bytes": 53556,
        "sample_rate": 32000,
    })
    result = _parse_speech_response(_fake_proc(payload))
    assert isinstance(result, SpeechResult)
    assert result.saved_path == "/tmp/audio.mp3"
    assert result.duration_ms == 3240
    assert result.size_bytes == 53556
    assert result.sample_rate == 32000


def test_parse_speech_minimal_metadata():
    payload = json.dumps({"saved": "/tmp/audio.mp3"})
    result = _parse_speech_response(_fake_proc(payload))
    assert result.duration_ms == 0
    assert result.size_bytes == 0
    assert result.sample_rate == 0


def test_parse_speech_missing_saved_field_raises():
    with pytest.raises(MmXParseError):
        _parse_speech_response(_fake_proc(json.dumps({"duration_ms": 100})))


def test_parse_speech_invalid_json_raises():
    with pytest.raises(MmXParseError):
        _parse_speech_response(_fake_proc("not json"))


def test_parse_speech_empty_stdout_raises():
    with pytest.raises(MmXParseError):
        _parse_speech_response(_fake_proc(""))