"""MiniMax M3 客户端（Anthropic 兼容 API）。"""
from dataclasses import dataclass
from typing import Optional
import anthropic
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
    def __init__(self, api_key: Optional[str] = None, base_url: Optional[str] = None, model: str = "MiniMax-M3"):
        self.api_key = api_key or get("MINIMAX_API_KEY", required=True)
        self.base_url = base_url or get("MINIMAX_BASE_URL", "https://api.minimaxi.com/v1")
        self.model = model
        self.client = anthropic.Anthropic(
            api_key=self.api_key,
            base_url=self.base_url,
        )

    def complete(
        self,
        system: str,
        user: str,
        max_tokens: int = 1024,
        temperature: float = 0.7,
    ) -> CompletionResult:
        try:
            resp = self.client.messages.create(
                model=self.model,
                max_tokens=max_tokens,
                temperature=temperature,
                system=system,
                messages=[{"role": "user", "content": user}],
            )
            text = "".join(block.text for block in resp.content if hasattr(block, "text"))
            return CompletionResult(
                text=text,
                input_tokens=resp.usage.input_tokens,
                output_tokens=resp.usage.output_tokens,
                model=self.model,
            )
        except anthropic.RateLimitError as e:
            raise MinimaxTemporaryError(f"rate limit: {e}") from e
        except (anthropic.APITimeoutError, anthropic.APIConnectionError) as e:
            raise MinimaxTemporaryError(f"network: {e}") from e
        except anthropic.APIError as e:
            raise MinimaxAPIError(f"api error: {e}") from e
