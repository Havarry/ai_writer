"""MiniMax M3 client (mmx CLI subprocess wrapper).

Public API unchanged: MinimaxClient().complete(system, user, max_tokens, temperature)
returns a CompletionResult dataclass with text, input_tokens, output_tokens, model.

The actual M3 call is delegated to mmx CLI via subprocess (src.minimax_cli.runner).
Tests inject a fake runner via the constructor.
"""
from typing import Callable
from src.minimax_cli.runner import _default_runner, classify_proc, retry_mmx
from src.minimax_cli.text import _parse_text_response, CompletionResult

# Re-export CompletionResult so legacy imports still work
__all__ = ["MinimaxClient", "CompletionResult"]


class MinimaxClient:
    """Thin wrapper around `mmx text chat` subprocess call."""

    def __init__(
        self,
        runner: Callable = _default_runner,
        timeout: int = 30,
    ):
        self.runner = runner
        self.timeout = timeout

    def complete(
        self,
        system: str,
        user: str,
        max_tokens: int = 1024,
        temperature: float = 0.7,
        disable_thinking: bool = True,  # API compat; mmx CLI may or may not respect
    ) -> CompletionResult:
        def _do_call():
            cmd = [
                "mmx", "text", "chat",
                "--system", system,
                "--message", user,
                "--max-tokens", str(max_tokens),
                "--temperature", str(temperature),
                "--output", "json",
            ]
            proc = self.runner(cmd, timeout=self.timeout)
            classify_proc(proc, cmd=cmd)  # raises MmXError subclass on failure
            return _parse_text_response(proc)
        return retry_mmx(_do_call, max_retries=2, initial_delay=2.0)
