"""Tests for image response parser.

Hypothesis: --output-format base64 writes raw base64 to stdout.
JSON-wrapped fallback supported.
"""
import base64
import json
from unittest.mock import MagicMock
import subprocess
import pytest
from src.minimax_cli.image import _parse_image_response
from src.minimax_cli.errors import MmXParseError


def _fake_proc(stdout: str, returncode: int = 0):
    p = MagicMock(spec=subprocess.CompletedProcess)
    p.returncode = returncode
    p.stdout = stdout
    p.stderr = ""
    return p


def test_parse_image_success_returns_dict_with_b64():
    raw_b64 = base64.b64encode(b"fake-image-bytes").decode()
    proc = _fake_proc(stdout=raw_b64)
    result = _parse_image_response(proc)
    assert "b64" in result
    assert result["b64"] == raw_b64


def test_parse_image_json_wrapped_format():
    raw_b64 = base64.b64encode(b"x").decode()
    payload = json.dumps({"image_base64": raw_b64})
    proc = _fake_proc(stdout=payload)
    result = _parse_image_response(proc)
    assert result["b64"] == raw_b64


def test_parse_image_empty_stdout_raises():
    proc = _fake_proc(stdout="")
    with pytest.raises(MmXParseError):
        _parse_image_response(proc)


def test_parse_image_invalid_base64_raises():
    proc = _fake_proc(stdout="!!!not-base64!!!")
    with pytest.raises(MmXParseError):
        _parse_image_response(proc)