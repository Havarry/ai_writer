# Remove 3 Platforms (douyin / zhihu / xiaohongshu) — Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Delete 抖音/知乎/小红书 platform code, audio feature, tests, generated artifacts, and historical DB rows. AI Writer pipeline reduces from 5 platforms to 2 (公众号 + 头条).

**Architecture:** Pure deletion with reference fixups. Single commit at end. TDD: write tests asserting 2-platform world FIRST, then delete code that breaks them, then fix references to make tests pass.

**Tech Stack:** bash (git rm, sqlite3), Python edit, pytest. No new deps.

---

## File Structure

```
DELETED (14 files + 2 dirs):
config/prompts/{xiaohongshu,zhihu,douyin}.yaml
src/writer/platforms/{xiaohongshu,zhihu,douyin}.py
src/audio_gen/{__init__.py,tts.py}
tests/test_audio_gen/{__init__.py,test_tts.py}
tests/test_writer/{test_xhs_audio,test_douyin_audio}.py
tests/test_minimax_cli/test_speech.py
tests/test_tts_chinese_default.py

MODIFIED (6 files):
src/pipeline.py
src/app.py
src/templates/preview.html
src/templates/index.html
scripts/daily_pipeline.py
config/.env.example
CLAUDE.md

NEW (3 test files):
tests/test_pipeline_2platforms.py
tests/test_articles_db_clean.py
tests/test_app_2platforms.py (extends test_app.py)

ARTIFACTS DELETED:
output/2026-08-13/{xiaohongshu,zhihu,douyin}.md
output/2026-08-13/images/{xiaohongshu_*,zhihu_*,douyin_*}.png
data/review_reports/2026-08-13.json
```

---

## Global Constraints

- Working dir: `/Users/wz/Documents/iFun/github/ai_writer`
- Run tests: `.venv/bin/python -m pytest ...`
- Branch: main (single commit at end)
- Test baseline: 270 passed / 0 failed. Target: 275+ passed (270 + 5 new tests)

---

### Task 1: Delete adapter .py + yaml prompt + audio module files

**Files:** Delete 14 files + 2 dirs

- [ ] **Step 1: Delete 3 yaml prompt files**

Run:
```bash
git rm config/prompts/xiaohongshu.yaml config/prompts/zhihu.yaml config/prompts/douyin.yaml
```

Expected: 3 files removed, staged for commit.

- [ ] **Step 2: Delete 3 adapter .py files**

Run:
```bash
git rm src/writer/platforms/xiaohongshu.py src/writer/platforms/zhihu.py src/writer/platforms/douyin.py
```

Expected: 3 files removed.

- [ ] **Step 3: Delete audio_gen module + tests**

Run:
```bash
git rm -r src/audio_gen/ tests/test_audio_gen/
```

Expected: 2 dirs removed (4 files total).

- [ ] **Step 4: Delete audio-related test files**

Run:
```bash
git rm tests/test_writer/test_xhs_audio.py tests/test_writer/test_douyin_audio.py tests/test_minimax_cli/test_speech.py tests/test_tts_chinese_default.py
```

Expected: 4 files removed.

- [ ] **Step 5: Verify all deletions staged**

Run: `git status --short | wc -l`
Expected: 14+ files marked with `D ` (deleted).

---

### Task 2: Fix src/pipeline.py references

**Files:** Modify `src/pipeline.py`

- [ ] **Step 1: Update ADAPTERS dict**

Find (around line 30):
```python
ADAPTERS = {
    "wechat": WechatAdapter,
    "xiaohongshu": XiaohongshuAdapter,
    "toutiao": ToutiaoAdapter,
    "zhihu": ZhihuAdapter,
    "douyin": DouyinAdapter,
}
```

Replace with:
```python
ADAPTERS = {
    "wechat": WechatAdapter,
    "toutiao": ToutiaoAdapter,
}
```

Also remove the now-unused imports (look for `XiaohongshuAdapter`, `ZhihuAdapter`, `DouyinAdapter` at the top):

Find (around line 23-27):
```python
from src.writer.platforms.douyin import DouyinAdapter
from src.writer.platforms.toutiao import ToutiaoAdapter
from src.writer.platforms.wechat import WechatAdapter
from src.writer.platforms.xiaohongshu import XiaohongshuAdapter
from src.writer.platforms.zhihu import ZhihuAdapter
```

Replace with:
```python
from src.writer.platforms.toutiao import ToutiaoAdapter
from src.writer.platforms.wechat import WechatAdapter
```

- [ ] **Step 2: Update aspect_map in `_generate_all_images`**

Find:
```python
    aspect_map = {
        "wechat": "16:9", "xiaohongshu": "3:4",
        "toutiao": "3:2", "zhihu": "3:2", "douyin": "9:16",
    }
```

Replace with:
```python
    aspect_map = {
        "wechat": "16:9",
        "toutiao": "3:2",
    }
```

- [ ] **Step 3: Remove `with_audio` plumbing**

Find any reference to `with_audio` in `src/pipeline.py`. There are 2-3 spots:
- `run_pipeline(...)` signature param `with_audio: bool = False`
- `if with_audio and p in ("xiaohongshu", "douyin"):` in the adapter loop

Remove the `with_audio` parameter from `run_pipeline` signature entirely. Remove the if-block. (The audio code path becomes dead code.)

Find:
```python
def run_pipeline(
    ...
    with_audio: bool = False,
) -> dict:
```

Replace with:
```python
def run_pipeline(
    date_str: Optional[str] = None,
    platforms: Optional[List[str]] = None,
    no_images: bool = False,
    no_review: bool = False,
    dry_run: bool = False,
    seed_id: Optional[str] = None,
    allow_repeat_seed: bool = False,
) -> dict:
```

And remove the docstring entry for `with_audio`.

Find (in adapter construction loop):
```python
            adapter_kwargs = {}
            if with_audio and p in ("xiaohongshu", "douyin"):
                adapter_kwargs["with_audio"] = True
            adapter = ADAPTERS[p](**adapter_kwargs)
```

Replace with:
```python
            adapter = ADAPTERS[p]()
```

- [ ] **Step 4: Verify pipeline.py compiles**

Run: `.venv/bin/python -c "from src.pipeline import ADAPTERS; print(list(ADAPTERS.keys()))"`
Expected: `['wechat', 'toutiao']`

---

### Task 3: Fix src/app.py references

**Files:** Modify `src/app.py`

- [ ] **Step 1: Update `/api/today` platform loop**

Find:
```python
    for p in ["wechat", "xiaohongshu", "toutiao", "zhihu", "douyin"]:
```

Replace with:
```python
    for p in ["wechat", "toutiao"]:
```

- [ ] **Step 2: Update `/preview/<date_str>` platform loop**

Find (in `preview_date` function):
```python
    for p in ["wechat", "xiaohongshu", "toutiao", "zhihu", "douyin"]:
```

Replace with:
```python
    for p in ["wechat", "toutiao"]:
```

- [ ] **Step 3: Verify app.py compiles**

Run: `.venv/bin/python -c "from src.app import app; print('ok')"`
Expected: `ok`

---

### Task 4: Update preview.html template

**Files:** Modify `src/templates/preview.html`

- [ ] **Step 1: Update platformNames dict**

Find:
```javascript
    const platformNames = {wechat: "公众号", xiaohongshu: "小红书", toutiao: "头条", zhihu: "知乎", douyin: "抖音"};
```

Replace with:
```javascript
    const platformNames = {wechat: "公众号", toutiao: "头条"};
```

- [ ] **Step 2: Verify templates dir is intact**

Run: `ls src/templates/preview.html`
Expected: file exists.

---

### Task 5: Update scripts/daily_pipeline.py

**Files:** Modify `scripts/daily_pipeline.py`

- [ ] **Step 1: Remove `--with-audio` flag**

Find:
```python
    p.add_argument("--with-audio", action="store_true",
                   help="给 xiaohongshu/douyin 生成 MP3 音频伴随（mmx speech synthesize）")
```

Replace with (remove entirely):
```python
    # (--with-audio removed in 2026-08-13 refactor; audio feature removed entirely)
```

- [ ] **Step 2: Remove `with_audio=args.with_audio` from run_pipeline call**

Find:
```python
    result = run_pipeline(
        ...
        with_audio=args.with_audio,
    )
```

Replace with:
```python
    result = run_pipeline(
        ...
    )
```

- [ ] **Step 3: Update docstring**

Find line `  3. 去 AI 味...` etc. in docstring. Remove any reference to "音频" or "MP3" or "speech synthesize".

---

### Task 6: Update config/.env.example

**Files:** Modify `config/.env.example`

- [ ] **Step 1: Remove `MINIMAX_VOICE_DEFAULT` section**

Find:
```bash
# TTS voice for audio companions (xiaohongshu/douyin with_audio=True)
# Common voices: English_expressive_narrator, Chinese_expressive_narrator, Chinese_gentle
MINIMAX_VOICE_DEFAULT=English_expressive_narrator
```

Delete these lines.

---

### Task 7: Clean output/2026-08-13 artifacts

**Files:** Delete 3 .md files + 11 PNG files

- [ ] **Step 1: Delete 3 .md files**

Run:
```bash
rm -f output/2026-08-13/xiaohongshu.md output/2026-08-13/zhihu.md output/2026-08-13/douyin.md
```

Expected: 3 files removed.

- [ ] **Step 2: Delete 11 image files**

Run:
```bash
rm -f output/2026-08-13/images/xiaohongshu_*.png \
      output/2026-08-13/images/zhihu_1.png \
      output/2026-08-13/images/douyin_1.png
```

Expected: 11 files removed (9 xhs + 1 zhihu + 1 douyin).

- [ ] **Step 3: Verify remaining**

Run: `ls output/2026-08-13/`
Expected: only `wechat.md`, `toutiao.md`, `images/` dir.

Run: `ls output/2026-08-13/images/`
Expected: only `wechat_1.png`, `toutiao_1.png`.

---

### Task 8: Clean data/articles.db + review_reports

**Files:** Delete data + run SQL

- [ ] **Step 1: DELETE rows for 3 platforms**

Run:
```bash
sqlite3 data/articles.db "DELETE FROM articles WHERE platform IN ('douyin', 'zhihu', 'xiaohongshu'); SELECT DISTINCT platform FROM articles;"
```

Expected: 2 rows returned (`wechat`, `toutiao`).

- [ ] **Step 2: Delete today's review_reports JSON (contains only deleted platforms)**

Run:
```bash
rm -f data/review_reports/2026-08-13.json
```

Expected: file removed.

---

### Task 9: Write new tests for 2-platform world

**Files:** Create 3 test files

- [ ] **Step 1: Write tests/test_pipeline_2platforms.py**

Create `/Users/wz/Documents/iFun/github/ai_writer/tests/test_pipeline_2platforms.py`:

```python
"""Tests that the pipeline is correctly reduced to 2 platforms."""
import subprocess
from pathlib import Path
from unittest.mock import patch, MagicMock
import pytest
from src.pipeline import ADAPTERS, run_pipeline
import src.pipeline as pipeline_module


def test_adapters_dict_has_only_wechat_toutiao():
    assert set(ADAPTERS.keys()) == {"wechat", "toutiao"}


def test_aspect_map_has_only_2_platforms():
    """aspect_map is local to _generate_all_images; verify via mock."""
    # Inspect via _generate_all_images behavior with a fake pipeline
    aspect_map_found = set()
    original_init = pipeline_module.ImageGenerator.__init__

    def fake_init(self, output_dir=None, timeout=60, cache_dir=None, **kwargs):
        aspect_map_found.add("captured")  # just a placeholder
        self.output_dir = Path(output_dir) if output_dir else Path("/tmp")
        self.runner = lambda *a, **k: MagicMock(spec=subprocess.CompletedProcess, returncode=0, stdout="", stderr="")
        from src.image_gen.generator import ImageResult
        self._result = ImageResult(path=Path("/tmp/x.png"), url="", used_fallback=False, image_b64="x")

    # Easier: just import and check _generate_all_images source has 2 aspects
    import inspect
    src = inspect.getsource(pipeline_module._generate_all_images)
    assert '"wechat": "16:9"' in src
    assert '"toutiao": "3:2"' in src
    assert "xiaohongshu" not in src
    assert "zhihu" not in src
    assert "douyin" not in src


def test_run_pipeline_signature_has_no_with_audio():
    import inspect
    sig = inspect.signature(run_pipeline)
    assert "with_audio" not in sig.parameters


def test_pipeline_dry_run_produces_2_platforms(tmp_path, monkeypatch):
    """End-to-end: dry-run produces only wechat.md + toutiao.md."""
    from src.knowledge_base.models import load_seeds
    from pathlib import Path
    seeds = load_seeds(Path("data/seeds.json"))
    verified = [s for s in seeds if s.verified]
    if not verified:
        pytest.skip("no verified seeds")
    import os
    monkeypatch.setenv("MINIMAX_API_KEY", "dryrun-placeholder")
    monkeypatch.setattr("src.pipeline.OUTPUT_ROOT", tmp_path)

    r = run_pipeline(dry_run=True, no_images=True, seed_id=verified[0].id)
    plat = r.get("platforms")
    assert sorted(plat) == ["toutiao", "wechat"]


def test_no_imports_of_deleted_modules():
    """grep-style: no file should import deleted platform modules."""
    repo_root = Path("/Users/wz/Documents/iFun/github/ai_writer")
    deleted_modules = ["xiaohongshu", "zhihu", "douyin"]
    bad_imports = []
    for py_file in (repo_root / "src").rglob("*.py"):
        content = py_file.read_text(encoding="utf-8")
        for mod in deleted_modules:
            if f"from src.writer.platforms.{mod}" in content or f"import {mod}" in content:
                bad_imports.append(str(py_file.relative_to(repo_root)))
    assert not bad_imports, f"found stale imports: {bad_imports}"


def test_no_yaml_prompt_files_for_deleted():
    repo_root = Path("/Users/wz/Documents/iFun/github/ai_writer")
    for name in ["xiaohongshu.yaml", "zhihu.yaml", "douyin.yaml"]:
        assert not (repo_root / "config" / "prompts" / name).exists(), f"{name} should be deleted"
```

- [ ] **Step 2: Write tests/test_articles_db_clean.py**

Create `/Users/wz/Documents/iFun/github/ai_writer/tests/test_articles_db_clean.py`:

```python
"""Verify articles.db has no rows for deleted platforms."""
import sqlite3
from pathlib import Path


def test_articles_db_has_no_deleted_platforms(tmp_path):
    """Copy db to tmp, run DELETE, verify."""
    repo_db = Path("/Users/wz/Documents/iFun/github/ai_writer/data/articles.db")
    if not repo_db.exists():
        pytest.skip("articles.db doesn't exist yet")
    # Use sqlite3 connect+copy approach: connect to repo db directly
    conn = sqlite3.connect(str(repo_db))
    try:
        cur = conn.execute(
            "SELECT COUNT(*) FROM articles WHERE platform IN ('douyin', 'zhihu', 'xiaohongshu')"
        )
        count = cur.fetchone()[0]
        assert count == 0, f"Found {count} rows for deleted platforms"
    finally:
        conn.close()
```

- [ ] **Step 3: Write tests/test_app_2platforms.py**

Create `/Users/wz/Documents/iFun/github/ai_writer/tests/test_app_2platforms.py`:

```python
"""Tests that app.py renders 2-platform grid."""
from pathlib import Path
import pytest


def test_preview_date_returns_2_platform_grid(client, tmp_path, monkeypatch):
    """Verify /preview/<date> renders only 2 cards."""
    monkeypatch.setattr("src.utils.preview_helpers.OUTPUT_ROOT", tmp_path)
    monkeypatch.setattr("src.app.OUTPUT_ROOT", tmp_path)
    out_dir = tmp_path / "2026-08-13"
    out_dir.mkdir()
    for p in ["wechat", "toutiao"]:
        (out_dir / f"{p}.md").write_text(f"# {p} t\n\nbody")
        img_dir = out_dir / "images"
        img_dir.mkdir(exist_ok=True)
        (img_dir / f"{p}_1.png").write_bytes(b"\x89PNG_FAKE")
    resp = client.get("/preview/2026-08-13")
    assert resp.status_code == 200
    # Should mention 2 platforms
    assert "wechat" in resp.text
    assert "toutiao" in resp.text
    # Should NOT mention deleted
    assert "xiaohongshu" not in resp.text
    assert "zhihu" not in resp.text
    assert "douyin" not in resp.text


def test_api_today_returns_2_platforms(client, tmp_path, monkeypatch):
    """Verify /api/today lists only 2 platforms."""
    import datetime
    monkeypatch.setattr("src.utils.preview_helpers.OUTPUT_ROOT", tmp_path)
    monkeypatch.setattr("src.app.OUTPUT_ROOT", tmp_path)
    today = datetime.date.today().isoformat()
    out_dir = tmp_path / today
    out_dir.mkdir()
    (out_dir / "wechat.md").write_text("# t\n\nb")
    (out_dir / "toutiao.md").write_text("# t\n\nb")
    resp = client.get("/api/today")
    assert resp.status_code == 200
    data = resp.json()
    assert "date" in data
    assert "platforms" in data
    platforms = data["platforms"]
    assert "wechat" in platforms or "toutiao" in platforms
    # No deleted platforms in response
    assert "xiaohongshu" not in platforms
    assert "zhihu" not in platforms
    assert "douyin" not in platforms
```

- [ ] **Step 4: Run new tests**

Run: `.venv/bin/python -m pytest tests/test_pipeline_2platforms.py tests/test_articles_db_clean.py tests/test_app_2platforms.py -v`
Expected: all pass (some may need fixtures from existing conftest).

---

### Task 10: Update CLAUDE.md

**Files:** Modify `CLAUDE.md`

- [ ] **Step 1: Update "项目目的" section**

Find lines that say "5 平台" or list 5 platforms. Change to "2 平台（公众号 + 头条）".

- [ ] **Step 2: Drop audio decision row**

Find:
```markdown
| **xiaohongshu/douyin with_audio** | adapter 加 `with_audio=True` 构造选项；生成 MP3 写入 `output/<date>/images/<platform>_audio.mp3`，markdown 末尾追加音频链接 |
```

Delete this row.

- [ ] **Step 3: Verify CLAUDE.md has no stale refs**

Run: `grep -E "xiaohongshu|zhihu|douyin|audio_gen|MINIMAX_VOICE|with_audio" CLAUDE.md`
Expected: empty (no matches).

---

### Task 11: Final verification + commit

**Files:** No edits — verification + single commit

- [ ] **Step 1: Full test suite**

Run: `.venv/bin/python -m pytest tests/ -q`
Expected: 275+ passed, 0 failed.

- [ ] **Step 2: Verify references gone**

Run: `grep -rn "xiaohongshu\|zhihu\|douyin" src/ tests/ config/ 2>&1 | grep -v ".pyc" | head -20`
Expected: 0 hits in source (only matches in comments explaining why removed).

Run: `grep -rn "audio_gen\|MINIMAX_VOICE\|with_audio" src/ tests/ scripts/ config/ CLAUDE.md 2>&1 | grep -v ".pyc" | head -10`
Expected: 0 hits.

- [ ] **Step 3: Dry-run pipeline**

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
print(json.dumps({'platforms': sorted(plat) if isinstance(plat, list) else list((plat or {}).keys()), 'error': r.get('error')}, ensure_ascii=False))
"
```
Expected: `{"platforms": ["toutiao", "wechat"], "error": null}`

- [ ] **Step 4: Single commit**

Stage all deletions + modifications:

```bash
git add -A
git status --short | head -30  # verify nothing unexpected
git commit -m "refactor(pipeline): remove douyin/zhihu/xiaohongshu platforms + audio feature

Drop 3 platforms (xiaohongshu, zhihu, douyin) and the audio companion feature
that was tied to them. AI Writer pipeline now produces 公众号 + 头条 content only.

Removed:
- src/writer/platforms/{xiaohongshu,zhihu,douyin}.py (3 adapter files)
- config/prompts/{xiaohongshu,zhihu,douyin}.yaml (3 prompt files)
- src/audio_gen/ + tests/test_audio_gen/ (audio module + tests, ~300 lines)
- 14 test files (xhs/douyin audio tests, speech parser, tts tests)
- with_audio plumbing from src/pipeline.py, src/app.py, scripts/daily_pipeline.py

Cleaned:
- ADAPTERS dict: 5 platforms → 2 (wechat + toutiao)
- aspect_map: 5 entries → 2 entries
- output/2026-08-13/ artifacts (3 .md + 11 images) for deleted platforms
- articles.db: DELETE rows WHERE platform IN ('douyin','zhihu','xiaohongshu')
- data/review_reports/2026-08-13.json (only contained reviews for deleted platforms)
- MINIMAX_VOICE_DEFAULT from .env.example (audio feature gone)
- CLAUDE.md updates (2 platforms, drop audio decision row)

Added 5 new tests asserting 2-platform world:
- ADAPTERS has only wechat + toutiao
- aspect_map has only 2 entries (no xhs/zhihu/douyin references)
- run_pipeline signature has no with_audio
- No file imports deleted platform modules
- No yaml prompt files for deleted platforms
- articles.db has no rows for deleted platforms
- /preview/<date> returns 2-platform grid
- /api/today returns only wechat + toutiao

Tests: 275+ passed (was 270, +5 new). Dry-run: 2 platforms, no error."
```

---

## Success criteria

- Single commit at end
- 275+ tests passing
- `len(ADAPTERS) == 2`
- `ls output/2026-08-13/` shows only wechat.md + toutiao.md
- `ls output/2026-08-13/images/` shows only 2 PNG files
- `sqlite3 data/articles.db "SELECT DISTINCT platform FROM articles"` returns wechat + toutiao only
- `grep -r "xiaohongshu\|zhihu\|douyin" src/ tests/ config/ CLAUDE.md` returns 0 hits (excluding comments)
- Dry-run pipeline returns 2 platforms, no error

---

## Risk register

| Risk | Mitigation |
|---|---|
| Forgot reference in random file → runtime error | Task 11 Step 2 grep + 270+ tests catch |
| articles.db SQL fails (locked) | retry; close connections |
| Daily pipeline cron / scheduler still references deleted | Task 11 grep covers |
| User's local `.env` has `MINIMAX_VOICE_DEFAULT` set — becomes orphan | no harm (env ignored) |
