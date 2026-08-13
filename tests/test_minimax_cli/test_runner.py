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
        mock_run.assert_called_once()
        args, kwargs = mock_run.call_args
        assert list(args[0]) == ["mmx", "text", "chat"]
        assert kwargs.get("capture_output") is True
        assert kwargs.get("text") is True
        assert kwargs.get("timeout") == 15
        assert isinstance(kwargs.get("env"), dict)  # env kwarg added (filtered)
        assert result is fake


def test_default_runner_does_not_inject_env():
    """Runner must NOT pass MINIMAX_* env vars; mmx reads ~/.mmx/config.json itself."""
    fake = _fake_proc(returncode=0, stdout="ok")
    with patch.dict("os.environ", {"MINIMAX_API_KEY": "sk-leaked", "MINIMAX_BASE_URL": "https://api.minimaxi.com/v1", "OTHER_VAR": "keep"}, clear=False):
        with patch(
            "src.minimax_cli.runner.subprocess.run", return_value=fake
        ) as mock_run:
            _default_runner(["mmx"], timeout=30)
            call_kwargs = mock_run.call_args.kwargs
            env = call_kwargs.get("env")
            assert env is not None
            # MINIMAX_* must be filtered
            assert "MINIMAX_API_KEY" not in env
            assert "MINIMAX_BASE_URL" not in env
            # Other env vars preserved
            assert env.get("OTHER_VAR") == "keep"


# --- regression test: MinimaxClient public API preserved ---


def test_minimax_client_complete_uses_runner():
    """MinimaxClient.complete must delegate to self.runner and return CompletionResult."""
    import json as _json
    from src.minimax_client import MinimaxClient

    fake_proc = MagicMock(spec=subprocess.CompletedProcess)
    fake_proc.returncode = 0
    fake_proc.stdout = _json.dumps({
        "text": "hi",
        "usage": {"input_tokens": 1, "output_tokens": 2},
    })
    fake_proc.stderr = ""

    captured = {}
    def fake_runner(cmd, timeout):
        captured["cmd"] = cmd
        captured["timeout"] = timeout
        return fake_proc

    client = MinimaxClient(runner=fake_runner)
    result = client.complete("sys", "usr", max_tokens=100, temperature=0.5)

    assert captured["cmd"][0] == "mmx"
    assert captured["cmd"][1] == "text"
    assert captured["cmd"][2] == "chat"
    assert "--system" in captured["cmd"]
    assert "--message" in captured["cmd"]
    assert "--output" in captured["cmd"]
    assert captured["cmd"][captured["cmd"].index("--output") + 1] == "json"
    assert captured["timeout"] == 60

    assert result.text == "hi"
    assert result.input_tokens == 1
    assert result.output_tokens == 2
    assert result.model == "MiniMax-M3"
