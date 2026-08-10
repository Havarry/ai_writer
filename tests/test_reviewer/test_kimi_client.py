"""测试 Kimi CLI 客户端（mock subprocess）。"""
import json
import subprocess
import pytest
from unittest.mock import patch, MagicMock
from src.reviewer.kimi_client import KimiClient, KimiError


def test_check_parses_json_response():
    client = KimiClient()
    mock_proc = MagicMock()
    mock_proc.returncode = 0
    mock_proc.stdout = json.dumps({
        "pass": True,
        "issues": [],
        "score": 0.05,
    })
    mock_proc.stderr = ""
    with patch("subprocess.run", return_value=mock_proc):
        result = client.check(prompt="test prompt sample text")
    assert result["pass"] is True
    assert result["score"] == 0.05
    assert result["issues"] == []


def test_check_raises_on_nonzero_returncode():
    client = KimiClient()
    mock_proc = MagicMock()
    mock_proc.returncode = 1
    mock_proc.stdout = ""
    mock_proc.stderr = "kimi error"
    with patch("subprocess.run", return_value=mock_proc):
        with pytest.raises(KimiError, match="kimi error"):
            client.check(prompt="x")


def test_check_raises_on_invalid_json():
    client = KimiClient()
    mock_proc = MagicMock()
    mock_proc.returncode = 0
    mock_proc.stdout = "not a json"
    mock_proc.stderr = ""
    with patch("subprocess.run", return_value=mock_proc):
        with pytest.raises(KimiError, match="json"):
            client.check(prompt="x")


def test_check_uses_correct_command():
    client = KimiClient(binary_path="/custom/kimi")
    mock_proc = MagicMock()
    mock_proc.returncode = 0
    mock_proc.stdout = '{"pass": true, "issues": []}'
    mock_proc.stderr = ""
    with patch("subprocess.run", return_value=mock_proc) as mock_run:
        client.check(prompt="prompt hello")
    args = mock_run.call_args[0][0]
    assert args == ["/custom/kimi", "--print", "--output", "json", "--prompt", "prompt hello"]


def test_check_raises_on_timeout():
    client = KimiClient(timeout=5)
    with patch("subprocess.run", side_effect=subprocess.TimeoutExpired(cmd=["kimi"], timeout=5)):
        with pytest.raises(KimiError, match="timeout after 5s"):
            client.check(prompt="x")


def test_check_raises_when_binary_not_found():
    client = KimiClient(binary_path="/nonexistent/kimi")
    with patch("subprocess.run", side_effect=FileNotFoundError("not found")):
        with pytest.raises(KimiError, match="kimi binary not found"):
            client.check(prompt="x")
