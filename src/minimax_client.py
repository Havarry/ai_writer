"""MiniMax M3 客户端（OpenAI 兼容 /chat/completions 协议）。

`/v1/messages` 端点不存在；正确的端点是 `/text/chatcompletion_v2`（OpenAI 协议）。
"""
from dataclasses import dataclass
from typing import Optional
import openai
from src.utils.config import get


class MinimaxAPIError(Exception):
    """MiniMax API 调用错误（不可重试）。"""
    pass


class MinimaxTemporaryError(Exception):
    """MiniMax API 临时错误（可重试：限流、超时、网络）。"""
    pass


@dataclass
class CompletionResult:
    text: str
    input_tokens: int
    output_tokens: int
    model: str


class MinimaxClient:
    def __init__(
        self,
        api_key: Optional[str] = None,
        base_url: Optional[str] = None,
        model: str = "MiniMax-M3",
    ):
        self.api_key = api_key or get("MINIMAX_API_KEY", required=True)
        self.base_url = base_url or get("MINIMAX_BASE_URL", "https://api.minimaxi.com/v1")
        self.model = model
        # 强制使用 OpenAI 协议的 chat completions 端点
        self.client = openai.OpenAI(
            api_key=self.api_key,
            base_url=self.base_url,
        )

    def complete(
        self,
        system: str,
        user: str,
        max_tokens: int = 1024,
        temperature: float = 0.7,
        # 关闭 M3 的 reasoning_content（避免 thinking 把 max_tokens 预算烧光导致 content 被截断）
        disable_thinking: bool = True,
        # 单次请求超时 30s（openai SDK 默认 10 分钟，太长）
        timeout: float = 30.0,
    ) -> CompletionResult:
        try:
            extra_body = {}
            if disable_thinking:
                extra_body["thinking"] = {"type": "disabled"}
            resp = self.client.chat.completions.create(
                model=self.model,
                max_tokens=max_tokens,
                temperature=temperature,
                messages=[
                    {"role": "system", "content": system},
                    {"role": "user", "content": user},
                ],
                extra_body=extra_body,
                timeout=timeout,
            )
            text = resp.choices[0].message.content or ""
            usage = resp.usage
            return CompletionResult(
                text=text,
                input_tokens=(usage.prompt_tokens if usage else 0),
                output_tokens=(usage.completion_tokens if usage else 0),
                model=self.model,
            )
        except openai.RateLimitError as e:
            raise MinimaxTemporaryError(f"rate limit: {e}") from e
        except (openai.APITimeoutError, openai.APIConnectionError) as e:
            raise MinimaxTemporaryError(f"network: {e}") from e
        except openai.APIError as e:
            raise MinimaxAPIError(f"api error: {e}") from e
