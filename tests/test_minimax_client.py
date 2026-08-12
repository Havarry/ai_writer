"""测试 MiniMax M3 客户端（mock 模式，避免真实 API 调用）。

MiniMax 走 OpenAI 兼容 /chat/completions 协议，所以 mock 用 openai 的响应结构。
"""
import pytest
from unittest.mock import patch, MagicMock
import openai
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


def _make_openai_response(text: str = "这是测试回复。", prompt_tokens: int = 10, completion_tokens: int = 20):
    """构造 OpenAI 协议响应 mock。"""
    resp = MagicMock()
    resp.choices = [MagicMock()]
    resp.choices[0].message.content = text
    resp.choices[0].message = MagicMock(content=text)
    resp.usage = MagicMock(prompt_tokens=prompt_tokens, completion_tokens=completion_tokens)
    return resp


def test_complete_returns_text():
    client = MinimaxClient(api_key="test_key", base_url="https://api.test.com/v1")
    mock_resp = _make_openai_response("这是测试回复。")
    with patch.object(client.client.chat.completions, "create", return_value=mock_resp):
        result = client.complete(system="你是助手", user="你好", max_tokens=100)
    assert result.text == "这是测试回复。"
    assert result.input_tokens == 10
    assert result.output_tokens == 20


def test_complete_raises_on_api_error():
    client = MinimaxClient(api_key="test_key", base_url="https://api.test.com/v1")
    with patch.object(
        client.client.chat.completions, "create",
        side_effect=openai.APIError("internal server error", request=MagicMock(), body=None),
    ):
        with pytest.raises(MinimaxAPIError):
            client.complete(system="x", user="y", max_tokens=100)


def test_complete_raises_temporary_on_rate_limit():
    client = MinimaxClient(api_key="test_key", base_url="https://api.test.com/v1")
    with patch.object(
        client.client.chat.completions, "create",
        side_effect=openai.RateLimitError("rate limit hit", response=MagicMock(), body=None),
    ):
        with pytest.raises(MinimaxTemporaryError, match="rate limit"):
            client.complete(system="x", user="y", max_tokens=100)


def test_complete_raises_temporary_on_timeout():
    client = MinimaxClient(api_key="test_key", base_url="https://api.test.com/v1")
    with patch.object(
        client.client.chat.completions, "create",
        side_effect=openai.APITimeoutError(request=MagicMock()),
    ):
        with pytest.raises(MinimaxTemporaryError, match="network"):
            client.complete(system="x", user="y", max_tokens=100)


def test_complete_raises_temporary_on_connection_error():
    client = MinimaxClient(api_key="test_key", base_url="https://api.test.com/v1")
    with patch.object(
        client.client.chat.completions, "create",
        side_effect=openai.APIConnectionError(request=MagicMock()),
    ):
        with pytest.raises(MinimaxTemporaryError, match="network"):
            client.complete(system="x", user="y", max_tokens=100)


def test_complete_handles_null_content():
    """M3 偶发返回 content=null（API 限流/工具调用），应降级为空串不崩。"""
    client = MinimaxClient(api_key="test_key", base_url="https://api.test.com/v1")
    resp = MagicMock()
    resp.choices = [MagicMock()]
    resp.choices[0].message.content = None
    resp.usage = MagicMock(prompt_tokens=10, completion_tokens=0)
    with patch.object(client.client.chat.completions, "create", return_value=resp):
        result = client.complete(system="x", user="y", max_tokens=100)
    assert result.text == ""


def test_complete_handles_no_usage():
    """API 不返回 usage 时不崩。"""
    client = MinimaxClient(api_key="test_key", base_url="https://api.test.com/v1")
    resp = MagicMock()
    resp.choices = [MagicMock()]
    resp.choices[0].message.content = "hi"
    resp.usage = None
    with patch.object(client.client.chat.completions, "create", return_value=resp):
        result = client.complete(system="x", user="y", max_tokens=100)
    assert result.text == "hi"
    assert result.input_tokens == 0
    assert result.output_tokens == 0


def test_completion_result_fields():
    """验证 CompletionResult dataclass 字段名。"""
    r = CompletionResult(text="hi", input_tokens=1, output_tokens=2, model="MiniMax-M3")
    assert r.text == "hi"
    assert r.input_tokens == 1
    assert r.output_tokens == 2
    assert r.model == "MiniMax-M3"
