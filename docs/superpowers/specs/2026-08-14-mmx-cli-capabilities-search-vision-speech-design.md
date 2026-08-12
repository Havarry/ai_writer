# mmx CLI New Capabilities — search / vision / speech Integration

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this design task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Wire 3 previously-unused mmx CLI capabilities into the existing pipeline: `search` (replaces hardcoded `today_hot` in curator), `vision` (post-image-gen content sanity check, soft-warning), `speech` (TTS for xiaohongshu + douyin audio companions).

**Architecture:** Three thin wrappers (`src/minimax_cli/{search,vision,speech}.py`) parsing mmx stdout into typed structures, then 3 integration points:
- `src/knowledge_base/curator.py` — new `_get_today_hot_via_search() -> str` helper called before `pick_seed()`
- `src/pipeline.py` step 6 (image gen) — after each successful image gen, call vision with `prompt="Does this image match: {prompt}?"`; on mismatch write incident log entry + image_meta `vision_check="mismatch"`, **never block**
- `src/writer/platforms/{xiaohongshu,douyin}.py` — accept `with_audio: bool = False` constructor param; when True, generate an MP3 alongside the markdown via `src/audio_gen/tts.py` (new module)

**Tech Stack:** Python 3 stdlib (subprocess, json), pytest. No new dependencies.

---

## Context

After the mmx CLI replacement (spec 2026-08-13), 6 mmx CLI capabilities remained unused: video, speech, music, vision, search, quota. Probe A (real CLI calls) verified:

- **search**: 1.72s, returns 5 organic results `{title, link, snippet, date}`. Useful as curator's `today_hot` input (currently hardcoded `"无"` or empty).
- **vision**: 5.21s, returns Chinese description of image. Useful as post-image-gen content check.
- **speech**: 1.07s, returns MP3 (32kHz mono 128kbps). Useful for audio companion to xiaohongshu/douyin.

User decisions:
- search → curator接管 `today_hot` (replace hardcoded input)
- vision mismatch → soft warning only (write incident + image_meta, never block pipeline)
- speech → extend xiaohongshu + douyin adapters with optional `with_audio` flag

---

## Components

### New files

```
src/minimax_cli/search.py                  # parse_search_response(stdout) -> SearchResults
src/minimax_cli/vision.py                  # parse_vision_response(stdout) -> str (description)
src/minimax_cli/speech.py                  # parse_speech_response(stdout) -> SpeechResult
src/audio_gen/__init__.py
src/audio_gen/tts.py                       # TTSGenerator: synthesize(text, out_path, voice=...) -> SpeechResult
tests/test_minimax_cli/test_search.py      # 5 tests
tests/test_minimax_cli/test_vision.py      # 5 tests
tests/test_minimax_cli/test_speech.py      # 5 tests
tests/test_audio_gen/test_tts.py           # 6 tests
tests/test_curator_search.py               # 4 tests for curator integration
tests/test_pipeline_vision.py              # 4 tests for vision soft-warn
tests/test_xhs_audio.py                    # 3 tests for xiaohongshu --with-audio
tests/test_douyin_audio.py                 # 3 tests for douyin --with-audio
```

### Modified files

```
src/knowledge_base/curator.py              # add _get_today_hot_via_search() + integrate
src/pipeline.py                            # step 2: pass today_hot from search; step 6: vision soft-warn
src/writer/platforms/xiaohongshu.py       # __init__(with_audio=False); render() generates audio if True
src/writer/platforms/douyin.py             # same
src/image_gen/generator.py                 # add describe_image(path, prompt) -> str method (vision wrapper)
config/.env.example                        # add MINIMAX_VOICE_DEFAULT + MINIMAX_SEARCH_QUERY_DEFAULT
CLAUDE.md                                  # 3 new rows in decision table
```

### Schema definitions

```python
# src/minimax_cli/search.py
@dataclass
class SearchResult:
    title: str
    link: str
    snippet: str
    date: str  # ISO date string if parseable, else raw

@dataclass
class SearchResults:
    query: str
    results: List[SearchResult]  # max 10 per mmx docs

# src/minimax_cli/vision.py
@dataclass
class VisionResult:
    description: str  # Chinese text
    base_resp_status: int  # 0 = success

# src/minimax_cli/speech.py
@dataclass
class SpeechResult:
    saved_path: Path
    duration_ms: int
    size_bytes: int
    sample_rate: int
```

---

## Data flow

### Search (curator)

```
pipeline.run_pipeline() step 2
  ↓
seed = curator.pick_seed(today_hot=curator._get_today_hot_via_search())
  ↓
_get_today_hot_via_search()
  ↓
proc = runner(["mmx", "search", "query", "--q", QUERY, "--output", "json"], timeout=30)
parse_search_response(proc) → SearchResults
  ↓
top_3 = results.results[:3]
today_hot = "\n".join(f"- {r.title}: {r.snippet[:120]}" for r in top_3)
  ↓
return today_hot
```

Failure modes:
- MmXError (any) → fallback to current hardcoded value `"无"` (don't block pipeline)
- Empty results list → fallback to `"无"`
- mmx quota exhausted (MmXAuthError / MmXUnexpectedError) → log incident, fallback

### Vision (image gen post-check)

```
pipeline.run_pipeline() step 6 (images)
  ↓
for each platform's image:
    result = ImageGenerator().generate(prompt, filename, aspect_ratio)
    if not result.used_fallback and ENABLE_VISION_CHECK env var is truthy:
        description = ImageGenerator().describe_image(result.path, prompt)
        # Heuristic mismatch detection (simple version):
        # - If description is empty → match (skip)
        # - If description mentions "白色" or "黑色" or "灰色" for a prompt that doesn't have those words → mismatch
        # - If description length < 10 chars → match (skip — too short to judge)
        # Otherwise assume match.
        if mismatch:
            log_incident("vision_check", f"image {filename}: {description}", exc=None, final_state="warning")
            image_meta["vision_check"] = "mismatch"
            image_meta["vision_description"] = description
        else:
            image_meta["vision_check"] = "match"
            image_meta["vision_description"] = description
    # else: skip vision check (used fallback or env disabled)
```

Vision is **always best-effort**. Failure (timeout / parse error) → skip silently + log incident `vision_skipped`, never block.

### Speech (xiaohongshu / douyin audio companion)

```
XiaohongshuAdapter(with_audio=True)
  ↓
adapter.render(seed, tone)
  ↓
... existing markdown generation ...
  ↓
if self.with_audio and content.body:
    audio_path = Path("output/{date}/images/{platform}_audio.mp3")
    tts = TTSGenerator()
    speech_result = tts.synthesize(content.body, audio_path)
    content.meta["audio_path"] = str(speech_result.saved_path)
  else:
    content.meta["audio_path"] = None
```

`to_markdown()` for these platforms will append a final line `**音频**：[{audio_path}]({audio_path})` if `meta["audio_path"]` is set.

---

## Error handling

| Failure | Behavior |
|---|---|
| mmx search MmXError (timeout/auth/parse) | Fallback to `"无"`, log incident `search_failed` |
| mmx vision MmXError | Skip check, log incident `vision_skipped` |
| mmx vision quota exhausted | Skip check silently (likely transient) |
| mmx speech MmXError | Skip audio generation, log incident `speech_failed`, set `audio_path=None` |
| TTS text > 10k chars (mmx limit) | Truncate body to 9900 chars + "..." |
| audio file write fails (disk full / permissions) | Skip, log incident, set `audio_path=None` |

All failures use existing `log_incident(module, error, exc=e)` from `src/utils/incident_log.py`. They propagate via the standard pipeline `try/except` so single-platform failures don't cascade.

---

## Security & ops

- Search query goes through `MINIMAX_SEARCH_QUERY_DEFAULT` env var (default: `"今日 古诗词 热点"`). User can override per-run via `scripts/daily_pipeline.py --search-query "..."`.
- Voice selection: `MINIMAX_VOICE_DEFAULT` env var (default: `English_expressive_narrator`). Chinese content uses default voice; for Chinese-specific voices (e.g., `Chinese_expressive_narrator`), set env var.
- Vision check: `ENABLE_VISION_CHECK` env var (default: `0` = disabled). Off by default because vision is 5s per image = 13 images × 5s = 65s extra daily; user opts in.
- Speech quota: TTS uses `speech-2.8-hd` model (default). Cost: estimated ~1 quota per 1000 chars. For daily pipeline with 5 platforms × 1500 char average body = 7500 chars/day = ~7 quota calls/day. Should fit in Token Plan general quota.
- `~/.mmx/config.json` permissions unchanged from prior spec (chmod 600).

---

## Testing strategy

### Unit tests (mocked subprocess)

- `test_search.py`: parse empty results, parse 1 result, parse 5 results, parse malformed JSON, parse with date strings
- `test_vision.py`: parse Chinese description, parse with base_resp error, parse empty description
- `test_speech.py`: parse saved/duration_ms/size_bytes/sample_rate, parse error response, parse with subtitles flag
- `test_tts.py`: subprocess cmd shape, fallback on MmXError, truncate long text, write MP3 file
- `test_curator_search.py`: curator uses search results, curator falls back on MmXError, curator uses hardcoded query default, curator handles empty results
- `test_pipeline_vision.py`: pipeline calls vision when enabled, pipeline skips when disabled, vision mismatch logs incident, vision failure skips silently
- `test_xhs_audio.py` + `test_douyin_audio.py`: with_audio=True generates MP3 + sets meta, with_audio=False skips, to_markdown includes audio link

### Integration tests (gated with `@pytest.mark.integration`)

For local verification:
- `test_real_search.py::test_real_search_returns_results` — actually runs `mmx search query` with a known query
- `test_real_vision.py::test_real_vision_describes_image` — uses one of our generated test images
- `test_real_speech.py::test_real_speech_synthesizes` — synthesizes a short Chinese sentence

CI skips these; local devs run manually.

### Coverage target

Baseline 175 passed → target ~210+ passed (35 new tests, minus any deleted).

---

## Out of scope

| Item | Reason | Deferred to |
|---|---|---|
| **video** (Hailuo-2.3) | 90s per call, quota tight; not daily-pipeline fit | Separate spec |
| **music** (music-3.0) | 108s per call, 6% quota per call | Separate spec |
| **vision hard-fail mode** | User chose soft-warn | Future if reliability demands |
| **speech quota panel preflight** | Already in src/minimax_cli/quota.py (from prior spec) | Future |
| **audio-only platform** (new adapter) | User chose extend xhs/douyin | Future |
| **search result caching** | Each call is 1.72s, no need to cache | Future |
| **multi-voice TTS per platform** | One default voice for now | Future |

---

## Open questions

### Q1: vision mismatch heuristic

Plan above uses keyword-based heuristic (`白色`/`黑色`/`灰色` if prompt doesn't have those words). This is fragile — a prompt about "雪" should match a "白色" image.

**Verification**: Plan Task 1 first step is user running `mmx vision describe` on 5 representative test images (the ones generated by ImageGenerator tests) to see real descriptions and refine the heuristic.

If heuristic proves too noisy: degrade to "vision_check=describe-only" (always record description, never mismatch-warn).

### Q2: audio filename pattern

Currently: `{platform}_audio.mp3`. Could conflict with image filenames `{platform}.png`. Decision: keep `_audio.mp3` suffix.

### Q3: ENABLE_VISION_CHECK default

Plan says default `0` (disabled). User can opt-in via env. This avoids adding 65s to daily pipeline unless explicitly wanted.

If user wants vision enabled by default: flip the default to `1` in Task 4 (image-gen integration).

---

## Migration checklist (user runs once)

1. Set `MINIMAX_SEARCH_QUERY_DEFAULT="今日 古诗词 热点"` in `config/.env` (or accept default)
2. Optionally set `MINIMAX_VOICE_DEFAULT="Chinese_expressive_narrator"` for Chinese TTS
3. Optionally set `ENABLE_VISION_CHECK=1` to turn on vision soft-warn
4. No code changes needed for user; all in code.

---

## Success criteria

- 3 new mmx CLI parsers (`search.py`, `vision.py`, `speech.py`) created with 5 unit tests each
- 1 new `TTSGenerator` in `src/audio_gen/tts.py` with 6 unit tests
- curator uses real search results (no more hardcoded `"无"`)
- vision check logs incidents on mismatch (soft-warn, never block)
- xiaohongshu / douyin adapters support `with_audio=True` to generate MP3 alongside markdown
- 210+ tests passing, 0 failing
- dry-run pipeline still returns 5 platforms, no error
- real CLI smoke test of search + vision + speech all succeed

---

## Risk register

| Risk | Mitigation |
|---|---|
| vision heuristic too noisy → false-positive mismatch incidents | Plan Task 1 first step probes real descriptions; if too noisy, degrade to "describe-only" mode |
| TTS quota drain | TTS is opt-in via `with_audio=True`; only 2 platforms enabled means ~3000 chars/day typical |
| search query drift over time | `MINIMAX_SEARCH_QUERY_DEFAULT` env override + monthly review |
| mmx CLI version bump changes search output schema | Parser is single function; easy to retune |
| ENABLE_VISION_CHECK on by default adds 65s to daily run | Default is OFF; opt-in only |
| Vision timeout (5s+ per image) blocks pipeline on slow network | Wrap in try/except with 30s timeout; failure = skip |
