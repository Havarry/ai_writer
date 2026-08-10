"""测试 Kimi CLI 客户端（mock subprocess）。"""
import json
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
        result = client.check(
            prompt_template="test prompt {content}",
            content="sample text",
        )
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
            client.check(prompt_template="x", content="y")


def test_check_raises_on_invalid_json():
    client = KimiClient()
    mock_proc = MagicMock()
    mock_proc.returncode = 0
    mock_proc.stdout = "not a json"
    mock_proc.stderr = ""
    with patch("subprocess.run", return_value=mock_proc):
        with pytest.raises(KimiError, match="json"):
            client.check(prompt_template="x", content="y")


def test_check_uses_correct_command():
    client = KimiClient(binary_path="/custom/kimi")
    mock_proc = MagicMock()
    mock_proc.returncode = 0
    mock_proc.stdout = '{"pass": true, "issues": []}'
    mock_proc.stderr = ""
    with patch("subprocess.run", return_value=mock_proc) as mock_run:
        client.check(prompt_template="prompt {content}", content="hello")
    args = mock_run.call_args[0][0]
    assert args[0] == "/custom/kimi"
    assert "--print" in args
    assert "prompt hello" in args
