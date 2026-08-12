"""Tests for mmx quota preflight."""
import json
import subprocess
from unittest.mock import patch, MagicMock
import pytest
from src.pipeline import quota_preflight


def _completed(stdout="", returncode=0, stderr=""):
    p = MagicMock(spec=subprocess.CompletedProcess)
    p.returncode = returncode
    p.stdout = stdout
    p.stderr = stderr
    return p


def test_preflight_returns_ok_with_remaining_pct():
    """Normal quota (50%+) returns ok=True with parsed pct."""
    stdout = '{"generic_remaining_pct": 50, "video_remaining": 5, "video_quota": 10}'
    with patch("src.minimax_cli.runner.subprocess.run", return_value=_completed(stdout=stdout)):
        ok, pct = quota_preflight()
    assert ok is True
    assert pct == 50


def test_preflight_returns_warning_below_threshold():
    """Below 20% returns ok=False."""
    stdout = json.dumps({"generic_remaining_pct": 10})
    with patch("src.minimax_cli.runner.subprocess.run", return_value=_completed(stdout=stdout)):
        ok, pct = quota_preflight()
    assert ok is False
    assert pct == 10


def test_preflight_returns_ok_silently_on_failure():
    """mmx CLI failure (FileNotFoundError etc.) returns ok=True, pct=100."""
    with patch("src.minimax_cli.runner.subprocess.run", side_effect=FileNotFoundError("mmx")):
        ok, pct = quota_preflight()
    assert ok is True
    assert pct == 100


def test_preflight_respects_env_threshold(monkeypatch):
    """MINIMAX_QUOTA_THRESHOLD_PCT env var overrides default 20."""
    monkeypatch.setenv("MINIMAX_QUOTA_THRESHOLD_PCT", "50")
    stdout = json.dumps({"generic_remaining_pct": 30})
    with patch("src.minimax_cli.runner.subprocess.run", return_value=_completed(stdout=stdout)):
        ok, pct = quota_preflight()
    assert ok is False  # 30% < 50% threshold
    assert pct == 30