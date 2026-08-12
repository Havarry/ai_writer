# mmx CLI Replacement Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Replace direct OpenAI-protocol M3 calls and direct HTTP image calls with mmx CLI subprocess invocations. Public class signatures preserved. Kimi→M3 fallback branch deleted.

**Architecture:** Thin wrapper — `MinimaxClient` and `ImageGenerator` become 10-line shells delegating to shared `src/minimax_cli/runner.py` subprocess wrapper. Runner parses stdout into typed responses and classifies stderr/returncode into `MmxError` hierarchy. Both clients accept injected `runner` callable for testability. Existing `tests/test_writer/` mocks continue working because public method signatures are unchanged. `tests/test_image_gen/test_generator.py` is rewritten to mock subprocess instead of `requests.post`.

**Tech Stack:** Python 3 stdlib (subprocess, json, base64, re), pytest, no new deps.

---

## Global Constraints

- Working dir: `/Users/wz/Documents/iFun/github/ai_writer`
- Run tests: `.venv/bin/python -m pytest ...`
- Branch: stay on `main` (no new feature branch — single linear plan, all atomic commits land on main via direct commits, no merge needed)
- Run mmx CLI probes: user runs in their own terminal, pastes output to implementer
- **No agent ever runs `mmx auth login`, `npm install -g`, `npx skills add`** — only user runs these
- Test count baseline: 156 passed / 0 failed. Target after plan: 170+ passed / 0 failed

---

## File Structure

```
NEW FILES:
src/minimax_cli/__init__.py                          # empty marker
src/minimax_cli/errors.py                            # MmxError hierarchy (5 subclasses)
src/minimax_cli/runner.py                            # _default_runner + classify_error
src/minimax_cli/text.py                              # _parse_text_response
src/minimax_cli/image.py                             # _parse_image_response
src/minimax_cli/quota.py                             # parse_quota (interface only)
tests/test_minimax_cli/__init__.py                   # empty
tests/test_minimax_cli/test_runner.py                # 8 tests
tests/test_minimax_cli/test_text.py                  # 5 tests
tests/test_minimax_cli/test_image.py                 # 4 tests
tests/test_minimax_cli/test_quota.py                 # 3 tests
tests/test_minimax_cli/test_incident_action.py       # 2 tests for action_required

MODIFIED FILES:
src/minimax_client.py                                # MinimaxClient → thin wrapper
src/image_gen/generator.py                           # ImageGenerator._call_api → thin wrapper
src/reviewer/reviewer.py                             # delete _is_kimi_quota_error, simplify _safe_check, delete _ask_m3
src/pipeline.py                                      # incident log: add action_required field if MmxAuthError/MmXNotInstalledError
tests/test_image_gen/test_generator.py               # rewrite mock from requests.post → subprocess.run
tests/test_reviewer/test_kimi_client.py              # audit + simplify if mocks fallback path
CLAUDE.md                                            # 4 new decision table rows + edit Kimi row
scripts/daily_pipeline.py                            # edit docstring line 7
```

---

### Task 1: Real CLI probe — verify mmx 1.0.19 semantics

**Files:**
- Read only (no edits in this task)

**Step 1: User runs probe commands**

User runs these in their terminal and pastes output to implementer (in chat):

```bash
# Probe 1: success path — capture full stdout
mmx text chat --system "You are concise." --user "Reply with the single word: hello" --max-tokens 50 --temperature 0.1 --json 2>&1

# Probe 2: failure — invalid flag
mmx text chat --invalid-flag 2>&1; echo "EXIT=$?"

# Probe 3: timeout-ish — large max_tokens
time mmx text chat --system "" --user "Count to 100" --max-tokens 3000 --temperature 0.5 2>&1

# Probe 4: image success
mmx image generate --prompt "a single red circle on white background" --aspect-ratio 1:1 --output-format base64 2>&1 | head -c 500

# Probe 5: image exit code on failure
mmx image generate --prompt "" 2>&1; echo "EXIT=$?"

# Probe 6: confirm mmx is on PATH
which mmx
```

**Step 2: Implementer reads output and records answers**

Save findings to a temp scratch file `/tmp/mmx_probe_results.md` with this template:

```markdown
# mmx CLI Probe Results

## Q1: Exit codes
- success exit code: <number>
- timeout exit code: <number>
- invalid flag exit code: <number>
- empty prompt exit code: <number>

## Q2: text chat JSON schema
- stdout shape: <quoted JSON>
- error stdout shape (if any): <quoted JSON or text>

## Q3: image generate base64 output
- stdout starts with: <first 100 chars>
- output is: <raw base64 | JSON with base64 field | something else>

## Q4: mmx binary path
- `which mmx` returned: <path>

## Q5: observed elapsed times
- text chat ~5 words: <seconds>
- text chat max_tokens=3000: <seconds>
```

The implementer updates `src/minimax_cli/runner.py` classifiers and parsers in later tasks based on these answers. If any answer contradicts the spec hypothesis (Q1-Q5 in spec), implementer MUST flag it in the scratch file's "Discrepancies from spec" section before proceeding to Task 2.

**Step 3: No commit** — this task produces no code. If any probe failed (e.g., mmx not on PATH), STOP and report to user. Do not proceed with placeholder parser assumptions.

---

### Task 2: `src/minimax_cli/errors.py` — exception hierarchy

**Files:**
- Create: `src/minimax_cli/__init__.py` (empty)
- Create: `src/minimax_cli/errors.py`

**Step 1: Create empty package marker**

Write `/Users/wz/Documents/iFun/github/ai_writer/src/minimax_cli/__init__.py` with literally:

```python
"""mmx CLI subprocess wrappers.

Replaces direct OpenAI-protocol calls with mmx CLI subprocess invocations.
Public class signatures (MinimaxClient, ImageGenerator) preserved.
"""
```

**Step 2: Create errors module**

Write `/Users/wz/Documents/iFun/github/ai_writer/src/minimax_cli/errors.py`:

```python
"""mmx CLI exception hierarchy.

All exceptions are Exception subclasses so existing try/except in
src/pipeline.py (step 5) catches them automatically. The two
action_required types (MmXAuthError, MmXNotInstalledError) carry
human-readable fix instructions for the dashboard diagnostics tab.
"""
from typing import Optional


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

    def __init__(self, timeout: int, cmd: list):
        super().__init__(
            f"mmx CLI timed out after {timeout}s: {' '.join(cmd[:3])}...",
        )


_AUTH_PATTERN = re_pattern = __import__("re").compile(
    r"(auth|unauthorized|401|403|api.?key)", re.IGNORECASE
)


class MmXAuthError(MmxError):
    """mmx CLI rejected credentials (exit 2 + auth-pattern in stderr)."""

    def __init__(self, stderr: str):
        super().__init__(
            f"mmx CLI auth failure: {stderr.strip()[:200]}",
            action_required=(
                'run "mmx auth login" or rotate MINIMAX_API_KEY; '
                "check ~/.mmx/config.json permissions (chmod 600)"
            ),
        )


class MmXParseError(MmxError):
    """exit 0 but stdout is not valid JSON / schema mismatch."""

    def __init__(self, raw: str, reason: str = ""):
        msg = f"mmx CLI returned unparseable output: {raw[:200]}"
        if reason:
            msg = f"{msg} ({reason})"
        super().__init__(msg)


class MmXUnexpectedError(MmxError):
    """Any other non-zero exit code."""

    def __init__(self, returncode: int, stderr: str):
        super().__init__(
            f"mmx CLI exited {returncode}: {stderr.strip()[:200]}",
        )
```

**Step 3: Sanity check — import without error**

Run: `.venv/bin/python -c "from src.minimax_cli.errors import MmxError, MmXNotInstalledError, MmXTimeoutError, MmXAuthError, MmXParseError, MmXUnexpectedError; print('ok')"`
Expected: `ok`

**Step 4: Commit**

```bash
git add src/minimax_cli/__init__.py src/minimax_cli/errors.py
git commit -m "feat(minimax_cli): exception hierarchy + empty package marker"
```

---

### Task 3: `src/minimax_cli/runner.py` — subprocess wrapper + error classifier

**Files:**
- Create: `src/minimax_cli/runner.py`
- Test: `tests/test_minimax_cli/__init__.py` (empty)
- Test: `tests/test_minimax_cli/test_runner.py`

**Step 1: Write the failing tests**

Create `/Users/wz/Documents/iFun/github/ai_writer/tests/test_minimax_cli/__init__.py`:

```python
"""Tests for the minimax_cli subprocess wrapper."""
```

Create `/Users/wz/Documents/iFun/github/ai_writer/tests/test_minimax_cli/test_runner.py`:

```python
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
        mock_run.assert_called_once_with(
            ["mmx", "text", "chat"], capture_output=True, text=True, timeout=15
        )
        assert result is fake


def test_default_runner_does_not_inject_env():
    """Runner must NOT inject MINIMAX_API_KEY; mmx reads ~/.mmx/config.json itself."""
    fake = _fake_proc(returncode=0, stdout="ok")
    with patch(
        "src.minimax_cli.runner.subprocess.run", return_value=fake
    ) as mock_run:
        _default_runner(["mmx"], timeout=30)
        call_kwargs = mock_run.call_args.kwargs
        # env= must NOT be passed (or if passed, must be None)
        assert call_kwargs.get("env") is None
```

**Step 2: Run tests to confirm they fail**

Run: `.venv/bin/python -m pytest tests/test_minimax_cli/test_runner.py -v`
Expected: FAIL — `ModuleNotFoundError: No module named 'src.minimax_cli.runner'`

**Step 3: Implement runner.py**

Write `/Users/wz/Documents/iFun/github/ai_writer/src/minimax_cli/runner.py`:

```python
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


def _default_runner(cmd: List[str], timeout: int) -> subprocess.CompletedProcess:
    """Run mmx CLI via subprocess.run with 30s default timeout.

    Does NOT inject env — mmx reads ~/.mmx/config.json itself; env
    fallback is automatic if config is missing.
    """
    try:
        return subprocess.run(
            cmd,
            capture_output=True,
            text=True,
            timeout=timeout,
        )
    except subprocess.TimeoutExpired as e:
        raise MmXTimeoutError(timeout=timeout, cmd=cmd) from e
    except FileNotFoundError as e:
        raise MmXNotInstalledError(binary=cmd[0]) from e


def classify_proc(
    proc: subprocess.CompletedProcess, cmd: Optional[List[str]] = None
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
```

**Step 4: Run tests to confirm they pass**

Run: `.venv/bin/python -m pytest tests/test_minimax_cli/test_runner.py -v`
Expected: 8 passed

**Step 5: Commit**

```bash
git add src/minimax_cli/runner.py tests/test_minimax_cli/test_runner.py tests/test_minimax_cli/__init__.py
git commit -m "feat(minimax_cli): subprocess runner + error classifier"
```

---

### Task 4: `src/minimax_cli/text.py` — text response parser

**Files:**
- Create: `src/minimax_cli/text.py`
- Test: `tests/test_minimax_cli/test_text.py`

**Step 1: Write failing tests**

Create `/Users/wz/Documents/iFun/github/ai_writer/tests/test_minimax_cli/test_text.py`:

```python
"""Tests for text response parser.

Schema hypothesis (verified in Task 1):
{"text": "...", "usage": {"input_tokens": N, "output_tokens": N}}

If Task 1 probe reveals a different schema, these tests fail; adjust
the parser (not the tests) to match real CLI output.
"""
import json
from unittest.mock import MagicMock
import subprocess
import pytest
from src.minimax_cli.text import _parse_text_response, CompletionResult
from src.minimax_cli.errors import MmXParseError


def _fake_proc(stdout: str, returncode: int = 0):
    p = MagicMock(spec=subprocess.CompletedProcess)
    p.returncode = returncode
    p.stdout = stdout
    p.stderr = ""
    return p


def test_parse_text_success_returns_completion_result():
    payload = json.dumps({
        "text": "hello world",
        "usage": {"input_tokens": 12, "output_tokens": 5},
    })
    proc = _fake_proc(stdout=payload)
    result = _parse_text_response(proc)
    assert isinstance(result, CompletionResult)
    assert result.text == "hello world"
    assert result.input_tokens == 12
    assert result.output_tokens == 5
    assert result.model == "MiniMax-M3"


def test_parse_text_missing_text_field_raises_parse_error():
    payload = json.dumps({"usage": {"input_tokens": 1, "output_tokens": 1}})
    proc = _fake_proc(stdout=payload)
    with pytest.raises(MmXParseError) as exc:
        _parse_text_response(proc)
    assert "unparseable" in str(exc.value).lower()


def test_parse_text_missing_usage_field_defaults_to_zero():
    payload = json.dumps({"text": "hi"})
    proc = _fake_proc(stdout=payload)
    result = _parse_text_response(proc)
    assert result.text == "hi"
    assert result.input_tokens == 0
    assert result.output_tokens == 0


def test_parse_text_invalid_json_raises_parse_error():
    proc = _fake_proc(stdout="not json at all")
    with pytest.raises(MmXParseError):
        _parse_text_response(proc)


def test_parse_text_empty_stdout_raises_parse_error():
    proc = _fake_proc(stdout="")
    with pytest.raises(MmXParseError):
        _parse_text_response(proc)
```

**Step 2: Run tests to confirm they fail**

Run: `.venv/bin/python -m pytest tests/test_minimax_cli/test_text.py -v`
Expected: FAIL — `ModuleNotFoundError: No module named 'src.minimax_cli.text'`

**Step 3: Implement text.py**

Write `/Users/wz/Documents/iFun/github/ai_writer/src/minimax_cli/text.py`:

```python
"""Parse mmx text chat stdout into CompletionResult.

The dataclass shape mirrors the existing MinimaxClient.CompletionResult
so adapters in src/writer/platforms/ don't need changes.
"""
import json
from dataclasses import dataclass
from typing import Any
from src.minimax_cli.errors import MmXParseError


@dataclass
class CompletionResult:
    text: str
    input_tokens: int
    output_tokens: int
    model: str


def _parse_text_response(proc) -> CompletionResult:
    """Parse a CompletedProcess into CompletionResult. Raise MmXParseError on bad JSON."""
    raw = (proc.stdout or "").strip()
    if not raw:
        raise MmXParseError(raw="<empty stdout>", reason="empty response")
    try:
        data = json.loads(raw)
    except json.JSONDecodeError as e:
        raise MmXParseError(raw=raw, reason=f"invalid json: {e}") from e
    if not isinstance(data, dict):
        raise MmXParseError(raw=raw, reason="top-level not an object")
    text = data.get("text")
    if not isinstance(text, str):
        raise MmXParseError(raw=raw, reason="missing or non-string 'text' field")
    usage = data.get("usage", {}) or {}
    return CompletionResult(
        text=text,
        input_tokens=int(usage.get("input_tokens", 0)),
        output_tokens=int(usage.get("output_tokens", 0)),
        model="MiniMax-M3",
    )
```

**Step 4: Run tests to confirm pass**

Run: `.venv/bin/python -m pytest tests/test_minimax_cli/test_text.py -v`
Expected: 5 passed

**Step 5: Commit**

```bash
git add src/minimax_cli/text.py tests/test_minimax_cli/test_text.py
git commit -m "feat(minimax_cli): text response parser"
```

---

### Task 5: `src/minimax_cli/image.py` — image response parser

**Files:**
- Create: `src/minimax_cli/image.py`
- Test: `tests/test_minimax_cli/test_image.py`

**Step 1: Write failing tests**

Create `/Users/wz/Documents/iFun/github/ai_writer/tests/test_minimax_cli/test_image.py`:

```python
"""Tests for image response parser.

Hypothesis: --output-format base64 writes a raw base64 string to stdout.
If Task 1 probe shows JSON-wrapped output instead, adjust parser.
"""
import base64
import json
from unittest.mock import MagicMock
import subprocess
import pytest
from src.minimax_cli.image import _parse_image_response
from src.minimax_cli.errors import MmXParseError


def _fake_proc(stdout: str, returncode: int = 0):
    p = MagicMock(spec=subprocess.CompletedProcess)
    p.returncode = returncode
    p.stdout = stdout
    p.stderr = ""
    return p


def test_parse_image_success_returns_dict_with_b64():
    raw_b64 = base64.b64encode(b"fake-image-bytes").decode()
    proc = _fake_proc(stdout=raw_b64)
    result = _parse_image_response(proc)
    assert "b64" in result
    assert result["b64"] == raw_b64


def test_parse_image_json_wrapped_format():
    """If CLI returns JSON {"image_base64": "..."} instead of raw, parser handles both."""
    raw_b64 = base64.b64encode(b"x").decode()
    payload = json.dumps({"image_base64": raw_b64})
    proc = _fake_proc(stdout=payload)
    result = _parse_image_response(proc)
    assert result["b64"] == raw_b64


def test_parse_image_empty_stdout_raises():
    proc = _fake_proc(stdout="")
    with pytest.raises(MmXParseError):
        _parse_image_response(proc)


def test_parse_image_invalid_base64_raises():
    """Non-base64 string should not silently pass through."""
    proc = _fake_proc(stdout="!!!not-base64!!!")
    with pytest.raises(MmXParseError):
        _parse_image_response(proc)
```

**Step 2: Run tests to confirm they fail**

Run: `.venv/bin/python -m pytest tests/test_minimax_cli/test_image.py -v`
Expected: FAIL — `ModuleNotFoundError`

**Step 3: Implement image.py**

Write `/Users/wz/Documents/iFun/github/ai_writer/src/minimax_cli/image.py`:

```python
"""Parse mmx image generate stdout into a dict with 'b64' key.

Supports two output shapes (verified by Task 1 probe):
- Raw base64 string (preferred for --output-format base64)
- JSON object {"image_base64": "..."} (fallback for future CLI versions)

The dict shape matches the existing _extract_b64 contract so the rest of
ImageGenerator can stay unchanged.
"""
import base64
import json
import re
from src.minimax_cli.errors import MmXParseError


def _parse_image_response(proc) -> dict:
    """Return {'b64': '...'} or raise MmXParseError."""
    raw = (proc.stdout or "").strip()
    if not raw:
        raise MmXParseError(raw="<empty stdout>", reason="empty response")
    # Try JSON first
    b64 = None
    try:
        data = json.loads(raw)
        if isinstance(data, dict):
            b64 = data.get("image_base64") or data.get("base64") or data.get("b64")
    except json.JSONDecodeError:
        pass
    # Fall back to raw-stdin interpretation
    if b64 is None:
        b64 = raw
    # Validate it's at least base64-alphabet (not perfect, but catches obvious garbage)
    if not re.fullmatch(r"[A-Za-z0-9+/=\s]+", b64):
        raise MmXParseError(raw=raw[:80], reason="not valid base64 alphabet")
    # Decode to validate
    try:
        base64.b64decode(b64, validate=True)
    except (ValueError, TypeError) as e:
        raise MmXParseError(raw=raw[:80], reason=f"base64 decode failed: {e}") from e
    return {"b64": b64}
```

**Step 4: Run tests to confirm pass**

Run: `.venv/bin/python -m pytest tests/test_minimax_cli/test_image.py -v`
Expected: 4 passed

**Step 5: Commit**

```bash
git add src/minimax_cli/image.py tests/test_minimax_cli/test_image.py
git commit -m "feat(minimax_cli): image response parser (raw + json-wrapped)"
```

---

### Task 6: `src/minimax_cli/quota.py` — quota parser (interface only)

**Files:**
- Create: `src/minimax_cli/quota.py`
- Test: `tests/test_minimax_cli/test_quota.py`

**Step 1: Write failing tests**

Create `/Users/wz/Documents/iFun/github/ai_writer/tests/test_minimax_cli/test_quota.py`:

```python
"""Tests for quota parser. Interface stability for next spec's pipeline integration."""
from src.minimax_cli.quota import parse_quota


def test_parse_quota_extracts_generic_remaining():
    """Generic quota line: '通用    剩余             89%'"""
    stdout = """
╭────────────────────────────────────────────────────────────────────────╮
│ MINIMAX  TokenPlan 配额面板              周期: 2026-08-09 — 2026-08-16 │
├────────────────────────────────────────────────────────────────────────┤
│ 通用    剩余             89%   周剩余              无限  重置 52m      │
├────────────────────────────────────────────────────────────────────────┤
│ 视频    剩余            0 / 3  周剩余            0 / 21  重置 9h 52m   │
╰────────────────────────────────────────────────────────────────────────╯
""".strip()
    result = parse_quota(stdout)
    assert result["generic_remaining_pct"] == 89
    assert result["video_remaining"] == 0
    assert result["video_quota"] == 3


def test_parse_quota_returns_empty_dict_on_empty():
    assert parse_quota("") == {}


def test_parse_quota_returns_empty_dict_on_unparseable():
    assert parse_quota("not a quota panel") == {}
```

**Step 2: Run tests to confirm fail**

Run: `.venv/bin/python -m pytest tests/test_minimax_cli/test_quota.py -v`
Expected: FAIL — `ModuleNotFoundError`

**Step 3: Implement quota.py**

Write `/Users/wz/Documents/iFun/github/ai_writer/src/minimax_cli/quota.py`:

```python
"""Parse mmx quota panel output.

Interface-only for now — not called by src/pipeline.py. Provides a
stable parse_quota(stdout) -> dict that the next spec (new capabilities)
can integrate as a preflight health check.

Recognized fields:
- generic_remaining_pct: int (0-100)
- video_remaining: int
- video_quota: int
"""
import re


_GENERIC_RE = re.compile(r"通用\s+剩余\s+(\d+)%")
_VIDEO_RE = re.compile(r"视频\s+剩余\s+(\d+)\s*/\s*(\d+)")


def parse_quota(stdout: str) -> dict:
    """Parse mmx quota panel stdout. Returns dict with recognized fields; missing fields are absent."""
    if not stdout or not isinstance(stdout, str):
        return {}
    result = {}
    m = _GENERIC_RE.search(stdout)
    if m:
        result["generic_remaining_pct"] = int(m.group(1))
    m = _VIDEO_RE.search(stdout)
    if m:
        result["video_remaining"] = int(m.group(1))
        result["video_quota"] = int(m.group(2))
    return result
```

**Step 4: Run tests to confirm pass**

Run: `.venv/bin/python -m pytest tests/test_minimax_cli/test_quota.py -v`
Expected: 3 passed

**Step 5: Commit**

```bash
git add src/minimax_cli/quota.py tests/test_minimax_cli/test_quota.py
git commit -m "feat(minimax_cli): quota parser (interface only, for next spec)"
```

---

### Task 7: `src/minimax_client.py` — convert to thin wrapper

**Files:**
- Modify: `src/minimax_client.py` (full rewrite)

**Step 1: Write a regression test that calls real `MinimaxClient.complete` via fake runner**

This test verifies the public method signature stays unchanged.

Append to `/Users/wz/Documents/iFun/github/ai_writer/tests/test_minimax_cli/test_runner.py` (do not create a new file):

```python
# --- regression test: MinimaxClient public API preserved ---

def test_minimax_client_complete_uses_runner():
    """MinimaxClient.complete must delegate to self.runner and return CompletionResult."""
    import json
    from unittest.mock import patch
    from src.minimax_client import MinimaxClient

    fake_proc = MagicMock(spec=subprocess.CompletedProcess)
    fake_proc.returncode = 0
    fake_proc.stdout = json.dumps({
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

    # cmd shape
    assert captured["cmd"][0] == "mmx"
    assert captured["cmd"][1] == "text"
    assert captured["cmd"][2] == "chat"
    assert "--system" in captured["cmd"]
    assert "--user" in captured["cmd"]
    assert "--json" in captured["cmd"]
    # default timeout 30
    assert captured["timeout"] == 30

    # result shape (same as old CompletionResult)
    assert result.text == "hi"
    assert result.input_tokens == 1
    assert result.output_tokens == 2
    assert result.model == "MiniMax-M3"
```

**Step 2: Run test to confirm fail**

Run: `.venv/bin/python -m pytest tests/test_minimax_cli/test_runner.py::test_minimax_client_complete_uses_runner -v`
Expected: FAIL — current `MinimaxClient` uses OpenAI SDK, not subprocess

**Step 3: Rewrite `src/minimax_client.py`**

Replace entire file contents with:

```python
"""MiniMax M3 client (mmx CLI subprocess wrapper).

Public API unchanged: MinimaxClient().complete(system, user, max_tokens, temperature)
returns a CompletionResult dataclass with text, input_tokens, output_tokens, model.

The actual M3 call is delegated to mmx CLI via subprocess (src.minimax_cli.runner).
Tests inject a fake runner via the constructor.
"""
from dataclasses import dataclass
from typing import Callable, Optional
from src.minimax_cli.runner import _default_runner, classify_proc
from src.minimax_cli.text import _parse_text_response, CompletionResult


@dataclass
class _LegacyCompletionResult:
    """Backward-compat alias for code that imports the old name from this module."""
    text: str
    input_tokens: int
    output_tokens: int
    model: str


# Re-export so `from src.minimax_client import CompletionResult` still works
CompletionResult = CompletionResult  # type: ignore[misc,assignment]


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
        disable_thinking: bool = True,  # kept for API compat; mmx CLI may or may not respect
    ) -> CompletionResult:
        cmd = [
            "mmx", "text", "chat",
            "--system", system,
            "--user", user,
            "--max-tokens", str(max_tokens),
            "--temperature", str(temperature),
            "--json",
        ]
        proc = self.runner(cmd, timeout=self.timeout)
        classify_proc(proc, cmd=cmd)  # raises MmXError subclass on failure
        return _parse_text_response(proc)
```

**Step 4: Run test to confirm pass**

Run: `.venv/bin/python -m pytest tests/test_minimax_cli/test_runner.py::test_minimax_client_complete_uses_runner -v`
Expected: PASS

**Step 5: Run full writer test suite to verify adapters still work**

Run: `.venv/bin/python -m pytest tests/test_writer/ -q`
Expected: all green (adapters mock `MinimaxClient.complete`, signature unchanged)

**Step 6: Commit**

```bash
git add src/minimax_client.py tests/test_minimax_cli/test_runner.py
git commit -m "refactor(minimax_client): thin wrapper around mmx CLI subprocess"
```

---

### Task 8: `src/image_gen/generator.py` — rewrite `_call_api` to use mmx CLI

**Files:**
- Modify: `src/image_gen/generator.py` (only `_call_api` and `__init__`)
- Modify: `tests/test_image_gen/test_generator.py` (rewrite mocks)

**Step 1: Rewrite tests/test_image_gen/test_generator.py mock target**

The existing tests in `tests/test_image_gen/test_generator.py` mock `requests.post`. They must now mock `subprocess.run` inside `src.minimax_cli.runner`. Replace the mock decorator pattern in each test:

Find each occurrence of:
```python
with patch("src.image_gen.generator.requests.post", side_effect=fake_post):
```
Replace with:
```python
with patch("src.minimax_cli.runner.subprocess.run", side_effect=fake_run):
```

And each fake_post function needs to become a fake_run that returns a fake CompletedProcess. Pattern:

Replace fake_post blocks like:
```python
def fake_post(url, **kwargs):
    captured["url"] = url
    r = MagicMock = type("R", (), {})()
    r.status_code = 200
    r.text = '{"data": {"image_base64": ["aGVsbG8="]}}'
    r.json = lambda: {"data": {"image_base64": ["aGVsbG8="]}}
    return r
```

With:
```python
def fake_run(cmd, **kwargs):
    captured["cmd"] = cmd
    p = MagicMock(spec=subprocess.CompletedProcess)
    p.returncode = 0
    p.stdout = "aGVsbG8="  # raw base64 of "hello"
    p.stderr = ""
    return p
```

Do this for each test in the file. After all changes, the file should no longer import `requests` (delete `import requests` if it's only used by old mocks).

**Step 2: Run tests to confirm they fail (with current generator.py)**

Run: `.venv/bin/python -m pytest tests/test_image_gen/test_generator.py -v`
Expected: FAIL — generator still uses `requests.post`, not subprocess

**Step 3: Rewrite `src/image_gen/generator.py` `_call_api` and `__init__`**

Replace the entire contents of `src/image_gen/generator.py` with:

```python
"""MiniMax image generation (mmx CLI subprocess wrapper).

Public API unchanged: ImageGenerator().generate(prompt, filename, aspect_ratio)
returns an ImageResult; generate_with_fallback() preserves the SVG-placeholder
fallback semantics so pipeline never breaks.
"""
import base64
from dataclasses import dataclass
from pathlib import Path
from typing import Callable, Optional
from src.minimax_cli.runner import _default_runner, classify_proc
from src.minimax_cli.image import _parse_image_response
from src.utils.config import project_root


class ImageGenError(ValueError):
    """Image generation returned unparseable content (distinct from rate/network errors)."""


@dataclass
class ImageResult:
    path: Path
    url: str  # legacy field; base64 mode leaves empty
    used_fallback: bool = False
    image_b64: str = ""  # debug


class ImageGenerator:
    def __init__(
        self,
        runner: Callable = _default_runner,
        output_dir: Optional[Path] = None,
        timeout: int = 60,
    ):
        self.runner = runner
        self.output_dir = output_dir or (project_root() / "output" / "images")
        self.output_dir.mkdir(parents=True, exist_ok=True)
        self.timeout = timeout

    def _call_api(self, prompt: str, aspect_ratio: str = "1:1") -> dict:
        """Call mmx image generate and parse stdout into {'b64': '...'}."""
        cmd = [
            "mmx", "image", "generate",
            "--prompt", prompt,
            "--aspect-ratio", aspect_ratio,
            "--output-format", "base64",
        ]
        proc = self.runner(cmd, timeout=self.timeout)
        classify_proc(proc, cmd=cmd)  # raises MmXError on failure
        return _parse_image_response(proc)

    @staticmethod
    def _save_b64(b64: str, path: Path) -> None:
        path.write_bytes(base64.b64decode(b64))

    def generate(
        self,
        prompt: str,
        filename: str,
        aspect_ratio: str = "1:1",
    ) -> ImageResult:
        """Generate a single image via mmx CLI."""
        safe_name = Path(filename).name
        path = self.output_dir / safe_name
        data = self._call_api(prompt, aspect_ratio=aspect_ratio)
        b64 = data["b64"]
        self._save_b64(b64, path)
        return ImageResult(path=path, url="", used_fallback=False, image_b64=b64[:50])

    def generate_with_fallback(
        self,
        prompt: str,
        filename: str,
        aspect_ratio: str = "1:1",
    ) -> ImageResult:
        try:
            return self.generate(prompt, filename, aspect_ratio=aspect_ratio)
        except Exception as e:
            safe_name = Path(filename).name
            path = self.output_dir / safe_name
            placeholder = (
                f'<?xml version="1.0"?>\n'
                f'<svg xmlns="http://www.w3.org/2000/svg" width="512" height="512" viewBox="0 0 512 512">\n'
                f'  <rect width="512" height="512" fill="#f5f5f5"/>\n'
                f'  <text x="256" y="240" font-size="20" text-anchor="middle" fill="#999">[图片未生成]</text>\n'
                f'  <text x="256" y="270" font-size="14" text-anchor="middle" fill="#bbb">{safe_name}</text>\n'
                f'  <text x="256" y="300" font-size="11" text-anchor="middle" fill="#ccc">prompt: {prompt[:60]}...</text>\n'
                f'  <text x="256" y="330" font-size="10" text-anchor="middle" fill="#e88">[err: {str(e)[:50]}]</text>\n'
                f'</svg>\n'
            )
            path.write_text(placeholder, encoding="utf-8")
            return ImageResult(path=path, url="", used_fallback=True)
```

**Step 4: Run image_gen tests to confirm pass**

Run: `.venv/bin/python -m pytest tests/test_image_gen/ -v`
Expected: all green (with the rewritten mocks from Step 1)

**Step 5: Run full pipeline test**

Run: `.venv/bin/python -m pytest tests/test_pipeline.py -v`
Expected: `test_run_pipeline_end_to_end` and others green

**Step 6: Commit**

```bash
git add src/image_gen/generator.py tests/test_image_gen/test_generator.py
git commit -m "refactor(image_gen): thin wrapper around mmx image generate subprocess"
```

---

### Task 9: Delete Kimi → M3 fallback in `src/reviewer/reviewer.py`

**Files:**
- Modify: `src/reviewer/reviewer.py:36` (delete `_is_kimi_quota_error`)
- Modify: `src/reviewer/reviewer.py:140-156` (simplify `_safe_check`)
- Modify: `src/reviewer/reviewer.py:208-210` (delete "Kimi 不可用" log)

**Step 1: Read reviewer.py to identify exact lines**

Run: `grep -n "_is_kimi_quota_error\|_kimi_disabled\|_ask_m3\|已切到 M3" src/reviewer/reviewer.py`

Note the exact line numbers. Plan continues assuming:
- L36: `def _is_kimi_quota_error(reason: str) -> bool:` — delete this function (and any helpers it uses)
- L140-156: `_safe_check` body — replace with simplified version
- L152-154: `_ask_m3` method call — delete call (and the method itself)
- L208-210: log line — delete

**Step 2: Write a regression test that verifies no fallback exists**

Append to `/Users/wz/Documents/iFun/github/ai_writer/tests/test_minimax_cli/test_runner.py` (or create `tests/test_reviewer/test_no_m3_fallback.py` if it doesn't exist):

```python
"""Regression test: Kimi failure does NOT trigger M3 fallback."""
from unittest.mock import MagicMock, patch
from src.reviewer.reviewer import Reviewer


def test_kimi_failure_does_not_fallback_to_m3():
    """When Kimi raises, reviewer must NOT call MinimaxClient.complete()."""
    reviewer = Reviewer.__new__(Reviewer)  # bypass __init__
    reviewer.kimi = MagicMock()
    reviewer.kimi.check.side_effect = Exception("kimi quota exhausted")

    # Spy on MinimaxClient.complete
    with patch("src.reviewer.reviewer.MinimaxClient") as mock_client_cls:
        result = reviewer._safe_check("sensitivity", "body text")

    # Verify NO fallback to M3
    mock_client_cls.assert_not_called()
    # Result should be the "skip" response
    assert result["pass"] is True
    assert result["issues"] == []
    assert "未审" in result["reason"]
    assert "kimi quota exhausted" in result["reason"]
```

**Step 3: Run test to confirm fail**

Run: `.venv/bin/python -m pytest tests/test_reviewer/test_no_m3_fallback.py -v 2>/dev/null || .venv/bin/python -m pytest tests/test_minimax_cli/test_runner.py::test_kimi_failure_does_not_fallback_to_m3 -v`
Expected: FAIL — current reviewer still calls M3 on Kimi failure

**Step 4: Edit `src/reviewer/reviewer.py`**

Apply these edits in order. Use the Edit tool with exact old_string / new_string.

Edit A — delete `_is_kimi_quota_error` function:

Find:
```python
def _is_kimi_quota_error(reason: str) -> bool:
    """判断 Kimi 报错是否是 quota / 额度耗尽。"""
    keywords = ["quota", "rate limit", "额度", "余额", "insufficient"]
    return any(kw in reason.lower() for kw in keywords)
```
Replace with: (delete, leave nothing — but ensure surrounding blank lines stay clean)

Edit B — simplify `_safe_check`:

Find (the entire method body starting with `def _safe_check`):
```python
    def _safe_check(self, name: str, content: str, **kwargs) -> dict:
        """单次预审：先 Kimi，失败/Kimi 配额错 → 切 M3。"""
        # 已经被本次 review 标记 Kimi 不可用
        if self._kimi_disabled:
            prompt = self._format_prompt(name, content, **kwargs)
            return self._ask_m3(prompt)

        # 先 Kimi
        try:
            prompt = self._format_prompt(name, content, **kwargs)
            return self.kimi.check(prompt=prompt)
        except Exception as e:
            reason = str(e)
            if _is_kimi_quota_error(reason):
                # 整个 review 期间切到 M3
                self._kimi_disabled = True
                return self._ask_m3(self._format_prompt(name, content, **kwargs))
            # 临时错误（timeout / network）只跳过本次
            return {"pass": True, "issues": [], "reason": f"未审：{reason[:120]}"}
```

Replace with:
```python
    def _safe_check(self, name: str, content: str, **kwargs) -> dict:
        """单次预审：调 Kimi。失败仅跳过本次检查，不做 M3 兜底（mmx CLI 不再有 quota fallback 语义）。"""
        try:
            prompt = self._format_prompt(name, content, **kwargs)
            return self.kimi.check(prompt=prompt)
        except Exception as e:
            reason = str(e)
            return {"pass": True, "issues": [], "reason": f"未审：{reason[:120]}"}
```

Edit C — delete `_ask_m3` method and any remaining references:

Find the `_ask_m3` method definition (it's just after `_safe_check`):
```python
    def _ask_m3(self, prompt: str) -> dict:
        """Kimi 失败后用 M3 兜底预审。"""
        try:
            resp = self.client.complete(
                system="你是内容审核助手，请严格按 JSON 返回。",
                user=prompt,
                max_tokens=400,
                temperature=0.2,
            )
            text = resp.text
            return _parse_json_response(text)
        except Exception as e:
            return {
                "pass": True, "issues": [],
                "reason": f"M3 返回无法解析：{text[:80]}",
            }
```
Replace with: (delete entirely)

Edit D — delete the `_kimi_disabled` log in `review()`:

Find:
```python
            # 一旦 Kimi 失败 + M3 接手成功，下次 platform 直接走 M3
            if self._kimi_disabled:
                print(f"  [info] Kimi 不可用，本平台及后续已切到 M3 fallback")
```
Replace with: (delete entirely)

Edit E — delete `__init__` line `self._kimi_disabled = False`:

Find the `__init__` method body and remove the `self._kimi_disabled = False` line. Use Edit with the surrounding context to locate it uniquely.

**Step 5: Run test to confirm pass**

Run: `.venv/bin/python -m pytest tests/test_minimax_cli/test_runner.py::test_kimi_failure_does_not_fallback_to_m3 -v`
Expected: PASS

**Step 6: Run all reviewer tests**

Run: `.venv/bin/python -m pytest tests/test_reviewer/ -q`
Expected: all green

**Step 7: Run full test suite**

Run: `.venv/bin/python -m pytest tests/ -q`
Expected: all green; no regressions

**Step 8: Commit**

```bash
git add src/reviewer/reviewer.py tests/test_minimax_cli/test_runner.py
git commit -m "refactor(reviewer): delete Kimi→M3 fallback (Token Plan no quota-fallback semantic)"
```

---

### Task 10: Incident log `action_required` field + pipeline integration

**Files:**
- Modify: `src/pipeline.py` (find `log_incident` callsite, add `action_required` if present on exception)
- Test: `tests/test_minimax_cli/test_incident_action.py`

**Step 1: Write failing test**

Create `/Users/wz/Documents/iFun/github/ai_writer/tests/test_minimax_cli/test_incident_action.py`:

```python
"""Tests for incident log action_required field."""
import json
import os
from pathlib import Path
import tempfile
from unittest.mock import MagicMock
import subprocess
from src.minimax_cli.errors import MmXAuthError, MmXNotInstalledError
from src.minimax_cli.runner import _default_runner


def test_mmx_auth_error_writes_action_required():
    """MmXAuthError's action_required must be written to incidents.log."""
    fake_proc = MagicMock(spec=subprocess.CompletedProcess)
    fake_proc.returncode = 2
    fake_proc.stdout = ""
    fake_proc.stderr = "401 unauthorized"

    # Use a real run_pipeline with a fake adapter to trigger incident path
    # Simpler: call the helper directly. We'll test log_incident below.
    from src.pipeline import log_incident  # import here to allow patching
    # ... (see step 3 for actual implementation details)
    raise NotImplementedError("filled by implementer after step 3")


def test_log_incident_appends_action_required_for_mmx_auth_error(tmp_path, monkeypatch):
    """When exception is MmXAuthError, log_incident must include action_required."""
    monkeypatch.setattr("src.pipeline.data_dir", lambda: tmp_path)
    from src.pipeline import log_incident
    from src.minimax_cli.errors import MmXAuthError

    exc = MmXAuthError(stderr="401")
    log_incident("test_module", "auth failed", final_state="failed", exc=exc)

    log_path = tmp_path / "incidents.log"
    lines = log_path.read_text(encoding="utf-8").strip().split("\n")
    assert len(lines) == 1
    entry = json.loads(lines[0])
    assert entry["action_required"] is not None
    assert "mmx auth login" in entry["action_required"]
```

**Step 2: Run test to confirm fail**

Run: `.venv/bin/python -m pytest tests/test_minimax_cli/test_incident_action.py -v`
Expected: FAIL — current `log_incident` doesn't accept `exc` param or `action_required`

**Step 3: Inspect current `log_incident` and modify**

Read `src/pipeline.py` to find `log_incident` definition. Likely signature:

```python
def log_incident(module: str, error: str, retries: int = 0, final_state: str = "running"):
    ...
```

Modify to accept optional `exc: Optional[Exception] = None`. If exc has `action_required` attribute (duck-typed), include it in the JSONL line. Otherwise omit.

Concrete edit:

Find:
```python
def log_incident(module: str, error: str, retries: int = 0, final_state: str = "running"):
    """记录一次错误事件到 data/incidents.log (JSONL 格式)。"""
    line = json.dumps({
        "timestamp": datetime.datetime.now().isoformat(),
        "module": module,
        "error": error[:500],
        "retries": retries,
        "final_state": final_state,
    }, ensure_ascii=False)
```

Replace with:
```python
def log_incident(module: str, error: str, retries: int = 0, final_state: str = "running", exc: Optional[Exception] = None):
    """记录一次错误事件到 data/incidents.log (JSONL 格式)。

    If exc has an `action_required` attribute (set by MmXAuthError / MmXNotInstalledError),
    include it in the log entry for the dashboard diagnostics tab.
    """
    entry = {
        "timestamp": datetime.datetime.now().isoformat(),
        "module": module,
        "error": error[:500],
        "retries": retries,
        "final_state": final_state,
    }
    action_required = getattr(exc, "action_required", None)
    if action_required:
        entry["action_required"] = action_required
    line = json.dumps(entry, ensure_ascii=False)
```

Also modify the callsite in `src/pipeline.py` step 5 (the platform loop) to pass `exc=e` to `log_incident`:

Find:
```python
        except Exception as e:
            log_incident(f"platform_{p}", str(e), final_state="failed")
            continue
```

Replace with:
```python
        except Exception as e:
            log_incident(f"platform_{p}", str(e), final_state="failed", exc=e)
            continue
```

**Step 4: Run test to confirm pass**

Run: `.venv/bin/python -m pytest tests/test_minimax_cli/test_incident_action.py -v`
Expected: 2 passed (the test in step 1 with NotImplementedError may need adjusting — remove it and rely on the second test that actually exercises log_incident)

**Step 5: Run full test suite**

Run: `.venv/bin/python -m pytest tests/ -q`
Expected: 0 failed

**Step 6: Commit**

```bash
git add src/pipeline.py tests/test_minimax_cli/test_incident_action.py
git commit -m "feat(pipeline): incident log action_required field for MmxError subclasses"
```

---

### Task 11: Edit `scripts/daily_pipeline.py` docstring + CLAUDE.md decision table

**Files:**
- Modify: `scripts/daily_pipeline.py:7` (docstring)
- Modify: `CLAUDE.md` (decision table)

**Step 1: Edit `scripts/daily_pipeline.py`**

Find line 7:
```
  4. Kimi CLI 预审（额度耗尽自动切 M3 fallback）
```
Replace with:
```
  4. Kimi CLI 预审（失败仅跳过单次检查，无 M3 兜底）
```

**Step 2: Edit CLAUDE.md decision table**

Open `/Users/wz/Documents/iFun/github/ai_writer/CLAUDE.md`. Find the existing "Kimi → M3 fallback" row in the table:

```markdown
| **Kimi → M3 fallback** | Kimi 额度耗尽时自动切 MiniMax M3（_is_kimi_quota_error 关键字检测） |
```

Replace with:
```markdown
| **Kimi 不再做 M3 兜底** | mmx CLI Token Plan 不再有 quota fallback 语义；Kimi 失败仅跳过单次预审检查 |
```

Then append 4 new rows at the end of the same table (after the last `| ... |` row):

```markdown
| **mmx CLI 作为唯一 M3 调用入口** | `src/minimax_cli/` subprocess wrapper；`MinimaxClient` / `ImageGenerator` 保留为 thin wrapper；CLI 不可用不静默 fallback，平台直接 `markdown_failed` |
| **凭据双路径** | `config/.env` (env var, gitignored) + `~/.mmx/config.json` (CLI 本地, 必须 chmod 600)；subprocess 不主动注入 env，由 mmx CLI 自己解析 |
| **异常分层 + action_required** | `MmxError` 5 子类（NotInstalled/Timeout/Auth/Parse/Unexpected）；`MmXAuthError` / `MmXNotInstalledError` 写 `action_required` 进 incidents.log 给仪表盘 diagnostics tab |
| **SKILL 项目本地化** | `npx skills add MiniMax-AI/cli -y`（去掉 `-g`），装到 `.claude/skills/MiniMax-AI/cli/`；未审计即接受行为偏移，rollback: `rm -rf .claude/skills/MiniMax-AI` |
```

**Step 3: Verify changes look right**

Run: `git diff CLAUDE.md scripts/daily_pipeline.py | head -50`

**Step 4: Run full test suite (no logic changes, just docs)**

Run: `.venv/bin/python -m pytest tests/ -q`
Expected: still green

**Step 5: Commit**

```bash
git add scripts/daily_pipeline.py CLAUDE.md
git commit -m "docs: record mmx CLI replacement + Kimi fallback deletion"
```

---

### Task 12: End-to-end dry-run verification

**Files:**
- No edits — verification only

**Step 1: Confirm full test suite is green**

Run: `.venv/bin/python -m pytest tests/ -q`
Expected: 0 failed, 170+ passed (170 = 156 baseline + ~20 new minimax_cli tests, minus any deleted tests)

If anything fails, STOP and fix before proceeding.

**Step 2: Dry-run the pipeline with a verified seed**

Run:
```bash
.venv/bin/python -c "
import os, json
from pathlib import Path
os.environ.setdefault('MINIMAX_API_KEY', 'dryrun-placeholder')
from src.knowledge_base.models import load_seeds
from src.pipeline import run_pipeline
seeds = load_seeds(Path('data/seeds.json'))
verified = [s for s in seeds if s.verified]
if not verified:
    raise SystemExit('No verified seeds — curator will refuse to pick')
r = run_pipeline(dry_run=True, no_images=True, seed_id=verified[0].id)
plat = r.get('platforms')
print(json.dumps({'date': r.get('date'), 'platforms': sorted(plat) if isinstance(plat, list) else list((plat or {}).keys()), 'error': r.get('error')}, ensure_ascii=False, indent=2))
"
```

Expected output: 5 platforms listed (`wechat`, `xiaohongshu`, `toutiao`, `zhihu`, `douyin`), `error: null`.

Note: `dry_run=True` patches adapter.render to return FakeContent; no real mmx CLI calls are made. This step verifies pipeline structure survives the wrapper changes — that all 5 platforms can still be iterated and that no import error or signature mismatch blocks the loop.

**Step 3: (Optional, manual) Real CLI smoke test**

User runs in their own terminal:
```bash
.venv/bin/python -c "
import os
from src.minimax_client import MinimaxClient
client = MinimaxClient()
result = client.complete(system='You are concise.', user='Reply with one word: hello', max_tokens=20, temperature=0.1)
print(result.text)
"
```
Expected: prints "hello" or similar one-word response.

If this succeeds, the entire chain (mmx CLI → runner → parser → CompletionResult) works end-to-end.

**Step 4: No commit** — this task is verification only.

---

### Task 13: Final code review + merge to main

**Files:**
- No edits — review and merge only

**Step 1: Review all commits on this branch**

Run: `git log --oneline 7d468a6..HEAD` (the range from spec commit to current HEAD)
Count commits: expect 11 commits (Tasks 2-11 produce 10 commits + Task 12 produces 0).

If fewer: investigate missing tasks. If more: investigate accidental commits.

**Step 2: Dispatch final code-reviewer subagent**

Use the superpowers:requesting-code-review skill with:
- BASE_SHA: `7d468a6` (spec commit)
- HEAD_SHA: current HEAD
- DESCRIPTION: "mmx CLI replacement (thin wrapper pattern)"
- PLAN_OR_REQUIREMENTS: this plan file path

Wait for reviewer verdict. If "Ready to merge: Yes", proceed. If "With fixes" or "No", apply fixes and re-review.

**Step 3: Merge to main (already on main)**

Since this plan runs on main directly (no separate feature branch was created), there is no merge step. Verify with:

Run: `git branch --show-current`
Expected: `main`

Run: `git log --oneline -15`
Expected: spec commit + 10 implementation commits all on main

**Step 4: Clean up scratch file**

Run: `rm -f /tmp/mmx_probe_results.md`

**Step 5: Report done**

Final message to user: "mmx CLI replacement complete. 11 commits on main. Test count: <N> passed. Branch ready."

---

## Success Criteria (final check)

- [ ] All 5 platform adapters render correctly (verified via `pytest tests/test_writer/`)
- [ ] 170+ tests pass, 0 fail
- [ ] Kimi→M3 fallback branch removed from `src/reviewer/reviewer.py`
- [ ] `data/incidents.log` accepts `action_required` field
- [ ] CLAUDE.md has 4 new rows + 1 edited row
- [ ] `scripts/daily_pipeline.py` docstring updated
- [ ] `python scripts/daily_pipeline.py --dry-run` (or equivalent dry-run snippet) returns 5 platforms, no error
- [ ] mmx CLI subprocess failure surfaces as `MmXError` subclass
