# search/vision/speech mmx CLI Integration — Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Wire 3 previously-unused mmx CLI capabilities (search, vision, speech) into the existing pipeline via thin parsers + minimal integration points. Soft-warn vision mismatches; opt-in audio for xiaohongshu/douyin.

**Architecture:** Three thin wrappers in `src/minimax_cli/{search,vision,speech}.py` parse mmx stdout. One new module `src/audio_gen/tts.py` for TTS. Three integration points: curator (search), pipeline step 6 (vision soft-warn), xiaohongshu+douyin adapter (`with_audio` flag).

**Tech Stack:** Python 3 stdlib, pytest. No new deps.

---

## File Structure

```
NEW:
src/minimax_cli/search.py                   # parse_search_response
src/minimax_cli/vision.py                   # parse_vision_response
src/minimax_cli/speech.py                   # parse_speech_response
src/audio_gen/__init__.py                   # empty
src/audio_gen/tts.py                        # TTSGenerator.synthesize(text, out_path) -> SpeechResult
tests/test_minimax_cli/test_search.py       # 5 tests
tests/test_minimax_cli/test_vision.py       # 5 tests
tests/test_minimax_cli/test_speech.py       # 5 tests
tests/test_audio_gen/__init__.py
tests/test_audio_gen/test_tts.py            # 6 tests
tests/test_curator_search.py                # 4 tests
tests/test_pipeline_vision.py               # 4 tests
tests/test_writer/test_xhs_audio.py         # 3 tests
tests/test_writer/test_douyin_audio.py      # 3 tests

MODIFIED:
src/knowledge_base/curator.py               # _get_today_hot_via_search()
src/pipeline.py                             # step 2 + step 6
src/image_gen/generator.py                  # describe_image(path, prompt) -> str
src/writer/platforms/xiaohongshu.py         # with_audio
src/writer/platforms/douyin.py              # with_audio
config/.env.example                         # 3 new env vars
CLAUDE.md                                   # 3 new decision rows
```

---

## Global Constraints

- Working dir: `/Users/wz/Documents/iFun/github/ai_writer`
- Run tests: `.venv/bin/python -m pytest ...`
- Branch: main (linear commits, no merge)
- Run mmx probes: user runs in their own terminal; agent does NOT call `mmx ...` directly during implementation
- Tests use mocked subprocess; **never** real mmx CLI during `pytest tests/`
- Test count baseline: 175 passed / 0 failed. Target: 210+ passed / 0 failed

---

### Task 1: Real CLI probe — capture search / vision / speech actual outputs

**Files:** Read only.

**Step 1: User runs probes**

User runs these 3 probes and pastes output to implementer:

```bash
# Probe 1: search — get real result format
mmx search query --q "古诗词 今日" --output json 2>&1 | head -50

# Probe 2: vision — generate image with mmx, then describe it
mkdir -p /tmp/mmx_probe2
mmx image generate --prompt "a red apple on a wooden table" --aspect-ratio 1:1 --out /tmp/mmx_probe2/apple.jpg 2>&1 | head -5
mmx vision describe --image /tmp/mmx_probe2/apple.jpg --prompt "用中文描述这张图" --output json 2>&1 | head -20

# Probe 3: speech — confirm metadata fields
mmx speech synthesize --text "测试一下中文 TTS" --out /tmp/mmx_probe2/test.mp3 2>&1 | head -10
```

**Step 2: Implementer records findings** (no commit; just mental note)

Confirm:
- Search: results have `{title, link, snippet, date}` keys; date format YYYY-MM-DD or full ISO
- Vision: returns `{content: "...", base_resp: {...}}`; content is the Chinese description
- Speech: returns `{saved, duration_ms, size_bytes, sample_rate}`

If any field differs, update parser implementations in Tasks 2-4 accordingly (don't blindly use the schema above).

---

### Task 2: `src/minimax_cli/search.py` + parser

**Files:**
- Create: `src/minimax_cli/search.py`
- Test: `tests/test_minimax_cli/test_search.py`

**Step 1: Write failing tests**

Create `/Users/wz/Documents/iFun/github/ai_writer/tests/test_minimax_cli/test_search.py`:

```python
"""Tests for mmx search query response parser."""
import json
from unittest.mock import MagicMock
import subprocess
import pytest
from src.minimax_cli.search import _parse_search_response, SearchResult, SearchResults
from src.minimax_cli.errors import MmXParseError


def _fake_proc(stdout, returncode=0):
    p = MagicMock(spec=subprocess.CompletedProcess)
    p.returncode = returncode
    p.stdout = stdout
    p.stderr = ""
    return p


def test_parse_search_returns_dataclass():
    """Real mmx 1.0.19 --output json: {organic: [{title, link, snippet, date}]}"""
    payload = json.dumps({
        "organic": [
            {"title": "李白诗", "link": "https://example.com/a", "snippet": "李白写了...abc", "date": "2026-08-12"},
            {"title": "杜甫诗", "link": "https://example.com/b", "snippet": "杜甫写了...def", "date": "2026-08-11"},
        ]
    })
    result = _parse_search_response(_fake_proc(payload), query="测试")
    assert isinstance(result, SearchResults)
    assert result.query == "测试"
    assert len(result.results) == 2
    assert result.results[0].title == "李白诗"
    assert result.results[1].snippet == "杜甫写了...def"


def test_parse_search_empty_organic_returns_empty_list():
    payload = json.dumps({"organic": []})
    result = _parse_search_response(_fake_proc(payload), query="x")
    assert result.results == []


def test_parse_search_missing_organic_field_returns_empty():
    payload = json.dumps({})
    result = _parse_search_response(_fake_proc(payload), query="x")
    assert result.results == []


def test_parse_search_invalid_json_raises_parse_error():
    with pytest.raises(MmXParseError):
        _parse_search_response(_fake_proc("not json"), query="x")


def test_parse_search_empty_stdout_raises_parse_error():
    with pytest.raises(MmXParseError):
        _parse_search_response(_fake_proc(""), query="x")
```

**Step 2: Run tests, expect FAIL** (ModuleNotFoundError)

Run: `.venv/bin/python -m pytest tests/test_minimax_cli/test_search.py -v`

**Step 3: Implement search.py**

Write `/Users/wz/Documents/iFun/github/ai_writer/src/minimax_cli/search.py`:

```python
"""Parse mmx search query stdout into SearchResults.

Real mmx 1.0.19 schema (--output json):
{
    "organic": [
        {"title": "...", "link": "...", "snippet": "...", "date": "YYYY-MM-DD"}
    ]
}
"""
import json
from dataclasses import dataclass
from typing import List
from src.minimax_cli.errors import MmXParseError


@dataclass
class SearchResult:
    title: str
    link: str
    snippet: str
    date: str


@dataclass
class SearchResults:
    query: str
    results: List[SearchResult]


def _parse_search_response(proc, query: str = "") -> SearchResults:
    raw = (proc.stdout or "").strip()
    if not raw:
        raise MmXParseError(raw="<empty stdout>", reason="empty response")
    try:
        data = json.loads(raw)
    except json.JSONDecodeError as e:
        raise MmXParseError(raw=raw, reason=f"invalid json: {e}") from e
    if not isinstance(data, dict):
        raise MmXParseError(raw=raw, reason="top-level not an object")
    organic = data.get("organic", []) or []
    results = []
    for item in organic:
        if not isinstance(item, dict):
            continue
        results.append(SearchResult(
            title=str(item.get("title", "")),
            link=str(item.get("link", "")),
            snippet=str(item.get("snippet", "")),
            date=str(item.get("date", "")),
        ))
    return SearchResults(query=query, results=results)
```

**Step 4: Run tests, expect 5 passed**

Run: `.venv/bin/python -m pytest tests/test_minimax_cli/test_search.py -v`

**Step 5: Commit**

```bash
git add src/minimax_cli/search.py tests/test_minimax_cli/test_search.py
git commit -m "feat(minimax_cli): search query response parser"
```

---

### Task 3: `src/minimax_cli/vision.py` + parser

**Files:**
- Create: `src/minimax_cli/vision.py`
- Test: `tests/test_minimax_cli/test_vision.py`

**Step 1: Write failing tests**

Create `/Users/wz/Documents/iFun/github/ai_writer/tests/test_minimax_cli/test_vision.py`:

```python
"""Tests for mmx vision describe response parser."""
import json
from unittest.mock import MagicMock
import subprocess
import pytest
from src.minimax_cli.vision import _parse_vision_response, VisionResult
from src.minimax_cli.errors import MmXParseError


def _fake_proc(stdout, returncode=0):
    p = MagicMock(spec=subprocess.CompletedProcess)
    p.returncode = returncode
    p.stdout = stdout
    p.stderr = ""
    return p


def test_parse_vision_returns_chinese_description():
    payload = json.dumps({
        "content": "这是一只红色的苹果在木桌上。",
        "base_resp": {"status_code": 0, "status_msg": "success"},
    })
    result = _parse_vision_response(_fake_proc(payload))
    assert isinstance(result, VisionResult)
    assert result.description == "这是一只红色的苹果在木桌上。"
    assert result.base_resp_status == 0


def test_parse_vision_returns_default_on_error():
    payload = json.dumps({
        "content": "",
        "base_resp": {"status_code": 1, "status_msg": "fail"},
    })
    result = _parse_vision_response(_fake_proc(payload))
    assert result.description == ""
    assert result.base_resp_status == 1


def test_parse_vision_missing_content_field_raises():
    payload = json.dumps({"base_resp": {"status_code": 0}})
    with pytest.raises(MmXParseError):
        _parse_vision_response(_fake_proc(payload))


def test_parse_vision_invalid_json_raises():
    with pytest.raises(MmXParseError):
        _parse_vision_response(_fake_proc("garbage"))


def test_parse_vision_empty_stdout_raises():
    with pytest.raises(MmXParseError):
        _parse_vision_response(_fake_proc(""))
```

**Step 2: Run tests, expect FAIL**

Run: `.venv/bin/python -m pytest tests/test_minimax_cli/test_vision.py -v`

**Step 3: Implement vision.py**

Write `/Users/wz/Documents/iFun/github/ai_writer/src/minimax_cli/vision.py`:

```python
"""Parse mmx vision describe stdout into VisionResult.

Real mmx 1.0.19 schema (--output json):
{
    "content": "Chinese description...",
    "base_resp": {"status_code": 0, "status_msg": "success"}
}
"""
import json
from dataclasses import dataclass
from src.minimax_cli.errors import MmXParseError


@dataclass
class VisionResult:
    description: str
    base_resp_status: int


def _parse_vision_response(proc) -> VisionResult:
    raw = (proc.stdout or "").strip()
    if not raw:
        raise MmXParseError(raw="<empty stdout>", reason="empty response")
    try:
        data = json.loads(raw)
    except json.JSONDecodeError as e:
        raise MmXParseError(raw=raw, reason=f"invalid json: {e}") from e
    if not isinstance(data, dict):
        raise MmXParseError(raw=raw, reason="top-level not an object")
    if "content" not in data:
        raise MmXParseError(raw=raw, reason="missing 'content' field")
    description = str(data.get("content", ""))
    base_resp = data.get("base_resp", {}) or {}
    return VisionResult(
        description=description,
        base_resp_status=int(base_resp.get("status_code", 0)),
    )
```

**Step 4: Run tests, expect 5 passed**

Run: `.venv/bin/python -m pytest tests/test_minimax_cli/test_vision.py -v`

**Step 5: Commit**

```bash
git add src/minimax_cli/vision.py tests/test_minimax_cli/test_vision.py
git commit -m "feat(minimax_cli): vision describe response parser"
```

---

### Task 4: `src/minimax_cli/speech.py` + parser

**Files:**
- Create: `src/minimax_cli/speech.py`
- Test: `tests/test_minimax_cli/test_speech.py`

**Step 1: Write failing tests**

Create `/Users/wz/Documents/iFun/github/ai_writer/tests/test_minimax_cli/test_speech.py`:

```python
"""Tests for mmx speech synthesize response parser."""
import json
from unittest.mock import MagicMock
import subprocess
import pytest
from src.minimax_cli.speech import _parse_speech_response, SpeechResult
from src.minimax_cli.errors import MmXParseError


def _fake_proc(stdout, returncode=0):
    p = MagicMock(spec=subprocess.CompletedProcess)
    p.returncode = returncode
    p.stdout = stdout
    p.stderr = ""
    return p


def test_parse_speech_returns_full_metadata():
    payload = json.dumps({
        "saved": "/tmp/audio.mp3",
        "duration_ms": 3240,
        "size_bytes": 53556,
        "sample_rate": 32000,
    })
    result = _parse_speech_response(_fake_proc(payload))
    assert isinstance(result, SpeechResult)
    assert result.saved_path == "/tmp/audio.mp3"
    assert result.duration_ms == 3240
    assert result.size_bytes == 53556
    assert result.sample_rate == 32000


def test_parse_speech_minimal_metadata():
    payload = json.dumps({"saved": "/tmp/audio.mp3"})
    result = _parse_speech_response(_fake_proc(payload))
    assert result.duration_ms == 0
    assert result.size_bytes == 0
    assert result.sample_rate == 0


def test_parse_speech_missing_saved_field_raises():
    with pytest.raises(MmXParseError):
        _parse_speech_response(_fake_proc(json.dumps({"duration_ms": 100})))


def test_parse_speech_invalid_json_raises():
    with pytest.raises(MmXParseError):
        _parse_speech_response(_fake_proc("not json"))


def test_parse_speech_empty_stdout_raises():
    with pytest.raises(MmXParseError):
        _parse_speech_response(_fake_proc(""))
```

**Step 2: Run tests, expect FAIL**

Run: `.venv/bin/python -m pytest tests/test_minimax_cli/test_speech.py -v`

**Step 3: Implement speech.py**

Write `/Users/wz/Documents/iFun/github/ai_writer/src/minimax_cli/speech.py`:

```python
"""Parse mmx speech synthesize stdout into SpeechResult.

Real mmx 1.0.19 schema (--output json):
{
    "saved": "/path/to/file.mp3",
    "duration_ms": 3240,
    "size_bytes": 53556,
    "sample_rate": 32000
}
"""
import json
from dataclasses import dataclass
from src.minimax_cli.errors import MmXParseError


@dataclass
class SpeechResult:
    saved_path: str
    duration_ms: int
    size_bytes: int
    sample_rate: int


def _parse_speech_response(proc) -> SpeechResult:
    raw = (proc.stdout or "").strip()
    if not raw:
        raise MmXParseError(raw="<empty stdout>", reason="empty response")
    try:
        data = json.loads(raw)
    except json.JSONDecodeError as e:
        raise MmXParseError(raw=raw, reason=f"invalid json: {e}") from e
    if not isinstance(data, dict):
        raise MmXParseError(raw=raw, reason="top-level not an object")
    if "saved" not in data:
        raise MmXParseError(raw=raw, reason="missing 'saved' field")
    return SpeechResult(
        saved_path=str(data.get("saved", "")),
        duration_ms=int(data.get("duration_ms", 0)),
        size_bytes=int(data.get("size_bytes", 0)),
        sample_rate=int(data.get("sample_rate", 0)),
    )
```

**Step 4: Run tests, expect 5 passed**

Run: `.venv/bin/python -m pytest tests/test_minimax_cli/test_speech.py -v`

**Step 5: Commit**

```bash
git add src/minimax_cli/speech.py tests/test_minimax_cli/test_speech.py
git commit -m "feat(minimax_cli): speech synthesize response parser"
```

---

### Task 5: `src/audio_gen/tts.py` — TTS subprocess wrapper

**Files:**
- Create: `src/audio_gen/__init__.py`
- Create: `src/audio_gen/tts.py`
- Test: `tests/test_audio_gen/__init__.py`
- Test: `tests/test_audio_gen/test_tts.py`

**Step 1: Write failing tests**

Create `/Users/wz/Documents/iFun/github/ai_writer/tests/test_audio_gen/__init__.py`:

```python
"""Tests for audio generation (TTS via mmx CLI subprocess)."""
```

Create `/Users/wz/Documents/iFun/github/ai_writer/tests/test_audio_gen/test_tts.py`:

```python
"""Tests for TTSGenerator wrapper."""
import json
import subprocess
from pathlib import Path
from unittest.mock import patch, MagicMock
import pytest
from src.audio_gen.tts import TTSGenerator, SpeechResult
from src.minimax_cli.errors import MmxError


@pytest.fixture
def tts(tmp_path):
    return TTSGenerator(output_dir=tmp_path)


def _completed(stdout="", returncode=0, stderr=""):
    p = MagicMock(spec=subprocess.CompletedProcess)
    p.returncode = returncode
    p.stdout = stdout
    p.stderr = stderr
    return p


def _fake_mmx_writer(fake_bytes=b"FAKE_MP3"):
    """Returns fake_run that mimics mmx: writes fake_bytes to --out path."""
    def fake_run(cmd, **kwargs):
        out_idx = cmd.index("--out")
        out_path = Path(cmd[out_idx + 1])
        out_path.parent.mkdir(parents=True, exist_ok=True)
        out_path.write_bytes(fake_bytes)
        saved = str(out_path)
        return _completed(stdout=json.dumps({
            "saved": saved,
            "duration_ms": 1000,
            "size_bytes": len(fake_bytes),
            "sample_rate": 32000,
        }))
    return fake_run


# ---- happy path ----

def test_synthesize_writes_mp3_and_returns_metadata(tts):
    with patch("src.minimax_cli.runner.subprocess.run", side_effect=_fake_mmx_writer()):
        result = tts.synthesize("hello", filename="hello.mp3")
    assert isinstance(result, SpeechResult)
    assert result.saved_path.endswith("hello.mp3")
    assert Path(result.saved_path).exists()
    assert Path(result.saved_path).stat().st_size > 0


def test_synthesize_uses_mmx_speech_synthesize_cmd(tts):
    captured = {}
    def fake_run(cmd, **kwargs):
        captured["cmd"] = cmd
        out_idx = cmd.index("--out")
        Path(cmd[out_idx + 1]).write_bytes(b"x")
        return _completed(stdout=json.dumps({"saved": cmd[out_idx + 1]}))

    with patch("src.minimax_cli.runner.subprocess.run", side_effect=fake_run):
        tts.synthesize("hi", filename="x.mp3", voice="Chinese_expressive_narrator")

    cmd = captured["cmd"]
    assert cmd[0:3] == ["mmx", "speech", "synthesize"]
    assert "--text" in cmd
    assert "--voice" in cmd
    assert "--out" in cmd


# ---- error / edge cases ----

def test_synthesize_truncates_text_over_9900_chars(tts):
    long_text = "a" * 12000
    captured = {}
    def fake_run(cmd, **kwargs):
        captured["cmd"] = cmd
        out_idx = cmd.index("--out")
        Path(cmd[out_idx + 1]).write_bytes(b"x")
        return _completed(stdout=json.dumps({"saved": cmd[out_idx + 1]}))

    with patch("src.minimax_cli.runner.subprocess.run", side_effect=fake_run):
        tts.synthesize(long_text, filename="long.mp3")

    text_idx = captured["cmd"].index("--text")
    sent_text = captured["cmd"][text_idx + 1]
    assert len(sent_text) <= 10000  # 9900 + "..."
    assert sent_text.endswith("...")


def test_synthesize_raises_mmx_error_on_subprocess_failure(tts):
    def fake_run(cmd, **kwargs):
        raise MmxError("mmx CLI auth failure: 401")
    with patch("src.minimax_cli.runner.subprocess.run", side_effect=fake_run):
        with pytest.raises(MmxError):
            tts.synthesize("hi", filename="hi.mp3")


def test_synthesize_default_voice_used_when_not_specified(tts):
    captured = {}
    def fake_run(cmd, **kwargs):
        captured["cmd"] = cmd
        out_idx = cmd.index("--out")
        Path(cmd[out_idx + 1]).write_bytes(b"x")
        return _completed(stdout=json.dumps({"saved": cmd[out_idx + 1]}))

    with patch("src.minimax_cli.runner.subprocess.run", side_effect=fake_run):
        tts.synthesize("hi", filename="hi.mp3")

    voice_idx = captured["cmd"].index("--voice")
    assert captured["cmd"][voice_idx + 1] == "English_expressive_narrator"


def test_synthesize_output_path_inside_output_dir(tts):
    """filename 含 ../ 必须被剥到 basename。"""
    with patch("src.minimax_cli.runner.subprocess.run", side_effect=_fake_mmx_writer()):
        result = tts.synthesize("x", filename="../../etc/passwd.mp3")
    assert Path(result.saved_path).parent == tts.output_dir
```

**Step 2: Run tests, expect FAIL**

Run: `.venv/bin/python -m pytest tests/test_audio_gen/test_tts.py -v`

**Step 3: Implement TTS**

Create `/Users/wz/Documents/iFun/github/ai_writer/src/audio_gen/__init__.py`:

```python
"""Audio generation (TTS via mmx CLI subprocess)."""
```

Create `/Users/wz/Documents/iFun/github/ai_writer/src/audio_gen/tts.py`:

```python
"""TTSGenerator: mmx speech synthesize subprocess wrapper.

Public API: TTSGenerator(output_dir=...).synthesize(text, filename, voice=None) -> SpeechResult.
Raises MmxError on subprocess failure (caller's try/except handles platform-level fallback).
"""
import json
from pathlib import Path
from typing import Callable, Optional
from src.minimax_cli.runner import _default_runner, classify_proc
from src.minimax_cli.speech import _parse_speech_response, SpeechResult


# mmx CLI limit per docs is 10k chars; truncate with safety margin
MAX_TTS_CHARS = 9900


class TTSGenerator:
    def __init__(
        self,
        runner: Callable = _default_runner,
        output_dir: Optional[Path] = None,
        timeout: int = 60,
        default_voice: str = "English_expressive_narrator",
    ):
        from src.utils.config import project_root
        self.runner = runner
        self.output_dir = output_dir or (project_root() / "output" / "audio")
        self.output_dir.mkdir(parents=True, exist_ok=True)
        self.timeout = timeout
        self.default_voice = default_voice

    def synthesize(
        self,
        text: str,
        filename: str,
        voice: Optional[str] = None,
    ) -> SpeechResult:
        """Synthesize text to MP3 via mmx speech synthesize. Returns SpeechResult.

        Truncates text > 9900 chars to fit mmx CLI's 10k limit.
        """
        if len(text) > MAX_TTS_CHARS:
            text = text[:MAX_TTS_CHARS] + "..."
        safe_name = Path(filename).name
        out_path = self.output_dir / safe_name
        cmd = [
            "mmx", "speech", "synthesize",
            "--text", text,
            "--voice", voice or self.default_voice,
            "--out", str(out_path),
        ]
        proc = self.runner(cmd, timeout=self.timeout)
        classify_proc(proc, cmd=cmd)
        result = _parse_speech_response(proc)
        # mmx returns "saved" as the path it wrote to; verify it matches
        if not out_path.exists() or out_path.stat().st_size == 0:
            raise RuntimeError(f"TTS output not found at {out_path}")
        return result
```

**Step 4: Run tests, expect 6 passed**

Run: `.venv/bin/python -m pytest tests/test_audio_gen/test_tts.py -v`

**Step 5: Commit**

```bash
git add src/audio_gen/__init__.py src/audio_gen/tts.py tests/test_audio_gen/__init__.py tests/test_audio_gen/test_tts.py
git commit -m "feat(audio_gen): TTSGenerator wrapper around mmx speech synthesize"
```

---

### Task 6: Curator integration — search replaces hardcoded `today_hot`

**Files:**
- Modify: `src/knowledge_base/curator.py` (add `_get_today_hot_via_search()` method, integrate into `pick_seed()`)
- Test: `tests/test_curator_search.py`

**Step 1: Read `src/knowledge_base/curator.py` to find `pick_seed` and `today_hot` usage**

Run: `grep -n "today_hot\|def pick_seed\|def __init__" src/knowledge_base/curator.py`

Note the exact lines.

**Step 2: Write failing tests**

Create `/Users/wz/Documents/iFun/github/ai_writer/tests/test_curator_search.py`:

```python
"""Tests for curator integration with mmx search."""
import json
import subprocess
from unittest.mock import patch, MagicMock
import pytest
from src.knowledge_base.curator import Curator
from src.minimax_cli.errors import MmxError


def _completed(stdout="", returncode=0, stderr=""):
    p = MagicMock(spec=subprocess.CompletedProcess)
    p.returncode = returncode
    p.stdout = stdout
    p.stderr = stderr
    return p


def _fake_mmx_search_ok(organic_count=3):
    results = [
        {"title": f"标题{i}", "link": f"https://example.com/{i}", "snippet": f"片段{i}内容", "date": "2026-08-12"}
        for i in range(organic_count)
    ]
    def fake_run(cmd, **kwargs):
        return _completed(stdout=json.dumps({"organic": results}))
    return fake_run


# ---- curator._get_today_hot_via_search ----

def test_get_today_hot_returns_top3_concatenated():
    with patch("src.minimax_cli.runner.subprocess.run", side_effect=_fake_mmx_search_ok(3)):
        today_hot = Curator._get_today_hot_via_search(query="test")
    assert "标题0" in today_hot
    assert "片段1内容" in today_hot
    assert today_hot.count("\n") >= 2  # at least 3 lines


def test_get_today_hot_falls_back_on_mmx_error():
    def fake_run(cmd, **kwargs):
        raise MmxError("mmx CLI timed out")
    with patch("src.minimax_cli.runner.subprocess.run", side_effect=fake_run):
        today_hot = Curator._get_today_hot_via_search(query="test")
    assert today_hot == "无"


def test_get_today_hot_falls_back_on_empty_results():
    def fake_run(cmd, **kwargs):
        return _completed(stdout=json.dumps({"organic": []}))
    with patch("src.minimax_cli.runner.subprocess.run", side_effect=fake_run):
        today_hot = Curator._get_today_hot_via_search(query="test")
    assert today_hot == "无"


def test_get_today_hot_uses_default_query_when_unspecified():
    captured = {}
    def fake_run(cmd, **kwargs):
        captured["cmd"] = cmd
        return _completed(stdout=json.dumps({"organic": []}))
    with patch("src.minimax_cli.runner.subprocess.run", side_effect=fake_run):
        Curator._get_today_hot_via_search()
    q_idx = captured["cmd"].index("--q")
    assert captured["cmd"][q_idx + 1]  # some default query string
```

**Step 3: Run tests, expect FAIL** (method doesn't exist yet)

Run: `.venv/bin/python -m pytest tests/test_curator_search.py -v`

**Step 4: Add `_get_today_hot_via_search` to Curator class**

Edit `/Users/wz/Documents/iFun/github/ai_writer/src/knowledge_base/curator.py`. Find the Curator class and add a static method. Add these imports at the top:

```python
import os
from src.minimax_cli.runner import _default_runner, classify_proc
from src.minimax_cli.search import _parse_search_response
from src.utils.incident_log import log_incident
```

(Remove existing imports that conflict; check current file for `from src.minimax_cli.runner import` etc.)

Add a static method to the Curator class (find a good location, e.g., after existing helper methods):

```python
    @staticmethod
    def _get_today_hot_via_search(
        query: Optional[str] = None,
        runner=_default_runner,
        timeout: int = 30,
    ) -> str:
        """Fetch today's hot topics via mmx search; concatenate top-3 snippets as today_hot input.

        Falls back to "无" on any error (logged to incidents.log) so pipeline never blocks.
        """
        if query is None:
            query = os.environ.get("MINIMAX_SEARCH_QUERY_DEFAULT", "今日 古诗词 热点")
        try:
            cmd = [
                "mmx", "search", "query",
                "--q", query,
                "--output", "json",
            ]
            proc = runner(cmd, timeout=timeout)
            classify_proc(proc, cmd=cmd)
            results = _parse_search_response(proc, query=query)
        except Exception as e:
            log_incident("search_today_hot", f"{type(e).__name__}: {e}", final_state="failed", exc=e)
            return "无"
        if not results.results:
            return "无"
        top3 = results.results[:3]
        return "\n".join(
            f"- {r.title}: {r.snippet[:120]}" for r in top3 if r.title or r.snippet
        )
```

Also add `from typing import Optional` to top imports if not present.

**Step 5: Run tests, expect 4 passed**

Run: `.venv/bin/python -m pytest tests/test_curator_search.py -v`

**Step 6: Run full test suite**

Run: `.venv/bin/python -m pytest tests/ -q`
Expected: still green

**Step 7: Commit**

```bash
git add src/knowledge_base/curator.py tests/test_curator_search.py
git commit -m "feat(curator): integrate mmx search as today_hot source"
```

---

### Task 7: Pipeline vision soft-warn integration

**Files:**
- Modify: `src/image_gen/generator.py` (add `describe_image` method)
- Modify: `src/pipeline.py` (vision soft-warn in image gen loop)
- Test: `tests/test_pipeline_vision.py`

**Step 1: Write failing tests**

Create `/Users/wz/Documents/iFun/github/ai_writer/tests/test_pipeline_vision.py`:

```python
"""Tests for pipeline vision soft-warn integration."""
import json
import subprocess
from pathlib import Path
from unittest.mock import patch, MagicMock, ANY
import pytest
from src.utils.config import data_dir


def _completed(stdout="", returncode=0, stderr=""):
    p = MagicMock(spec=subprocess.CompletedProcess)
    p.returncode = returncode
    p.stdout = stdout
    p.stderr = stderr
    return p


def _fake_image_gen_writes_jpg():
    """Fake ImageGenerator.generate: writes a tiny JPEG to output_dir."""
    def fake_generate(self, prompt, filename, aspect_ratio="1:1"):
        safe_name = Path(filename).name
        path = self.output_dir / safe_name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(b"\xff\xd8\xff\xe0FAKE_JPG")
        from src.image_gen.generator import ImageResult
        return ImageResult(path=path, url="", used_fallback=False, image_b64="x")
    return fake_generate


def _fake_vision_match():
    return _completed(stdout=json.dumps({
        "content": "这是测试图片",
        "base_resp": {"status_code": 0, "status_msg": "success"},
    }))


# ---- pipeline ----

def test_pipeline_skips_vision_when_disabled(monkeypatch, tmp_path):
    """ENABLE_VISION_CHECK=0 (default) → vision never called."""
    monkeypatch.setenv("ENABLE_VISION_CHECK", "0")
    monkeypatch.setattr("src.pipeline.OUTPUT_ROOT", tmp_path)
    monkeypatch.setattr("src.pipeline.ImageGenerator.generate", _fake_image_gen_writes_jpg())
    vision_called = []
    def fake_vision(*a, **kw):
        vision_called.append(True)
        raise RuntimeError("vision should not be called")
    monkeypatch.setattr("src.image_gen.generator.ImageGenerator.describe_image", fake_vision)

    from src.pipeline import run_pipeline
    # Need a verified seed; use the same pattern as existing pipeline tests
    seeds = [{"id": "test_seed", "verified": True, "poem_title": "静夜思",
              "poem_dynasty": "唐", "poem_author": "李白", "poem_content": "床前明月光",
              "cold_fact_brief": "床非床", "cold_fact_detail": "...", "suggested_visual": "..."}]
    # ... (use real load_seeds via dry_run=True instead)
```

Actually, use a simpler approach — directly test the vision logic without running run_pipeline. Add this test file instead:

```python
"""Tests for ImageGenerator.describe_image and pipeline vision soft-warn logic."""
import json
import subprocess
from pathlib import Path
from unittest.mock import patch, MagicMock
import pytest


def _completed(stdout="", returncode=0, stderr=""):
    p = MagicMock(spec=subprocess.CompletedProcess)
    p.returncode = returncode
    p.stdout = stdout
    p.stderr = stderr
    return p


# ---- ImageGenerator.describe_image ----

def test_describe_image_calls_mmx_vision_describe(tmp_path):
    """describe_image should build cmd with --image + --prompt + --output json."""
    from src.image_gen.generator import ImageGenerator
    gen = ImageGenerator(output_dir=tmp_path)
    image = tmp_path / "test.jpg"
    image.write_bytes(b"x")

    captured = {}
    def fake_run(cmd, **kwargs):
        captured["cmd"] = cmd
        return _completed(stdout=json.dumps({
            "content": "描述",
            "base_resp": {"status_code": 0},
        }))

    with patch("src.minimax_cli.runner.subprocess.run", side_effect=fake_run):
        result = gen.describe_image(image, prompt="test prompt")
    assert result == "描述"
    assert captured["cmd"][0:3] == ["mmx", "vision", "describe"]
    assert captured["cmd"][captured["cmd"].index("--image") + 1].endswith("test.jpg")
    assert captured["cmd"][captured["cmd"].index("--prompt") + 1] == "test prompt"
    assert captured["cmd"][captured["cmd"].index("--output") + 1] == "json"


def test_describe_image_returns_empty_on_failure(tmp_path):
    from src.image_gen.generator import ImageGenerator
    from src.minimax_cli.errors import MmxError
    gen = ImageGenerator(output_dir=tmp_path)
    image = tmp_path / "test.jpg"
    image.write_bytes(b"x")

    with patch("src.minimax_cli.runner.subprocess.run", side_effect=MmxError("timeout")):
        result = gen.describe_image(image, prompt="x")
    assert result == ""


def test_describe_image_handles_missing_file(tmp_path):
    from src.image_gen.generator import ImageGenerator
    gen = ImageGenerator(output_dir=tmp_path)
    result = gen.describe_image(tmp_path / "nonexistent.jpg", prompt="x")
    assert result == ""


# ---- heuristic mismatch detection ----

def test_vision_heuristic_detects_color_mismatch():
    """If prompt has no color words but vision returns '白色背景', flag mismatch."""
    from src.pipeline import _vision_heuristic_match
    # prompt about "苹果" (no color), vision says "白色背景苹果"
    assert _vision_heuristic_match(prompt="苹果", description="白色背景的苹果") is False


def test_vision_heuristic_passes_when_colors_align():
    """If prompt mentions 红色 and vision returns 红色, pass."""
    from src.pipeline import _vision_heuristic_match
    assert _vision_heuristic_match(prompt="红色的苹果", description="红色的苹果") is True


def test_vision_heuristic_short_description_passes():
    """If description < 10 chars, pass (too short to judge)."""
    from src.pipeline import _vision_heuristic_match
    assert _vision_heuristic_match(prompt="anything", description="苹果") is True
```

**Step 2: Run tests, expect FAIL**

Run: `.venv/bin/python -m pytest tests/test_pipeline_vision.py -v`

**Step 3: Add `describe_image` method to ImageGenerator**

Edit `/Users/wz/Documents/iFun/github/ai_writer/src/image_gen/generator.py`. Add to the imports:

```python
from src.minimax_cli.vision import _parse_vision_response
```

Add method to `ImageGenerator` class (find a good location, after `generate_with_fallback`):

```python
    def describe_image(self, image_path, prompt: str, timeout: int = 30) -> str:
        """Call mmx vision describe on a generated image; return description string or '' on failure.

        Always best-effort: returns empty string on any error (missing file / MmXError / parse).
        """
        if not Path(image_path).exists():
            return ""
        try:
            cmd = [
                "mmx", "vision", "describe",
                "--image", str(image_path),
                "--prompt", f"用中文描述这张图。原 prompt: {prompt}",
                "--output", "json",
            ]
            proc = self.runner(cmd, timeout=timeout)
            classify_proc(proc, cmd=cmd)
            result = _parse_vision_response(proc)
            return result.description
        except Exception:
            return ""
```

**Step 4: Add `_vision_heuristic_match` to `src/pipeline.py`**

Edit `/Users/wz/Documents/iFun/github/ai_writer/src/pipeline.py`. Add near the top (after imports):

```python
def _vision_heuristic_match(prompt: str, description: str) -> bool:
    """Heuristic: do prompt and vision description match?

    Returns False (mismatch) if description mentions color words that prompt doesn't.
    Returns True for short descriptions (too short to judge).
    """
    if len(description) < 10:
        return True
    color_words = ["白色", "黑色", "红色", "蓝色", "绿色", "黄色", "灰色", "紫色"]
    for color in color_words:
        if color in description and color not in prompt:
            return False
    return True
```

Also in `src/pipeline.py`, find the image generation loop (look for `ImageGenerator` or `generate_with_fallback`). Add vision check inside it. Read the file first to find exact insertion point. Pattern:

```python
    try:
        result = image_gen.generate_with_fallback(prompt, filename, aspect_ratio=...)
        # NEW: vision soft-warn
        if (
            not result.used_fallback
            and os.environ.get("ENABLE_VISION_CHECK", "0") == "1"
        ):
            description = image_gen.describe_image(result.path, prompt)
            if description:
                if _vision_heuristic_match(prompt, description):
                    image_meta["vision_check"] = "match"
                else:
                    image_meta["vision_check"] = "mismatch"
                    log_incident(
                        "vision_check",
                        f"image {filename}: prompt='{prompt[:60]}' vs vision='{description[:80]}'",
                        final_state="warning",
                    )
                image_meta["vision_description"] = description
    except Exception as e:
        log_incident(f"image_{filename}", f"{type(e).__name__}: {e}", final_state="failed", exc=e)
```

Note: `log_incident` is already imported in `src/pipeline.py`. If `image_meta` variable name differs in the actual file, adapt to match. Read pipeline.py first to find the exact insertion.

**Step 5: Run tests, expect 6 passed**

Run: `.venv/bin/python -m pytest tests/test_pipeline_vision.py -v`

**Step 6: Run full suite**

Run: `.venv/bin/python -m pytest tests/ -q`
Expected: 0 failed

**Step 7: Commit**

```bash
git add src/image_gen/generator.py src/pipeline.py tests/test_pipeline_vision.py
git commit -m "feat(pipeline): vision soft-warn after image generation (opt-in)"
```

---

### Task 8: xiaohongshu + douyin audio companion (`with_audio` flag)

**Files:**
- Modify: `src/writer/platforms/xiaohongshu.py` (add `with_audio`, generate MP3 if True)
- Modify: `src/writer/platforms/douyin.py` (same)
- Test: `tests/test_writer/test_xhs_audio.py`
- Test: `tests/test_writer/test_douyin_audio.py`

**Step 1: Write failing tests**

Create `/Users/wz/Documents/iFun/github/ai_writer/tests/test_writer/test_xhs_audio.py`:

```python
"""Tests for xiaohongshu adapter with_audio=True."""
import json
import subprocess
from pathlib import Path
from unittest.mock import patch, MagicMock
import pytest
from src.writer.platforms.xiaohongshu import XiaohongshuAdapter


def _completed(stdout="", returncode=0, stderr=""):
    p = MagicMock(spec=subprocess.CompletedProcess)
    p.returncode = returncode
    p.stdout = stdout
    p.stderr = stderr
    return p


def _sample_body():
    return "床前明月光，疑是地上霜。这床不是床！\n\n#李白 #唐诗\n" * 5


def test_with_audio_true_generates_mp3_and_sets_meta(tmp_path):
    """with_audio=True should call TTS and set audio_path in meta."""
    fake_image_cards = [
        {"text": f"卡 {i}", "visual": f"现代国风：图 {i}"} for i in range(9)
    ]
    sample = {
        "title": "测试标题 🎉",
        "body": _sample_body(),
        "tags": ["李白"],
        "image_cards": fake_image_cards,
    }
    mock_resp = MagicMock(text=json.dumps(sample, ensure_ascii=False))

    def fake_mmx_tts(cmd, **kwargs):
        out_idx = cmd.index("--out")
        path = Path(cmd[out_idx + 1])
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(b"FAKE_MP3")
        return _completed(stdout=json.dumps({"saved": str(path)}))

    adapter = XiaohongshuAdapter(with_audio=True)
    with patch.object(adapter.client, "complete", return_value=mock_resp):
        with patch("src.minimax_cli.runner.subprocess.run", side_effect=fake_mmx_tts):
            content = adapter.render(make_seed(), tone="脑洞")

    assert content.meta.get("audio_path") is not None
    assert content.meta["audio_path"].endswith(".mp3")
    assert Path(content.meta["audio_path"]).exists()


def test_with_audio_false_skips_mp3(tmp_path):
    fake_image_cards = [{"text": f"卡 {i}", "visual": f"现代国风：图 {i}"} for i in range(9)]
    sample = {"title": "测试", "body": _sample_body(), "tags": ["x"], "image_cards": fake_image_cards}
    mock_resp = MagicMock(text=json.dumps(sample, ensure_ascii=False))

    tts_called = []
    def fake_mmx_tts(cmd, **kwargs):
        tts_called.append(True)
        return _completed(stdout=json.dumps({"saved": "/tmp/x.mp3"}))

    adapter = XiaohongshuAdapter(with_audio=False)
    with patch.object(adapter.client, "complete", return_value=mock_resp):
        with patch("src.minimax_cli.runner.subprocess.run", side_effect=fake_mmx_tts):
            content = adapter.render(make_seed(), tone="脑洞")

    assert content.meta.get("audio_path") is None
    assert tts_called == []


def test_to_markdown_includes_audio_link(tmp_path):
    """Markdown output should include audio link if audio_path set."""
    fake_image_cards = [{"text": f"卡 {i}", "visual": f"现代国风：图 {i}"} for i in range(9)]
    sample = {"title": "测试", "body": _sample_body(), "tags": ["x"], "image_cards": fake_image_cards}
    mock_resp = MagicMock(text=json.dumps(sample, ensure_ascii=False))

    def fake_mmx_tts(cmd, **kwargs):
        out_idx = cmd.index("--out")
        path = Path(cmd[out_idx + 1])
        path.write_bytes(b"x")
        return _completed(stdout=json.dumps({"saved": str(path)}))

    adapter = XiaohongshuAdapter(with_audio=True)
    with patch.object(adapter.client, "complete", return_value=mock_resp):
        with patch("src.minimax_cli.runner.subprocess.run", side_effect=fake_mmx_tts):
            content = adapter.render(make_seed(), tone="脑洞")
            md = adapter.to_markdown(content)

    assert "音频" in md or ".mp3" in md
```

Read existing `tests/test_writer/test_remaining_platforms.py` to find the `make_seed` fixture — copy it or import it.

**Step 2: Run tests, expect FAIL** (with_audio doesn't exist yet)

Run: `.venv/bin/python -m pytest tests/test_writer/test_xhs_audio.py -v`

**Step 3: Modify `src/writer/platforms/xiaohongshu.py`**

Add `with_audio` to `__init__`:

```python
    def __init__(
        self,
        client: Optional[MinimaxClient] = None,
        prompts: dict = None,
        with_audio: bool = False,
    ):
        super().__init__(client=client or MinimaxClient())
        self.prompts = prompts if prompts is not None else _load_prompts(PROMPT_PATH)
        self.with_audio = with_audio
```

In `render()`, after existing markdown generation, add (before returning PlatformContent):

```python
        audio_path = None
        if self.with_audio:
            try:
                from src.audio_gen.tts import TTSGenerator
                tts = TTSGenerator(output_dir=self.output_dir if hasattr(self, 'output_dir') else None)
                audio_filename = f"{self.platform}_audio.mp3"
                speech_result = tts.synthesize(data["body"], audio_filename)
                audio_path = speech_result.saved_path
            except Exception as e:
                log_incident("speech", f"{type(e).__name__}: {e}", final_state="failed", exc=e)
```

(If `self.output_dir` doesn't exist on XiaohongshuAdapter, just use `TTSGenerator()` default output_dir.)

In `to_markdown()`, append a final line if audio_path is set:

```python
        audio_line = ""
        if content.meta.get("audio_path"):
            audio_line = f"\n\n**音频**：[语音版]({content.meta['audio_path']})\n"
        return f"""# {content.title}
...
""" + audio_line
```

Add `from src.utils.incident_log import log_incident` to imports.

**Step 4: Write equivalent tests for douyin**

Create `/Users/wz/Documents/iFun/github/ai_writer/tests/test_writer/test_douyin_audio.py`:

```python
"""Tests for douyin adapter with_audio=True."""
import json
import subprocess
from pathlib import Path
from unittest.mock import patch, MagicMock
import pytest
from src.writer.platforms.douyin import DouyinAdapter
from tests.test_writer.test_remaining_platforms import make_seed


def _completed(stdout="", returncode=0, stderr=""):
    p = MagicMock(spec=subprocess.CompletedProcess)
    p.returncode = returncode
    p.stdout = stdout
    p.stderr = stderr
    return p


def _sample_douyin_body():
    # douyin body must be 50-100 chars
    return "这是 50 字符的合规抖音正文，能通过长度校验。" + "补" * 30


def test_with_audio_true_generates_mp3():
    sample = {
        "title": "测试抖音",
        "body": _sample_douyin_body(),
        "tags": ["李白"],
        "first_image_visual": "月光下胡床",
    }
    mock_resp = MagicMock(text=json.dumps(sample, ensure_ascii=False))

    def fake_mmx_tts(cmd, **kwargs):
        out_idx = cmd.index("--out")
        path = Path(cmd[out_idx + 1])
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(b"FAKE_MP3")
        return _completed(stdout=json.dumps({"saved": str(path)}))

    adapter = DouyinAdapter(with_audio=True)
    with patch.object(adapter.client, "complete", return_value=mock_resp):
        with patch("src.minimax_cli.runner.subprocess.run", side_effect=fake_mmx_tts):
            content = adapter.render(make_seed(), tone="脑洞")
    assert content.meta.get("audio_path") is not None
    assert content.meta["audio_path"].endswith(".mp3")


def test_with_audio_false_skips_mp3():
    sample = {
        "title": "测试",
        "body": _sample_douyin_body(),
        "tags": ["x"],
        "first_image_visual": "x",
    }
    mock_resp = MagicMock(text=json.dumps(sample, ensure_ascii=False))

    tts_called = []
    def fake_mmx_tts(cmd, **kwargs):
        tts_called.append(True)
        return _completed(stdout=json.dumps({"saved": "/tmp/x.mp3"}))

    adapter = DouyinAdapter(with_audio=False)
    with patch.object(adapter.client, "complete", return_value=mock_resp):
        with patch("src.minimax_cli.runner.subprocess.run", side_effect=fake_mmx_tts):
            content = adapter.render(make_seed(), tone="脑洞")
    assert content.meta.get("audio_path") is None
    assert tts_called == []


def test_to_markdown_includes_audio_link():
    sample = {
        "title": "测试",
        "body": _sample_douyin_body(),
        "tags": ["x"],
        "first_image_visual": "x",
    }
    mock_resp = MagicMock(text=json.dumps(sample, ensure_ascii=False))

    def fake_mmx_tts(cmd, **kwargs):
        out_idx = cmd.index("--out")
        path = Path(cmd[out_idx + 1])
        path.write_bytes(b"x")
        return _completed(stdout=json.dumps({"saved": str(path)}))

    adapter = DouyinAdapter(with_audio=True)
    with patch.object(adapter.client, "complete", return_value=mock_resp):
        with patch("src.minimax_cli.runner.subprocess.run", side_effect=fake_mmx_tts):
            content = adapter.render(make_seed(), tone="脑洞")
            md = adapter.to_markdown(content)
    assert "音频" in md or ".mp3" in md
```

**Step 5: Modify `src/writer/platforms/douyin.py`** (mirror xiaohongshu changes)

Same pattern: `with_audio` in `__init__`, audio generation in `render()`, audio link in `to_markdown()`.

**Step 6: Run tests**

Run: `.venv/bin/python -m pytest tests/test_writer/test_xhs_audio.py tests/test_writer/test_douyin_audio.py -v`
Expected: 6 passed

**Step 7: Run full suite**

Run: `.venv/bin/python -m pytest tests/ -q`
Expected: 0 failed

**Step 8: Commit**

```bash
git add src/writer/platforms/xiaohongshu.py src/writer/platforms/douyin.py tests/test_writer/test_xhs_audio.py tests/test_writer/test_douyin_audio.py
git commit -m "feat(writer): xiaohongshu + douyin with_audio flag (TTS companion)"
```

---

### Task 9: `.env.example` updates + CLAUDE.md decision rows

**Files:**
- Modify: `config/.env.example`
- Modify: `CLAUDE.md`

**Step 1: Edit `.env.example`**

Append at the end:

```bash
# mmx CLI new capabilities (optional)

# Curator today_hot source: mmx search query (default: "今日 古诗词 热点")
MINIMAX_SEARCH_QUERY_DEFAULT=今日 古诗词 热点

# TTS voice for audio companions (xiaohongshu/douyin with_audio=True)
# Common voices: English_expressive_narrator, Chinese_expressive_narrator, Chinese_gentle
MINIMAX_VOICE_DEFAULT=English_expressive_narrator

# Vision soft-warn after image generation (1=enabled, 0=disabled)
# Adds ~5s per image; opt-in only.
ENABLE_VISION_CHECK=0
```

**Step 2: Edit CLAUDE.md decision table**

Append 3 new rows at the end of the decision table (find "## ⚠️ 已知限制" line, insert before it):

```markdown
| **search 接管 today_hot** | `src/knowledge_base/curator.py` 的 `_get_today_hot_via_search()` 通过 mmx search query 拿 top-3 热点；任何失败回退硬编码 `"无"` |
| **vision 软告警（opt-in）** | `ENABLE_VISION_CHECK=1` 时 image gen 后调 vision describe；不匹配仅写 incident + image_meta，不阻塞 pipeline |
| **xiaohongshu/douyin with_audio** | adapter 加 `with_audio=True` 构造选项；生成 MP3 写入 `output/<date>/images/<platform>_audio.mp3`，markdown 末尾追加音频链接 |
```

**Step 3: Verify diff**

Run: `git diff config/.env.example CLAUDE.md | head -40`

**Step 4: Run full test suite**

Run: `.venv/bin/python -m pytest tests/ -q`
Expected: 0 failed

**Step 5: Commit**

```bash
git add config/.env.example CLAUDE.md
git commit -m "docs: record search/vision/speech integration decisions"
```

---

### Task 10: End-to-end verification + final review

**Files:** No edits.

**Step 1: Full test suite**

Run: `.venv/bin/python -m pytest tests/ -q`
Expected: 0 failed; target 210+ passed

**Step 2: Dry-run pipeline**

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
r = run_pipeline(dry_run=True, no_images=True, seed_id=verified[0].id)
plat = r.get('platforms')
print(json.dumps({'date': r.get('date'), 'platforms': sorted(plat) if isinstance(plat, list) else sorted((plat or {}).keys()), 'error': r.get('error')}, ensure_ascii=False))
"
```
Expected: 5 platforms, no error

**Step 3: Real CLI smoke test (user runs)**

User runs in own terminal:
```bash
# Real search
.venv/bin/python -c "
from src.knowledge_base.curator import Curator
print(Curator._get_today_hot_via_search(query='古诗词 今日'))
"

# Real TTS (small text, fast)
.venv/bin/python -c "
from src.audio_gen.tts import TTSGenerator
from pathlib import Path
tts = TTSGenerator(output_dir=Path('/tmp/test_audio'))
r = tts.synthesize('今天讲古诗', filename='test.mp3', voice='Chinese_expressive_narrator')
print(r)
"

# Real vision
.venv/bin/python -c "
from src.image_gen.generator import ImageGenerator
from pathlib import Path
gen = ImageGenerator()
print(gen.describe_image(Path('/tmp/final_test/final.jpg'), prompt='red circle'))
"
```

**Step 4: Final code review**

Use the superpowers:requesting-code-review skill with:
- BASE_SHA: `306e5a7` (spec commit)
- HEAD_SHA: current HEAD
- DESCRIPTION: "search/vision/speech integration"

Wait for verdict; fix any Important issues.

**Step 5: Report done**

Final message: "search/vision/speech integration complete. 8 commits on main. Test count: <N> passed. Branch ready."

---

## Success criteria (final)

- 3 new parsers (search, vision, speech) + 1 new TTSGenerator in `src/audio_gen/`
- curator uses real mmx search as `today_hot` source (no more hardcoded `"无"`)
- vision mismatch logs soft warnings (opt-in via `ENABLE_VISION_CHECK=1`)
- xiaohongshu + douyin adapters support `with_audio=True` to generate MP3
- 210+ tests pass, 0 fail
- dry-run pipeline still returns 5 platforms
- real CLI smoke test of all 3 capabilities succeeds
