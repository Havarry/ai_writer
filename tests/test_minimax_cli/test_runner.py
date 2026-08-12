"""Tests for runner subprocess wrapper and error classification."""
import subprocess
from unittest.mock import MagicMock, patch
import pytest
from src.minimax_cli.errors import (
    MmxError, MmXNotInstalledError, MmXTimeoutError,
    MmXAuthError, MmXParseError, MmXUnexpectedError,
)
from src.minimax_cli.runner import _default_runner, classify_proc


def _fake_proc(returncode=0, stdout="", stderr=""):
    """Build a fake subprocess.CompletedProcess for tests."""
    p = MagicMock(spec=subprocess.CompletedProcess)
    p.returncode = returncode
    p.stdout = stdout
    p.stderr = stderr
    return p


def test_classify_proc_success():
    proc = _fake_proc(returncode=0, stdout="ok", stderr="")
    # Should NOT raise — success path returns None
    assert classify_proc(proc, ["mmx", "text", "chat"]) is None


def test_classify_proc_timeout_raises_timeout_error():
    """TimeoutExpired propagates as MmXTimeoutError."""
    with patch(
        "src.minimax_cli.runner.subprocess.run",
        side_effect=subprocess.TimeoutExpired(cmd=["mmx"], timeout=30),
    ):
        with pytest.raises(MmXTimeoutError) as exc:
            _default_runner(["mmx", "text", "chat"], timeout=30)
        assert exc.value.action_required is None


def test_classify_proc_filenotfound_raises_not_installed():
    with patch(
        "src.minimax_cli.runner.subprocess.run",
        side_effect=FileNotFoundError("mmx"),
    ):
        with pytest.raises(MmXNotInstalledError) as exc:
            _default_runner(["mmx", "text", "chat"], timeout=30)
        assert exc.value.action_required is not None
        assert "npm install -g mmx-cli" in exc.value.action_required


def test_classify_proc_auth_pattern_raises_auth_error():
    proc = _fake_proc(returncode=2, stderr="401 unauthorized: invalid api key")
    with pytest.raises(MmXAuthError) as exc:
        classify_proc(proc, ["mmx", "text", "chat"])
    assert exc.value.action_required is not None
    assert "mmx auth login" in exc.value.action_required


def test_classify_proc_auth_pattern_403():
    proc = _fake_proc(returncode=2, stderr="403 forbidden: api key lacks scope")
    with pytest.raises(MmXAuthError):
        classify_proc(proc, ["mmx"])


def test_classify_proc_generic_nonzero_raises_unexpected():
    proc = _fake_proc(returncode=1, stderr="some other error")
    with pytest.raises(MmXUnexpectedError) as exc:
        classify_proc(proc, ["mmx"])
    assert "exited 1" in str(exc.value)


def test_default_runner_forwards_args():
    fake = _fake_proc(returncode=0, stdout="ok")
    with patch(
        "src.minimax_cli.runner.subprocess.run", return_value=fake
    ) as mock_run:
        result = _default_runner(["mmx", "text", "chat"], timeout=15)
        mock_run.assert_called_once_with(
            ["mmx", "text", "chat"], capture_output=True, text=True, timeout=15
        )
        assert result is fake


def test_default_runner_does_not_inject_env():
    """Runner must NOT inject MINIMAX_API_KEY; mmx reads ~/.mmx/config.json itself."""
    fake = _fake_proc(returncode=0, stdout="ok")
    with patch(
        "src.minimax_cli.runner.subprocess.run", return_value=fake
    ) as mock_run:
        _default_runner(["mmx"], timeout=30)
        call_kwargs = mock_run.call_args.kwargs
        # env= must NOT be passed (or if passed, must be None)
        assert call_kwargs.get("env") is None
