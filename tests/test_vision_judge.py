"""Tests for vision M3-as-judge upgrade."""
import json
import subprocess
from unittest.mock import patch, MagicMock
import pytest
from src.pipeline import _vision_judge_match


def _completed(stdout="", returncode=0, stderr=""):
    p = MagicMock(spec=subprocess.CompletedProcess)
    p.returncode = returncode
    p.stdout = stdout
    p.stderr = stderr
    return p


def test_vision_judge_says_yes():
    with patch("src.minimax_cli.runner.subprocess.run", return_value=_completed(stdout='{"text": "yes"}')):
        assert _vision_judge_match("red apple", "a red apple on table") is True


def test_vision_judge_says_no():
    with patch("src.minimax_cli.runner.subprocess.run", return_value=_completed(stdout='{"text": "no"}')):
        assert _vision_judge_match("red apple", "a blue car on road") is False


def test_vision_judge_returns_true_on_failure():
    """On any error, default to match (don't block pipeline)."""
    from src.minimax_cli.errors import MmxError
    with patch("src.minimax_cli.runner.subprocess.run", side_effect=MmxError("timeout")):
        assert _vision_judge_match("red apple", "x") is True


def test_vision_judge_parses_anthropic_messages_format():
    """Real mmx 1.0.19 schema: text in content[0].text."""
    payload = json.dumps({
        "content": [{"type": "text", "text": "no"}]
    })
    with patch("src.minimax_cli.runner.subprocess.run", return_value=_completed(stdout=payload)):
        assert _vision_judge_match("apple", "banana") is False


def test_vision_judge_handles_empty_description():
    """Empty description defaults to True (no mismatch signal)."""
    assert _vision_judge_match("red apple", "") is True