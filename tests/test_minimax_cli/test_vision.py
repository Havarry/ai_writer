"""Tests for mmx vision describe response parser."""
import json
from unittest.mock import MagicMock
import subprocess
import pytest
from src.minimax_cli.vision import _parse_vision_response, VisionResult
from src.minimax_cli.errors import MmXParseError


def _fake_proc(stdout, returncode=0):
    p = MagicMock(spec=subprocess.CompletedProcess)
    p.returncode = returncode
    p.stdout = stdout
    p.stderr = ""
    return p


def test_parse_vision_returns_chinese_description():
    payload = json.dumps({
        "content": "这是一只红色的苹果在木桌上。",
        "base_resp": {"status_code": 0, "status_msg": "success"},
    })
    result = _parse_vision_response(_fake_proc(payload))
    assert isinstance(result, VisionResult)
    assert result.description == "这是一只红色的苹果在木桌上。"
    assert result.base_resp_status == 0


def test_parse_vision_returns_default_on_error():
    payload = json.dumps({
        "content": "",
        "base_resp": {"status_code": 1, "status_msg": "fail"},
    })
    result = _parse_vision_response(_fake_proc(payload))
    assert result.description == ""
    assert result.base_resp_status == 1


def test_parse_vision_missing_content_field_raises():
    payload = json.dumps({"base_resp": {"status_code": 0}})
    with pytest.raises(MmXParseError):
        _parse_vision_response(_fake_proc(payload))


def test_parse_vision_invalid_json_raises():
    with pytest.raises(MmXParseError):
        _parse_vision_response(_fake_proc("garbage"))


def test_parse_vision_empty_stdout_raises():
    with pytest.raises(MmXParseError):
        _parse_vision_response(_fake_proc(""))