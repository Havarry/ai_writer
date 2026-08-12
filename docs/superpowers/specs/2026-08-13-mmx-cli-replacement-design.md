# MiniMax CLI Replacement — Design Spec

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this design task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Replace direct OpenAI-protocol M3 calls (`MinimaxClient`) and direct HTTP image calls (`ImageGenerator`) with mmx CLI subprocess invocations. Public class signatures stay identical so 130+ existing tests and adapter code need only mock-target swaps, not rewrites.

**Architecture:** Thin wrapper pattern — `MinimaxClient` and `ImageGenerator` become 10-line shells that delegate to a shared `src/minimax_cli/runner.py` subprocess wrapper. The runner parses stdout into typed responses (`MmxResponse`, `ImageBytes`), classifies stderr/returncode into typed exceptions (`MmXError` hierarchy with `MmXAuthError` / `MmXNotInstalledError` / `MmXTimeoutError` / `MmXParseError` / `MmXUnexpectedError`), and is mockable via constructor injection (`runner` callable). Existing Kimi→M3 fallback is **deleted** (Token Plan removes the quota-fallback semantic; Kimi remains the review tool, but if it fails it just skips that single check).

**Tech Stack:** Python 3, subprocess (stdlib), pytest. No new dependencies.

---

## Context

The repo currently calls MiniMax through two paths:

1. **Text chat (M3)** — `src/minimax_client.py` uses OpenAI SDK against `MINIMAX_BASE_URL`. 30s timeout, retry on `RateLimitError`/`APITimeoutError`/`APIConnectionError`. `CompletionResult` dataclass with `text`, `input_tokens`, `output_tokens`, `model`.

2. **Image generation (image-01)** — `src/image_gen/generator.py` POSTs to `{base_url}/image_generation` with `response_format=base64`. `generate_with_fallback()` writes an SVG placeholder on any failure so pipeline never breaks.

Reviewer (`src/reviewer/reviewer.py`) wraps **Kimi CLI** as a review tool (4 parallel checks: sensitivity / ai_flavor / fact_check / format_check). If Kimi returns a quota error, the reviewer falls back to M3 (`MinimaxClient.complete`) — this whole branch must be deleted because Token Plan removes the quota-fallback semantic.

User has confirmed:
- mmx CLI 1.0.19 installed (`mmx --version` works)
- Token Plan active (89% generic quota remaining per `mmx quota`)
- Already authenticated (`mmx auth status` shows `~/.mmx/config.json` with valid key)

---

## Components

### New: `src/minimax_cli/` package

```
src/minimax_cli/
├── __init__.py
├── runner.py        # _default_runner: subprocess.run wrapper, 30s timeout
├── text.py          # parse_text_response(stdout, stderr, returncode) -> MmxResponse
├── image.py         # parse_image_response(stdout, stderr, returncode) -> bytes
├── quota.py         # parse_quota(stdout) -> dict (interface only; not called by pipeline yet)
└── errors.py        # MmxError + 5 subclasses
```

### Modified: `src/minimax_client.py` (thin wrapper)

```python
class MinimaxClient:
    def __init__(self, runner=_default_runner, timeout=30):
        self.runner = runner
        self.timeout = timeout

    def complete(self, system, user, max_tokens, temperature, disable_thinking=True) -> CompletionResult:
        cmd = ["mmx", "text", "chat",
               "--system", system,
               "--user", user,
               "--max-tokens", str(max_tokens),
               "--temperature", str(temperature),
               "--json"]
        proc = self.runner(cmd, timeout=self.timeout)
        return _parse_text_response(proc)  # raises MmXError subclass
```

### Modified: `src/image_gen/generator.py` (thin wrapper)

```python
class ImageGenerator:
    def __init__(self, runner=_default_runner, output_dir=None, timeout=60):
        self.runner = runner
        self.output_dir = output_dir or (project_root() / "output" / "images")
        self.output_dir.mkdir(parents=True, exist_ok=True)
        self.timeout = timeout

    def _call_api(self, prompt, aspect_ratio="1:1") -> dict:
        cmd = ["mmx", "image", "generate",
               "--prompt", prompt,
               "--aspect-ratio", aspect_ratio,
               "--output-format", "base64"]
        proc = self.runner(cmd, timeout=self.timeout)
        return _parse_image_response(proc)  # returns {"b64": "..."}
```

`generate_with_fallback()` keeps its SVG placeholder fallback (the API-failure semantics survive the wrapper swap).

### Deleted: Kimi → M3 fallback branch

| Location | Action |
|---|---|
| `src/reviewer/reviewer.py:36` (`_is_kimi_quota_error`) | **Delete** |
| `src/reviewer/reviewer.py:140-156` (fallback logic in `_safe_check`) | **Simplify**: on Kimi failure return `{"pass": True, "issues": [], "reason": f"未审：{reason[:120]}"}`. Remove `_kimi_disabled` flag and `_ask_m3` method. |
| `src/reviewer/reviewer.py:208-210` (log "已切到 M3 fallback") | **Delete** |
| `tests/test_reviewer/test_kimi_client.py` (mock for fallback) | **Audit & simplify** if any test relies on the fallback path |
| `scripts/daily_pipeline.py:7` (docstring mention) | **Edit** to remove "额度耗尽自动切 M3 fallback" |
| `CLAUDE.md` decision table row "Kimi → M3 fallback" | **Edit** to "Kimi 失败仅跳过单次检查，无 M3 兜底" |

### Unchanged

- `src/reviewer/kimi_client.py` — Kimi is a separate product; wrapper stays as-is.
- `src/writer/platforms/*.py` — adapters call `MinimaxClient.complete()` and consume `CompletionResult`; signature preserved.
- `config/prompts/*.yaml` — prompt text unchanged.
- `config/.env` + `config/.env.example` — env var remains fallback truth source.
- `data/incidents.log` — historical entries preserved; new field added (see Incident log section).

---

## Data flow

### Text chat (M3)

```
adapter.render(seed)
    ↓
MinimaxClient().complete(system, user, max_tokens, temperature)
    ↓
self.runner(["mmx", "text", "chat", "--system", ..., "--user", ..., "--json"], timeout=30)
    ↓ stdout JSON: {"text": "...", "usage": {"input_tokens": N, "output_tokens": N}}
_parse_text_response(proc) → CompletionResult(text, input_tokens, output_tokens, model="MiniMax-M3")
```

### Image (image-01)

```
ImageGenerator().generate(prompt, filename, aspect_ratio)
    ↓
self.runner(["mmx", "image", "generate",
             "--prompt", prompt,
             "--aspect-ratio", aspect_ratio,
             "--output-format", "base64"],
            timeout=60)
    ↓ stdout: base64 string
_parse_image_response(proc) → {"b64": "..."}
    ↓
base64.b64decode → write to output_dir/filename
```

---

## Error handling

### Exception hierarchy

```
MmxError(Exception)
├── MmXNotInstalledError    # FileNotFoundError when 'mmx' binary not on PATH
├── MmXTimeoutError         # subprocess.TimeoutExpired after timeout seconds
├── MmXAuthError            # exit code 2 + stderr matches /(auth|unauthorized|401|403)/i
├── MmXParseError           # exit 0 but stdout is not valid JSON / schema mismatch
└── MmXUnexpectedError      # any other non-zero exit code
```

### Classification logic (in `runner.py`)

| Condition | Type |
|---|---|
| `FileNotFoundError` raised | `MmXNotInstalledError` |
| `subprocess.TimeoutExpired` raised | `MmXTimeoutError` |
| `returncode == 0` + valid JSON stdout | success |
| `returncode == 0` + unparseable stdout | `MmXParseError` |
| `returncode != 0` + stderr matches auth pattern | `MmXAuthError` |
| `returncode != 0` + other stderr | `MmXUnexpectedError` |

### Pipeline integration

Existing `src/pipeline.py` step 5 already wraps each platform's `adapter.render()` in `try/except Exception`. All `MmxError` subclasses are `Exception` subclasses → caught automatically → platform status becomes `markdown_failed` → pipeline continues with other platforms.

**New behavior**: `MmXAuthError` and `MmXNotInstalledError` write `action_required: str` to `data/incidents.log` (see next section).

---

## Incident log format

Current shape (per line, JSONL):
```json
{"timestamp": "...", "module": "...", "error": "...", "retries": 0, "final_state": "failed"}
```

**Add** optional field `action_required: Optional[str]`. Old entries without it parse as `None` — backward compatible.

| Exception type | `action_required` value |
|---|---|
| `MmXAuthError` | `run "mmx auth login" or rotate MINIMAX_API_KEY; check ~/.mmx/config.json permissions (chmod 600)` |
| `MmXNotInstalledError` | `npm install -g mmx-cli` |
| Other `MmxError` subclasses | (omit field) |

The `src/app.py` dashboard "diagnostics" tab (already wired per CLAUDE.md) reads `action_required` and surfaces it on the UI.

---

## Security & ops

### Credentials (4 hard constraints)

1. **Env var fallback**: `config/.env` (gitignored) remains truth source for CI / Docker. Subprocess wrapper does **NOT** inject `MINIMAX_API_KEY`; mmx CLI reads `~/.mmx/config.json` first, falls back to env var if file missing.
2. **Local config permissions**: `~/.mmx/config.json` must be `chmod 600`. Setup checklist includes this command.
3. **No auto-login**: spec never calls `mmx auth login --api-key`. User runs it manually on first setup.
4. **Rotation policy**: If `MINIMAX_API_KEY` leaks (already leaked once in conversation history), must rotate BOTH `config/.env` AND `~/.mmx/config.json` — not just one.

### SKILL installation (project-local, not global)

- Command: `npx skills add MiniMax-AI/cli -y` (without `-g`)
- Target: `.claude/skills/MiniMax-AI/cli/`
- Implementer does **NOT** run this — user runs in their own terminal.
- **SKILL content unaudited**: installing accepts unknown behavior shifts on future Claude Code sessions. Rollback: `rm -rf .claude/skills/MiniMax-AI`. Spec document ends with this warning.

### `chmod 600 ~/.mmx/config.json`

Setup checklist item. `ls -l ~/.mmx/config.json` should show `-rw-------`. If `npm install -g mmx-cli` created the file with default permissions, fix immediately.

---

## Testing strategy

### Thin-wrapper + injectable runner

Both `MinimaxClient.__init__` and `ImageGenerator.__init__` accept `runner: Callable = _default_runner`. Tests inject a `MagicMock` or local function that returns a fake `subprocess.CompletedProcess`. Existing `monkeypatch.setattr` patterns in `tests/test_pipeline.py` continue working.

### New test file: `tests/test_minimax_cli/`

```
tests/test_minimax_cli/
├── __init__.py
├── test_runner.py    # 8 tests: timeout, filenotfound, auth detection, parse
├── test_text.py      # 5 tests: success, parse failure, schema mismatch
├── test_image.py     # 4 tests: success, base64 decode failure, missing field
└── test_quota.py     # 3 tests: parse quota output (interface stability for next spec)
```

### Existing test modifications

| Test file | Change |
|---|---|
| `tests/test_writer/test_*.py` | **No change** — they mock `adapter.client.complete` which still works because `MinimaxClient.complete` signature preserved |
| `tests/test_image_gen/test_generator.py` | **Rewrite mock** — replace `patch("src.image_gen.generator.requests.post", ...)` with `patch("src.minimax_cli.runner.subprocess.run", ...)` returning fake `CompletedProcess` with `stdout=b64_string` |
| `tests/test_reviewer/test_kimi_client.py` | **Audit** — if any test mocks the Kimi→M3 fallback path, remove those assertions |
| `tests/test_reviewer/test_reviewer.py` (if exists) | **Audit** — verify tests don't expect `_kimi_disabled` flag or `_ask_m3` method |
| `tests/test_pipeline.py` | **No change** — `monkeypatch.setattr(..., generate_with_fallback, _fake_gen)` still works |

### Integration tests (optional, gated)

Add `@pytest.mark.integration` to a single test that calls real `MinimaxClient()` (default runner) and runs a 5-word M3 query. CI skips via `pytest -m "not integration"`. Local devs run manually.

### Coverage target

`pytest tests/ -q` → 156 (current baseline) + 20 (new minimax_cli) + adjustments from test modifications = **170+ passed, 0 failed**.

---

## Out of scope

| Item | Reason | Deferred to |
|---|---|---|
| Video / speech / music / vision / search / quota new capability integration | Scope creep; new capabilities deserve their own spec | `docs/superpowers/specs/2026-XX-XX-mmx-cli-new-capabilities-design.md` |
| `mmx quota` preflight in `src/pipeline.py` step 0 | Depends on new-capabilities spec | Same |
| Replacing `src/reviewer/kimi_client.py` | Kimi is independent of M3 path | Never (different product) |
| `mmx auth login` auto-call | Dual-key risk | Never (always manual) |
| `mmx update` automation | Uncontrolled upgrade | Never (always manual) |
| Region auto-detection | Current `~/.mmx/config.json` URL is correct | Never |
| Deleting `config/.env` | Env remains CI fallback | Never |
| Migrating historical `data/incidents.log` | New field is backward-compatible | Never |
| CI integration of mmx CLI | CI has no interactive login; env fallback is sufficient | Never |
| Multi-account matrix | CLAUDE.md explicitly single-account | Never |

---

## Open questions (to verify in plan Task 1)

### Q1: mmx CLI exit code semantics

- **Hypothesis**: 0 success / 124 timeout / 2 auth / other generic
- **Verify**: Run `mmx text chat` with `--invalid-flag`, no system prompt, malformed JSON request
- **Plan Task 1 step 1**: User runs these probes, pastes output to implementer

### Q2: stdout JSON schema

- **Hypothesis**: `{"text": "...", "usage": {"input_tokens": N, "output_tokens": N}}`
- **Verify**: Real `mmx text chat --json` run
- **Plan Task 1 step 2**: Implementer adapts parser to actual schema

### Q3: `mmx image generate` output format

- **Hypothesis**: `--output-format base64` writes base64 string to stdout (matches current `image-01` API)
- **Verify**: `mmx image generate --prompt "cat" --aspect-ratio 1:1 --output-format base64`
- **Plan Task 1 step 3**: Implementer confirms decoder works

### Q4: `mmx` binary PATH resolution

- **Hypothesis**: `subprocess.run(["mmx", ...])` uses `$PATH`; `npm install -g` puts it at `/usr/local/bin/mmx` (macOS) or `~/.npm-global/bin/mmx`
- **Verify**: `which mmx` shows executable path; if not on PATH → `MmXNotInstalledError`
- **Plan Task 1 step 4**: Implementer confirms `shutil.which("mmx")` returns non-None on user's machine

### Q5: Timeout boundaries

- **Hypothesis**: 30s is enough for chat; 60s for image generation
- **Verify**: Real long-prompt + high max_tokens runs
- **Plan Task 1 step 5**: User reports actual elapsed times; adjust if needed

---

## Migration checklist (user runs these once)

1. `chmod 600 ~/.mmx/config.json`
2. `mmx auth status` — confirm "Authenticated: yes"
3. `mmx quota` — confirm non-zero generic quota
4. Optional: `npx skills add MiniMax-AI/cli -y` (project-local, no `-g`)
5. Optional: rotate `MINIMAX_API_KEY` in both `config/.env` and `~/.mmx/config.json` if prior leak suspected

---

## Success criteria

- All 5 platform adapters (`wechat`, `xiaohongshu`, `toutiao`, `zhihu`, `douyin`) render correctly via mmx CLI subprocess
- 170+ tests passing, 0 failing
- Kimi→M3 fallback branch completely removed from `src/reviewer/reviewer.py`
- `data/incidents.log` accepts new `action_required` field with backward compatibility
- CLAUDE.md decision table updated with 4 new rows
- `scripts/daily_pipeline.py --dry-run` returns 5 platforms with no error
- mmx CLI subprocess failure surfaces as `MmXError` subclass, caught by existing `try/except`, platform status `markdown_failed`

---

## Risk register

| Risk | Mitigation |
|---|---|
| mmx CLI exit codes don't match hypothesis (Q1) | Plan Task 1 verifies before any production code; classification is in one helper function, easy to retune |
| stdout JSON schema differs from hypothesis (Q2) | Same: parser isolated in `_parse_text_response`, single function to fix |
| 30s timeout too short for some prompts (Q5) | Both clients accept `timeout` constructor arg; tests can use longer timeouts; prod default stays 30s |
| mmx CLI not on PATH after `npm install -g` (Q4) | `MmXNotInstalledError` raised with `action_required: "npm install -g mmx-cli"` |
| SKILL introduces behavior shifts in future sessions | Documented rollback (`rm -rf .claude/skills/MiniMax-AI`); spec explicit that content is unaudited |
| mmx auth key leaks again via conversation | Same `chmod 600` + rotation checklist; **never** auto-call `mmx auth login` from agent |
