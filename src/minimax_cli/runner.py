"""Subprocess wrapper for mmx CLI invocations.

The default runner delegates to subprocess.run with capture_output + text.
Test code injects a fake runner via MinimaxClient/ImageGenerator constructor.

classify_proc(proc, cmd) translates a CompletedProcess into either None
(success) or an MmXError subclass raised. It is the single source of truth
for exit-code → exception mapping.
"""
import subprocess
import re
from typing import Callable, List, Optional
from src.minimax_cli.errors import (
    MmXNotInstalledError, MmXTimeoutError, MmXAuthError,
    MmXUnexpectedError,
)


_AUTH_RE = re.compile(r"(auth|unauthorized|401|403|api.?key)", re.IGNORECASE)


def _default_runner(cmd: List[str], timeout: int) -> "subprocess.CompletedProcess":
    """Run mmx CLI via subprocess.run with timeout.

    Filters out MINIMAX_* env vars so they don't override mmx CLI's own
    ~/.mmx/config.json settings (otherwise MINIMAX_BASE_URL=/v1 from .env
    makes mmx CLI hit https://api.minimaxi.com/v1/... which 404s — the
    legacy HTTP API path, not the CLI's MiniMax Messages API path).
    """
    import os
    filtered_env = {
        k: v for k, v in os.environ.items()
        if not k.startswith("MINIMAX_")
    }
    try:
        return subprocess.run(
            cmd,
            capture_output=True,
            text=True,
            timeout=timeout,
            env=filtered_env,
        )
    except subprocess.TimeoutExpired as e:
        raise MmXTimeoutError(timeout=timeout, cmd=cmd) from e
    except FileNotFoundError as e:
        raise MmXNotInstalledError(binary=cmd[0] if cmd else "mmx") from e


def classify_proc(
    proc, cmd: Optional[List[str]] = None
) -> None:
    """Translate subprocess result into success-or-raise.

    Returns None on success. Raises an MmXError subclass on failure.
    The cmd argument is for error messages; pass None to skip it.
    """
    if proc.returncode == 0:
        return None

    stderr = proc.stderr or ""
    if _AUTH_RE.search(stderr):
        raise MmXAuthError(stderr=stderr)

    raise MmXUnexpectedError(returncode=proc.returncode, stderr=stderr)
