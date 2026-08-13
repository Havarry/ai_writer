"""测试 MiniMax M3 客户端 (mmx CLI thin wrapper).

MiniMaxClient 现在是 `mmx text chat` 子进程调用的 thin wrapper。所有调用都通过
注入的 runner 走 subprocess.CompletedResult mock，避免真实 CLI 进程。

对应新版 mmx CLI 错误体系 (src.minimax_cli.errors)：
- MmXError 基类 → 任何 mmx 失败
- MmXNotInstalledError → FileNotFoundError
- MmXTimeoutError → subprocess.TimeoutExpired
- MmXAuthError → 401/403 模式
- MmXParseError → 无 usage 字段等
- MmXUnexpectedError → 其它 non-zero exit
"""
import subprocess
from unittest.mock import MagicMock
import pytest
from src.minimax_client import MinimaxClient, CompletionResult
from src.minimax_cli.errors import (
    MmxError, MmXAuthError,
)


def _fake_proc(returncode=0, stdout="", stderr=""):
    """Build a fake subprocess.CompletedProcess for tests."""
    p = MagicMock(spec=subprocess.CompletedProcess)
    p.returncode = returncode
    p.stdout = stdout
    p.stderr = stderr
    return p


def _ok_proc(text="hi", prompt_tokens=10, completion_tokens=20):
    """Build a fake successful mmx text chat response.

    Real mmx 1.0.19 schema (Anthropic Messages-compatible):
    text lives in content[0].text.
    """
    import json as _json
    return _fake_proc(
        returncode=0,
        stdout=_json.dumps({
            "id": "fake",
            "type": "message",
            "role": "assistant",
            "model": "MiniMax-M3",
            "content": [{"type": "text", "text": text}],
            "usage": {"input_tokens": prompt_tokens, "output_tokens": completion_tokens},
            "stop_reason": "end_turn",
        }),
        stderr="",
    )


# --- construction / dataclass ---


def test_client_init_default_runner():
    """Default constructor uses mmx CLI subprocess runner."""
    client = MinimaxClient()
    assert client.timeout == 60
    assert callable(client.runner)


def test_client_init_with_runner():
    """Custom runner can be injected for mocking."""
    def my_runner(cmd, timeout):
        return _ok_proc()
    client = MinimaxClient(runner=my_runner, timeout=10)
    assert client.timeout == 10
    assert client.runner is my_runner


def test_completion_result_fields():
    r = CompletionResult(text="hi", input_tokens=1, output_tokens=2, model="MiniMax-M3")
    assert r.text == "hi"
    assert r.input_tokens == 1
    assert r.output_tokens == 2
    assert r.model == "MiniMax-M3"


# --- complete() happy paths ---


def test_complete_returns_text():
    """complete() should delegate to runner and return CompletionResult."""
    def fake_runner(cmd, timeout):
        return _ok_proc(text="这是测试回复。", prompt_tokens=10, completion_tokens=20)
    client = MinimaxClient(runner=fake_runner)
    result = client.complete(system="你是助手", user="你好", max_tokens=100)
    assert result.text == "这是测试回复。"
    assert result.input_tokens == 10
    assert result.output_tokens == 20
    assert result.model == "MiniMax-M3"


def test_complete_forwards_args_to_runner():
    """complete() must pass system/message/max-tokens/temperature/--output json to mmx CLI."""
    captured = {}
    def fake_runner(cmd, timeout):
        captured["cmd"] = cmd
        captured["timeout"] = timeout
        return _ok_proc()
    client = MinimaxClient(runner=fake_runner)
    client.complete(system="sys", user="usr", max_tokens=100, temperature=0.3)
    assert captured["cmd"][:3] == ["mmx", "text", "chat"]
    assert "--system" in captured["cmd"] and captured["cmd"][captured["cmd"].index("--system") + 1] == "sys"
    assert "--message" in captured["cmd"] and captured["cmd"][captured["cmd"].index("--message") + 1] == "usr"
    assert "--max-tokens" in captured["cmd"] and captured["cmd"][captured["cmd"].index("--max-tokens") + 1] == "100"
    assert "--temperature" in captured["cmd"]
    assert "--output" in captured["cmd"] and captured["cmd"][captured["cmd"].index("--output") + 1] == "json"
    assert captured["timeout"] == 60


def test_complete_handles_missing_usage():
    """API 不返回 usage 时不崩，token 计数为 0。"""
    import json as _json
    proc = _fake_proc(stdout=_json.dumps({"content": [{"type": "text", "text": "hi"}]}), stderr="")
    def fake_runner(cmd, timeout):
        return proc
    client = MinimaxClient(runner=fake_runner)
    result = client.complete(system="x", user="y", max_tokens=100)
    assert result.text == "hi"
    assert result.input_tokens == 0
    assert result.output_tokens == 0


# --- error mapping ---


def test_complete_raises_on_auth_error():
    """401/403 stderr 模式触发 MmXAuthError (不可重试)。"""
    proc = _fake_proc(returncode=2, stderr="401 unauthorized: invalid api key")
    def fake_runner(cmd, timeout):
        return proc
    client = MinimaxClient(runner=fake_runner)
    with pytest.raises(MmXAuthError):
        client.complete(system="x", user="y", max_tokens=100)


def test_complete_raises_on_generic_nonzero():
    """其它 non-zero exit → MmXError (MmXUnexpectedError 子类)。"""
    proc = _fake_proc(returncode=1, stderr="something broke")
    def fake_runner(cmd, timeout):
        return proc
    client = MinimaxClient(runner=fake_runner)
    with pytest.raises(MmxError):
        client.complete(system="x", user="y", max_tokens=100)


# NOTE: TimeoutExpired → MmXTimeoutError and FileNotFoundError → MmXNotInstalledError
# translation is _default_runner's responsibility (covered in tests/test_minimax_cli/test_runner.py).
# A user-injected fake_runner that raises those exceptions lets them propagate as-is.
