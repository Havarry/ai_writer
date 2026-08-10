"""测试 MiniMax M3 客户端（mock 模式，避免真实 API 调用）。"""
import pytest
from unittest.mock import patch, MagicMock
import anthropic
from src.minimax_client import (
    MinimaxClient, MinimaxAPIError, MinimaxTemporaryError, CompletionResult,
)


def test_client_requires_api_key(monkeypatch):
    monkeypatch.delenv("MINIMAX_API_KEY", raising=False)
    with pytest.raises(RuntimeError, match="MINIMAX_API_KEY"):
        MinimaxClient()


def test_client_init_with_key():
    client = MinimaxClient(api_key="test_key", base_url="https://api.test.com/v1")
    assert client.api_key == "test_key"
    assert client.base_url == "https://api.test.com/v1"
    assert client.model == "MiniMax-M3"


def test_complete_returns_text():
    client = MinimaxClient(api_key="test_key", base_url="https://api.test.com/v1")
    mock_response = MagicMock()
    mock_response.content = [MagicMock(text="这是测试回复。")]
    mock_response.usage = MagicMock(input_tokens=10, output_tokens=20)
    with patch.object(client.client.messages, "create", return_value=mock_response):
        result = client.complete(system="你是助手", user="你好", max_tokens=100)
    assert result.text == "这是测试回复。"
    assert result.input_tokens == 10
    assert result.output_tokens == 20


def test_complete_raises_on_api_error():
    client = MinimaxClient(api_key="test_key", base_url="https://api.test.com/v1")
    with patch.object(
        client.client.messages, "create",
        side_effect=anthropic.APIError("internal server error", request=MagicMock(), body=None),
    ):
        with pytest.raises(MinimaxAPIError):
            client.complete(system="x", user="y", max_tokens=100)


def test_complete_raises_temporary_on_rate_limit():
    client = MinimaxClient(api_key="test_key", base_url="https://api.test.com/v1")
    with patch.object(
        client.client.messages, "create",
        side_effect=anthropic.RateLimitError("rate limit hit", response=MagicMock(), body=None),
    ):
        with pytest.raises(MinimaxTemporaryError, match="rate limit"):
            client.complete(system="x", user="y", max_tokens=100)


def test_complete_raises_temporary_on_timeout():
    client = MinimaxClient(api_key="test_key", base_url="https://api.test.com/v1")
    with patch.object(
        client.client.messages, "create",
        side_effect=anthropic.APITimeoutError(request=MagicMock()),
    ):
        with pytest.raises(MinimaxTemporaryError, match="network"):
            client.complete(system="x", user="y", max_tokens=100)


def test_complete_raises_temporary_on_connection_error():
    client = MinimaxClient(api_key="test_key", base_url="https://api.test.com/v1")
    with patch.object(
        client.client.messages, "create",
        side_effect=anthropic.APIConnectionError(message="conn refused", request=MagicMock()),
    ):
        with pytest.raises(MinimaxTemporaryError, match="network"):
            client.complete(system="x", user="y", max_tokens=100)


def test_complete_skips_non_text_blocks():
    """non-text blocks (e.g., tool_use, image) should be filtered out of concatenated text."""
    client = MinimaxClient(api_key="test_key", base_url="https://api.test.com/v1")

    class ToolUseBlock:
        type = "tool_use"
        # 故意没有 .text 属性

    mock_response = MagicMock()
    mock_response.content = [
        MagicMock(text="第一段。"),
        ToolUseBlock(),
        MagicMock(text="第二段。"),
    ]
    mock_response.usage = MagicMock(input_tokens=10, output_tokens=20)
    with patch.object(client.client.messages, "create", return_value=mock_response):
        result = client.complete(system="x", user="y", max_tokens=100)
    assert result.text == "第一段。第二段。"


def test_complete_handles_empty_content():
    client = MinimaxClient(api_key="test_key", base_url="https://api.test.com/v1")
    mock_response = MagicMock()
    mock_response.content = []
    mock_response.usage = MagicMock(input_tokens=10, output_tokens=0)
    with patch.object(client.client.messages, "create", return_value=mock_response):
        result = client.complete(system="x", user="y", max_tokens=100)
    assert result.text == ""


def test_completion_result_fields():
    """验证 CompletionResult dataclass 字段名。"""
    r = CompletionResult(text="hi", input_tokens=1, output_tokens=2, model="MiniMax-M3")
    assert r.text == "hi"
    assert r.input_tokens == 1
    assert r.output_tokens == 2
    assert r.model == "MiniMax-M3"