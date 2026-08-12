"""mmx CLI exception hierarchy.

All exceptions are Exception subclasses so existing try/except in
src/pipeline.py (step 5) catches them automatically. The two
action_required types (MmXAuthError, MmXNotInstalledError) carry
human-readable fix instructions for the dashboard diagnostics tab.
"""
from typing import Optional
import re


class MmxError(Exception):
    """Base class for all mmx CLI invocation failures."""

    def __init__(self, message: str, action_required: Optional[str] = None):
        super().__init__(message)
        self.action_required = action_required


class MmXNotInstalledError(MmxError):
    """mmx binary not found on PATH (FileNotFoundError)."""

    def __init__(self, binary: str = "mmx"):
        super().__init__(
            f"mmx CLI binary '{binary}' not found on PATH",
            action_required="npm install -g mmx-cli",
        )


class MmXTimeoutError(MmxError):
    """subprocess.TimeoutExpired after timeout seconds."""

    def __init__(self, timeout: int, cmd):
        cmd_preview = " ".join(str(c) for c in cmd[:3]) if cmd else "mmx"
        super().__init__(
            f"mmx CLI timed out after {timeout}s: {cmd_preview}...",
        )


class MmXAuthError(MmxError):
    """mmx CLI rejected credentials (exit 2 + auth-pattern in stderr)."""

    def __init__(self, stderr: str):
        super().__init__(
            f"mmx CLI auth failure: {(stderr or '').strip()[:200]}",
            action_required=(
                'run "mmx auth login" or rotate MINIMAX_API_KEY; '
                "check ~/.mmx/config.json permissions (chmod 600)"
            ),
        )


class MmXParseError(MmxError):
    """exit 0 but stdout is not valid JSON / schema mismatch."""

    def __init__(self, raw: str, reason: str = ""):
        snippet = (raw or "")[:200]
        msg = f"mmx CLI returned unparseable output: {snippet}"
        if reason:
            msg = f"{msg} ({reason})"
        super().__init__(msg)


class MmXUnexpectedError(MmxError):
    """Any other non-zero exit code."""

    def __init__(self, returncode: int, stderr: str):
        super().__init__(
            f"mmx CLI exited {returncode}: {(stderr or '').strip()[:200]}",
        )
