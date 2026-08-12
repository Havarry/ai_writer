# Pipeline Optimizations (9 changes) — Design Spec

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this design task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Optimize the daily pipeline along 9 dimensions the user explicitly selected. Reduce runtime, fix latent bugs, add resilience, add observability.

**Architecture:** 9 surgical changes to existing modules (`src/pipeline.py`, `src/image_gen/`, `src/writer/de_ai_polish.py`, `src/minimax_cli/runner.py`, `src/utils/incident_log.py`, `src/audio_gen/tts.py`). No new modules, no new dependencies. Each change is independently testable.

**Tech Stack:** Python 3 stdlib (concurrent.futures, json, datetime, hashlib), pytest. No new deps.

---

## Context

Current pipeline runtime per daily run (5 platforms, no audio, no vision):
- Curator + search: ~2s
- 5× adapter render: ~5s (M3 sequential)
- de-AI polish (5× M3 rewrite): ~5-10s (sequential, often fails to fallback)
- Kimi review: ~10-30s (parallel 4-way, depends on Kimi speed)
- 13× image generation: ~3.5 min (16s × 13, **serial**)
- Markdown write + SQLite: <1s
- **Total: ~4-6 minutes per run**

Target after optimizations:
- Image parallel (4 workers): ~40s
- de-AI batch: ~2s
- TTS + vision optional additions don't change baseline
- Quota preflight catches exhaustion before wasting 3 minutes on image gen
- Incident log rotation prevents disk fill

---

## The 9 Changes

### #1: Parallel image generation

**Problem**: `src/pipeline.py` image gen loop is serial. 13 images × 16s = 3.5 min.

**Change**: Wrap the image gen loop in `concurrent.futures.ThreadPoolExecutor(max_workers=4)`. Each image is a separate future. Order is preserved by collecting results in input order.

**Risk**: 4 concurrent `mmx image generate` calls may trigger mmx CLI rate limiting. Probe: run 4 concurrent calls and check for 429. If rate-limited, reduce to 2 workers.

**File**: `src/pipeline.py` image gen block (~lines 240-280).

---

### #2: Batch de-AI polish (5 M3 calls → 1)

**Problem**: `src/writer/de_ai_polish.py` calls `MinimaxClient.complete()` once per platform (5 calls). Each call has overhead (subprocess startup ~500ms).

**Change**: Add `polish_all_batched(contents)` that builds 1 big prompt with all 5 bodies concatenated with platform labels, calls M3 once, parses response by labels, returns polished contents.

Fallback: if batched call fails, fall back to per-platform calls (current behavior).

**File**: `src/writer/de_ai_polish.py`.

---

### #3: Fix pre-existing de_ai_polish flake

**Problem**: `tests/test_writer/test_de_ai_polish.py::test_polish_all_returns_same_dict_and_mutates` fails: asserts `used_fallback is True` but actual is `False`. Body contains "综上所述" (AI-flavor blacklisted word) so polish SHOULD fall back to blacklisting.

**Root cause investigation needed**: read `src/writer/de_ai_polish.py` to determine if:
- The blacklisted word "综上所述" wasn't detected (regex broken)
- Or the test expectation is wrong (used_fallback semantics changed)
- Or M3 rewrite succeeded so used_fallback is False (correct behavior, test wrong)

**Fix**: depends on root cause. Likely fix: either tighten the blacklist regex or update the test expectation. Decision: investigate first, fix second.

**Files**: `src/writer/de_ai_polish.py` + `tests/test_writer/test_de_ai_polish.py`.

---

### #4: Image generation cache (opt-in)

**Problem**: Same seed + prompt + aspect_ratio regenerates identical images on retry.

**Change**: Add `data/image_cache/` directory keyed by `sha256(prompt + aspect_ratio)[:16].jpg`. ImageGenerator checks cache before calling mmx; writes to cache on success. Add `MINIMAX_IMAGE_CACHE=0|1` env var (default `0` for safety; opt-in via `--use-image-cache` CLI flag).

**Risk**: mmx image-01 doesn't accept `--seed` flag (verified). Cache is best-effort; if mmx CLI version changes and outputs differ, cached images may be stale. Add `MINIMAX_IMAGE_CACHE_MAX_AGE_DAYS` env var (default 7) to expire cache.

**Files**: `src/image_gen/generator.py`, `scripts/daily_pipeline.py`, `config/.env.example`.

---

### #5: mmx error retry with exponential backoff

**Problem**: `MmXTimeoutError` immediately fails the platform. Single retry with 2s delay could recover ~50% of timeouts (network blips).

**Change**: Add `retry_mmx(callable, max_retries=2, initial_delay=2.0)` helper. Retry only on `MmXTimeoutError` (not auth/parse — those don't recover). Use exponential backoff: 2s → 4s.

**File**: `src/minimax_cli/runner.py`.

---

### #6: mmx quota preflight + soft warning

**Problem**: Pipeline has no visibility into quota exhaustion until the run fails. 3 minutes of image gen wasted if quota is gone.

**Change**: Add `quota_preflight(min_threshold_pct=20)` function that calls `mmx quota`, parses output, returns `(ok: bool, remaining_pct: int)`. Pipeline step 0 calls it and:
- If `remaining_pct < 20`: log incident with `action_required="quota low: X% remaining, refill at MiniMax console"`, continue (soft warn — user can still run if they want)
- If parse fails or CLI unavailable: silently skip (don't block pipeline)

**Files**: `src/minimax_cli/quota.py` (existing parser), `src/pipeline.py` step 0, new test.

---

### #7: Incident log rotation

**Problem**: `data/incidents.log` JSONL grows unbounded. 1 year = hundreds of MB.

**Change**: `log_incident()` checks file size; if > 10 MB, rotates to `data/incidents/{YYYY-MM-DD}.log.gz`. Keep latest 30 days uncompressed + older compressed.

**File**: `src/utils/incident_log.py`.

---

### #8: TTS default voice → Chinese

**Problem**: `src/audio_gen/tts.py` defaults to `English_expressive_narrator` even for Chinese body text. Results in accented TTS.

**Change**: Change hardcoded default from `"English_expressive_narrator"` to `"Chinese_expressive_narrator"`. The env var `MINIMAX_VOICE_DEFAULT` still overrides.

**File**: `src/audio_gen/tts.py` line 24.

---

### #9: Vision heuristic upgrade — M3-as-judge

**Problem**: `_vision_heuristic_match` only checks 8 color words. Misses non-color mismatches (e.g., "苹果" vs "梨").

**Change**: Replace heuristic with M3-as-judge. Call `mmx text chat` once per image: `"Given image prompt: '{prompt}' and vision description: '{description}', do they match? Reply with exactly 'yes' or 'no'."`. Parse response.

**Trade-off**: Adds 1 M3 call per image (~1-2s). For 13 images with ENABLE_VISION_CHECK=1, adds 13-26s to pipeline. Worth it because current heuristic is broken.

**File**: `src/pipeline.py` vision block.

---

## File Structure

```
MODIFIED:
src/pipeline.py                                 # #1, #6, #9
src/writer/de_ai_polish.py                      # #2, #3
src/image_gen/generator.py                      # #4
src/minimax_cli/runner.py                       # #5
src/utils/incident_log.py                       # #7
src/audio_gen/tts.py                            # #8
scripts/daily_pipeline.py                       # #4 (--use-image-cache flag)
config/.env.example                              # #4, #6 (new env vars)

NEW TESTS:
tests/test_pipeline_image_parallel.py           # 5 tests
tests/test_de_ai_polish_batch.py                # 4 tests
tests/test_de_ai_polish_flake_fix.py            # 1 regression test (or extend existing)
tests/test_image_cache.py                        # 4 tests
tests/test_runner_retry.py                       # 4 tests
tests/test_quota_preflight.py                    # 3 tests
tests/test_incident_rotation.py                  # 3 tests
tests/test_tts_chinese_default.py                # 1 test
tests/test_vision_judge.py                       # 4 tests
```

---

## Out of scope

| Item | Reason |
|---|---|
| Email / Telegram notifications | Add later; for now just log to incidents.log |
| Image quality comparison across runs | Caching covers this |
| Vision judge model selection | M3 default is fine |
| Multi-account quota aggregation | Different feature area |
| Auto-failover to Kimi | Kimi quota-fallback was removed in prior spec |

---

## Open questions

### Q1: Image parallel worker count

Plan says `max_workers=4`. Probe: run `mmx quota` first, see if 4 concurrent image calls trigger rate limiting. If yes, reduce to 2.

### Q2: Quota preflight threshold

20% feels right (2 warnings before total exhaustion). User can override via `MINIMAX_QUOTA_THRESHOLD_PCT`.

### Q3: Image cache invalidation

If user updates `mmx` CLI, cached images may be stale. Default 7-day expiry is conservative. User can flush cache via `rm -rf data/image_cache/`.

### Q4: Vision judge false positives

Even M3 can misjudge. Add `VISION_JUDGE_CONFIDENCE` threshold — only log warning if M3 says "no" AND its reasoning contains strong disagreement words ("not", "different"). Default: log all "no" responses for now (let user filter in dashboard).

---

## Success criteria

- Image gen runtime: 13 images in ≤45s (was ~3.5 min)
- de-AI polish runtime: ≤2s for 5 platforms (was ~5-10s)
- pre-existing de_ai_polish flake passes
- Quota preflight catches exhaustion before 3-min image gen wasted
- Incident log rotates at 10MB
- TTS default voice is Chinese
- Vision uses M3 judge instead of 8-color-word heuristic
- 240+ tests passing (was 212)
- dry-run pipeline returns 5 platforms, no error
