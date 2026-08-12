"""Tests for text response parser.

Schema hypothesis (verified in plan Task 1 via user's earlier mmx output):
{"text": "...", "usage": {"input_tokens": N, "output_tokens": N}}
"""
import json
from unittest.mock import MagicMock
import subprocess
import pytest
from src.minimax_cli.text import _parse_text_response, CompletionResult
from src.minimax_cli.errors import MmXParseError


def _fake_proc(stdout: str, returncode: int = 0):
    p = MagicMock(spec=subprocess.CompletedProcess)
    p.returncode = returncode
    p.stdout = stdout
    p.stderr = ""
    return p


def test_parse_text_success_returns_completion_result():
    payload = json.dumps({
        "text": "hello world",
        "usage": {"input_tokens": 12, "output_tokens": 5},
    })
    proc = _fake_proc(stdout=payload)
    result = _parse_text_response(proc)
    assert isinstance(result, CompletionResult)
    assert result.text == "hello world"
    assert result.input_tokens == 12
    assert result.output_tokens == 5
    assert result.model == "MiniMax-M3"


def test_parse_text_missing_text_field_raises_parse_error():
    payload = json.dumps({"usage": {"input_tokens": 1, "output_tokens": 1}})
    proc = _fake_proc(stdout=payload)
    with pytest.raises(MmXParseError) as exc:
        _parse_text_response(proc)
    assert "unparseable" in str(exc.value).lower()


def test_parse_text_missing_usage_field_defaults_to_zero():
    payload = json.dumps({"text": "hi"})
    proc = _fake_proc(stdout=payload)
    result = _parse_text_response(proc)
    assert result.text == "hi"
    assert result.input_tokens == 0
    assert result.output_tokens == 0


def test_parse_text_invalid_json_raises_parse_error():
    proc = _fake_proc(stdout="not json at all")
    with pytest.raises(MmXParseError):
        _parse_text_response(proc)


def test_parse_text_empty_stdout_raises_parse_error():
    proc = _fake_proc(stdout="")
    with pytest.raises(MmXParseError):
        _parse_text_response(proc)