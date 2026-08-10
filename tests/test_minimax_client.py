"""测试 MiniMax M3 客户端（mock 模式，避免真实 API 调用）。"""
import pytest
from unittest.mock import patch, MagicMock
from src.minimax_client import MinimaxClient, MinimaxAPIError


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
        result = client.complete(
            system="你是助手",
            user="你好",
            max_tokens=100,
        )
    assert result.text == "这是测试回复。"
    assert result.input_tokens == 10
    assert result.output_tokens == 20


def test_complete_raises_on_api_error():
    import anthropic
    client = MinimaxClient(api_key="test_key", base_url="https://api.test.com/v1")
    with patch.object(
        client.client.messages, "create",
        side_effect=anthropic.APIError("rate limit", request=MagicMock(), body=None)
    ):
        with pytest.raises(MinimaxAPIError):
            client.complete(system="x", user="y", max_tokens=100)