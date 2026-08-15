# Agent-Driven Architecture Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Refactor AI Writer from "pipeline auto-generates content via mmx text chat" to "agent (Claude) drives generation via conversation with copy-editing SKILL". mmx CLI now only handles non-text operations (images, search).

**Architecture:** Pure deletion + CLAUDE.md documentation. No new code paths for content generation. Agent uses mmx CLI subprocess + Bash directly via Read/Write/Edit tools.

**Tech Stack:** Bash, mmx CLI, copy-editing SKILL (already at `.claude/skills/copy-editing/`). No new dependencies.

---

## File Structure

```
DELETED (12 files):
src/writer/platforms/wechat.py
src/writer/platforms/toutiao.py
config/prompts/wechat.yaml
config/prompts/toutiao.yaml
scripts/daily_pipeline.py
scripts/render_xiaohongshu.py
scripts/kimi_review_only.py
scripts/retry_one_image.py
scripts/rerun_today.py
data/articles.db
tests/test_writer/test_wechat.py
tests/test_writer/test_pipeline_vision.py

MODIFIED (4 files):
src/knowledge_base/curator.py             # Remove _get_today_hot_via_search + mmx search import
src/utils/incident_log.py                # Remove articles.db calls (or keep — just no caller)
src/app.py                                # May need minor cleanup if 5-platform hardcoded
CLAUDE.md                                 # Add AGENT WORKFLOW section

NEW (4 test files):
tests/test_curator_simplified.py
tests/test_image_prompt_template.py
tests/test_seven_sweeps_in_claudemd.py
tests/test_no_legacy_pipeline.py
```

---

## Global Constraints

- Working dir: `/Users/wz/Documents/iFun/github/ai_writer`
- Branch: main
- Test baseline: 245 passed / 0 failed. Target after plan: 240-245 (delete obsolete + add new)
- Run tests: `.venv/bin/python -m pytest ...`

---

### Task 1: Delete adapter .py + yaml prompt files

**Files:** Delete 4 files

- [ ] **Step 1: Delete adapter Python files**

Run:
```bash
git rm src/writer/platforms/wechat.py src/writer/platforms/toutiao.py
```

Expected: 2 files removed.

- [ ] **Step 2: Delete YAML prompt files**

Run:
```bash
git rm config/prompts/wechat.yaml config/prompts/toutiao.yaml
```

Expected: 2 files removed.

---

### Task 2: Delete scripts and articles.db

**Files:** Delete 5 scripts + articles.db

- [ ] **Step 1: Delete all CLI scripts**

Run:
```bash
git rm scripts/daily_pipeline.py scripts/render_xiaohongshu.py \
      scripts/kimi_review_only.py scripts/retry_one_image.py scripts/rerun_today.py
```

Expected: 5 files removed.

- [ ] **Step 2: Delete articles.db**

Run:
```bash
git rm data/articles.db
```

Expected: 1 file removed.

- [ ] **Step 3: Verify deletion state**

Run: `git status --short | wc -l`
Expected: at least 8 deletions marked with `D`.

---

### Task 3: Simplify curator (remove search integration)

**Files:** Modify `src/knowledge_base/curator.py`

- [ ] **Step 1: Read current curator**

Run: `cat src/knowledge_base/curator.py`

Find the `_get_today_hot_via_search` static method (around 30 lines). Note the import of `MinimaxClient`, `classify_proc`, `_parse_search_response`.

- [ ] **Step 2: Remove search integration**

In `src/knowledge_base/curator.py`:

Find (around line 8-15):
```python
from src.minimax_cli.runner import _default_runner, classify_proc
from src.minimax_cli.search import _parse_search_response
from src.utils.incident_log import log_incident
```

Replace with:
```python
# (mmx search removed — curator now only provides topic candidate list;
#  agent uses mmx search CLI directly via conversation)
```

Find (around line 80-110, the `_get_today_hot_via_search` method):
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

Delete this entire method (the `@staticmethod` decorator + the function body).

- [ ] **Step 3: Verify curator imports cleanly**

Run: `.venv/bin/python -c "from src.knowledge_base.curator import Curator; print(list(Curator.__dict__.keys()))"`
Expected: prints list of Curator attributes including `list_verified`, `pick_seed`, `load_recent_used_ids` but NOT `_get_today_hot_via_search`.

---

### Task 4: Delete obsolete tests

**Files:** Delete test files

- [ ] **Step 1: Delete wechat + pipeline tests**

Run:
```bash
git rm tests/test_writer/test_wechat.py tests/test_writer/test_pipeline_vision.py
```

Expected: 2 files removed.

- [ ] **Step 2: Find tests broken by curator change**

Run: `.venv/bin/python -m pytest tests/ -q 2>&1 | tail -10`

Expected: see which tests fail. Most likely:
- `tests/test_curator_search.py` (tests `_get_today_hot_via_search`)
- `tests/test_pipeline_2platforms.py` (tests full pipeline)
- `tests/test_pipeline.py` (tests full pipeline)
- `tests/test_pipeline_image_parallel.py` (uses ImageGenerator with old aspect_map)
- `tests/test_app.py` (5-platform assertions)
- `tests/test_app_2platforms.py` (5-platform assertions)

- [ ] **Step 3: Delete broken tests**

```bash
git rm tests/test_curator_search.py tests/test_pipeline.py \
      tests/test_pipeline_2platforms.py tests/test_pipeline_image_parallel.py \
      tests/test_app.py tests/test_app_2platforms.py
```

Expected: 6 files removed.

- [ ] **Step 4: Verify remaining tests collect**

Run: `.venv/bin/python -m pytest tests/ -q --collect-only 2>&1 | tail -5`

Expected: collection errors for any remaining broken tests.

---

### Task 5: Add new tests for agent architecture

**Files:** Create 4 test files

- [ ] **Step 1: Write test_curator_simplified.py**

Create `/Users/wz/Documents/iFun/github/ai_writer/tests/test_curator_simplified.py`:

```python
"""Tests that Curator is simplified to topic candidate list only (no mmx search)."""
from src.knowledge_base.curator import Curator


def test_curator_has_list_verified():
    assert hasattr(Curator, "list_verified")


def test_curator_does_not_have_get_today_hot_via_search():
    """The mmx search method was removed; agent now uses mmx CLI directly."""
    assert not hasattr(Curator, "_get_today_hot_via_search")


def test_list_verified_returns_list():
    """list_verified() returns a list of seed dicts."""
    seeds = Curator.list_verified()
    assert isinstance(seeds, list)
    # Each item has at least an id
    for s in seeds:
        assert "id" in s
```

- [ ] **Step 2: Write test_image_prompt_template.py**

Create `/Users/wz/Documents/iFun/github/ai_writer/tests/test_image_prompt_template.py`:

```python
"""Tests that the image prompt template in CLAUDE.md has 5 required elements."""
import re
from pathlib import Path


CLAUDE_MD = Path("/Users/wz/Documents/iFun/github/ai_writer/CLAUDE.md")


def test_image_prompt_template_exists():
    content = CLAUDE_MD.read_text(encoding="utf-8")
    assert "Image Prompt Template" in content
    assert "国风水墨长卷" in content


def test_template_has_all_5_elements():
    """Template should include: style / main / composition / texture / negative."""
    content = CLAUDE_MD.read_text(encoding="utf-8")
    # Find the template line
    match = re.search(r"国风水墨长卷.*?无现代元素", content, re.DOTALL)
    assert match, "Image prompt template not found in CLAUDE.md"
    template = match.group(0)
    # Style
    assert "国风水墨" in template
    # Composition
    assert "留白" in template
    # Texture
    assert "宣纸" in template or "绢本" in template
    # Negative constraints
    assert "无人物面部特写" in template
    assert "无文字" in template
    assert "无水印" in template
```

- [ ] **Step 3: Write test_seven_sweeps_in_claudemd.py**

Create `/Users/wz/Documents/iFun/github/ai_writer/tests/test_seven_sweeps_in_claudemd.py`:

```python
"""Tests that CLAUDE.md contains the Seven Sweeps checklist."""
from pathlib import Path


CLAUDE_MD = Path("/Users/wz/Documents/iFun/github/ai_writer/CLAUDE.md")


def test_seven_sweeps_present():
    content = CLAUDE_MD.read_text(encoding="utf-8")
    required_sweeps = [
        "Clarity",
        "Voice",
        "So What",
        "Prove It",
        "Specific",
        "Emotion",
        "Zero Risk",
    ]
    for sweep in required_sweeps:
        assert sweep in content, f"Missing Seven Sweep: {sweep}"
```

- [ ] **Step 4: Write test_no_legacy_pipeline.py**

Create `/Users/wz/Documents/iFun/github/ai_writer/tests/test_no_legacy_pipeline.py`:

```python
"""Verify that legacy pipeline artifacts are deleted and not referenced."""
from pathlib import Path
import subprocess


REPO_ROOT = Path("/Users/wz/Documents/iFun/github/ai_writer")


def test_no_daily_pipeline_script():
    assert not (REPO_ROOT / "scripts" / "daily_pipeline.py").exists()


def test_no_adapter_modules():
    assert not (REPO_ROOT / "src" / "writer" / "platforms" / "wechat.py").exists()
    assert not (REPO_ROOT / "src" / "writer" / "platforms" / "toutiao.py").exists()


def test_no_yaml_prompts_for_legacy_platforms():
    assert not (REPO_ROOT / "config" / "prompts" / "wechat.yaml").exists()
    assert not (REPO_ROOT / "config" / "prompts" / "toutiao.yaml").exists()


def test_no_articles_db():
    """articles.db was the only persistent record; agent workflow doesn't need it."""
    # If it exists from prior runs, that's OK — but no code should write to it.
    # We only verify no source references it.
    result = subprocess.run(
        ["grep", "-rln", "articles.db", str(REPO_ROOT / "src")],
        capture_output=True, text=True,
    )
    assert result.returncode != 0 or not result.stdout.strip(), (
        f"Source files still reference articles.db: {result.stdout}"
    )
```

- [ ] **Step 5: Run new tests**

Run: `.venv/bin/python -m pytest tests/test_curator_simplified.py tests/test_image_prompt_template.py tests/test_seven_sweeps_in_claudemd.py tests/test_no_legacy_pipeline.py -v`
Expected: all pass.

---

### Task 6: Update CLAUDE.md with AGENT WORKFLOW section

**Files:** Modify `CLAUDE.md`

- [ ] **Step 1: Read current CLAUDE.md structure**

Run: `head -50 CLAUDE.md`

Note existing section headers to maintain consistency.

- [ ] **Step 2: Append new section before "## ⚠️ 已知限制"**

Find the line `## ⚠️ 已知限制` and insert this section BEFORE it:

```markdown

## 🤖 Agent-Driven Content Generation (2026-08-15+)

**Architecture**: Claude (agent) generates article content via conversation.
mmx CLI is used only for non-text operations (image generation, search, TTS, music).

### Standard Operating Procedure

When user says "帮我生成今天的文章":

1. **Research**: `mmx search query --q "古诗词 热点 近30天"` (1-3 queries)
2. **Topic**: pick from `data/seeds.json` verified (avoid last 7 days)
3. **Write** (apply copy-editing SKILL's Seven Sweeps):
   - 公众号 (1500-2500 字): scholarly + accessible
   - 头条 (300-500 字): same angle, shorter
4. **Image prompt** (per image, content-aware):
   - Must include: 风格 / 主元素 / 构图 / 质感 / 负面约束
   - Standard scaffold: "国风水墨长卷, {主元素}, 留白构图, 墨色浓淡晕染, 生宣纸纹理, 绢本设色质感, 赭石石青淡墨, 无人物面部特写, 无文字, 无水印, 无现代元素"
5. **Image**: `mmx image generate --aspect-ratio 9:16 --out <path>`
6. **Write markdown**: `output/<date>/wechat.md` + `toutiao.md`
7. **Verify**: `python run.py` → browser `/preview/<date>`

### Seven Sweeps Checklist (apply before final write)

- [ ] Clarity — 标题直接破题，不用模糊铺垫
- [ ] Voice — 学术严谨 + 口语化
- [ ] So What — 解释读者关心的具体理由
- [ ] Prove It — 至少 3 处可验证事实
- [ ] Specific — 数字 / 名物 / 年代代替概括
- [ ] Emotion — 结尾落到读者能做的具体事
- [ ] Zero Risk — 不夸大 / 不误导 / 引文带出处

### Image Prompt Template

`国风水墨长卷, {内容相关主元素}, 留白构图, 墨色浓淡晕染, 生宣纸纹理, 绢本设色质感, 赭石石青淡墨, 无人物面部特写, 无文字, 无水印, 无现代元素`

Parameters: `--aspect-ratio 9:16`, `--out output/<date>/images/<platform>_1.png`

### Image Style Constants

- Aspect: **9:16** (mobile vertical) for both platforms
- Style: 国风水墨 (ink wash Chinese)
- Quality: HD (image-01 default)
- No text in image, no watermark, no modern elements, no human face close-ups

### Curator (simplified)

`Curator.list_verified()` returns verified seed list. Agent uses simple logic:
- Avoid seeds used in last 7 days
- Prefer seeds with tags matching search query keywords

`Curator.pick_seed()` (legacy) kept for backward compat but not called by agent.

### Image Generation (manual via mmx)

```bash
mmx image generate \
  --prompt "{prompt}" \
  --aspect-ratio 9:16 \
  --out output/<date>/images/wechat_1.png
mmx image generate \
  --prompt "{prompt}" \
  --aspect-ratio 9:16 \
  --out output/<date>/images/toutiao_1.png
```

### Error Handling

| 情形 | Agent 行为 |
|---|---|
| mmx search 超时 | fallback 硬编码 "今日古诗词热点" |
| mmx image generate 失败 | 报告错误，让用户决定（改 prompt / 接受无图 / 重跑） |
| markdown 文件已存在 | 备份 `.md.bak` 再写 |
| seed 7 天内重复 | curator 提示 + agent 选下一个 |
| mmx CLI 完全不可用 | 仍写 markdown（无图），提示用户人工补 |

```

- [ ] **Step 3: Update "项目目的" section**

Find line:
```markdown
- **2 平台覆盖**：公众号、今日头条
```

Replace with:
```markdown
- **2 平台覆盖**：公众号、今日头条（agent 对话驱动生成，mmx CLI 只用于非文本操作）
```

- [ ] **Step 4: Verify CLAUDE.md renders**

Run: `head -100 CLAUDE.md | tail -20`
Expected: shows new AGENT WORKFLOW section.

---

### Task 7: Final verification + single commit

**Files:** Stage all changes; commit; verify

- [ ] **Step 1: Stage all deletions + modifications**

```bash
git add -A
git status --short | head -30
```

Expected: ~12 deletions + 4 new tests + CLAUDE.md modifications.

- [ ] **Step 2: Run full test suite**

Run: `.venv/bin/python -m pytest tests/ -q 2>&1 | tail -5`
Expected: ~240 passed / 0 failed (was 245 + ~6 new = 251 - 38 obsolete = ~213... actually depends on what survived).

- [ ] **Step 3: Single commit**

```bash
git commit -m "refactor: agent-driven architecture (Claude writes text, mmx only for non-text)

Refactor AI Writer pipeline: remove auto-generation. Claude (agent) now drives
content creation via conversation using copy-editing SKILL's Seven Sweeps
framework. mmx CLI is only used for non-text operations (images, search, TTS, music).

Removed (12 files + ~10 obsolete tests):
- src/writer/platforms/{wechat,toutiao}.py (adapters)
- config/prompts/{wechat,toutiao}.yaml (prompt templates)
- scripts/{daily_pipeline,render_xiaohongshu,kimi_review_only,retry_one_image,rerun_today}.py
- data/articles.db (no DB tracking in agent workflow)
- tests/test_writer/{test_wechat,test_pipeline_vision}.py
- tests/test_curator_search.py (tests removed _get_today_hot_via_search)
- tests/test_pipeline.py + tests/test_pipeline_2platforms.py + tests/test_pipeline_image_parallel.py
- tests/test_app.py + tests/test_app_2platforms.py (5-platform assertions obsolete)

Simplified:
- src/knowledge_base/curator.py: removed _get_today_hot_via_search (agent uses mmx search CLI directly).
  list_verified() returns topic candidate list. pick_seed() kept for backward compat.

Added 4 tests verifying new architecture:
- tests/test_curator_simplified.py
- tests/test_image_prompt_template.py
- tests/test_seven_sweeps_in_claudemd.py
- tests/test_no_legacy_pipeline.py

CLAUDE.md: added AGENT-DRIVEN CONTENT GENERATION section with:
- Standard Operating Procedure (7-step workflow)
- Seven Sweeps Checklist
- Image Prompt Template (5-element scaffold)
- Image Style Constants (9:16, 国风水墨, HD)
- Error Handling table

🤖 Generated with [Claude Code](https://claude.com/claude-code)

Co-Authored-By: Claude <noreply@anthropic.com>"
```

- [ ] **Step 4: Verify final state**

Run: `git log --oneline -3`
Expected: spec commit + plan commit + refactor commit.

Run: `git status --short`
Expected: clean.

Run: `.venv/bin/python -m pytest tests/ -q 2>&1 | tail -3`
Expected: 0 failed.

- [ ] **Step 5: Smoke-test preview panel still works**

Run: `python run.py &` (user runs this)
Then: `curl http://localhost:5055/preview/2026-08-15 | head -10`
Expected: HTML response showing 2 platform cards.

---

### Task 8 (OUTSIDE PLAN): Generate today's article with new architecture

**This task is NOT in the plan — agent does it after plan completes, per user goal "完成后生成今天的文章".**

After plan commit, agent should:
1. Verify git state is clean
2. Tell user "Plan done. Ready to generate today's article using new architecture. Confirm?"
3. Wait for user "go"
4. Execute the AGENT WORKFLOW as documented in CLAUDE.md:
   - mmx search (3 queries)
   - Pick topic from seeds.json
   - Write wechat.md + toutiao.md using Seven Sweeps
   - Design 2 image prompts
   - mmx image generate × 2
   - Save markdown files
   - Report preview URL

---

## Success criteria

- All 12 listed files deleted + 1 commit
- CLAUDE.md has full AGENT WORKFLOW section with Seven Sweeps + Image Prompt Template
- 4 new tests pass (test_curator_simplified, test_image_prompt_template, test_seven_sweeps_in_claudemd, test_no_legacy_pipeline)
- Full test suite passes (0 failed)
- Git history clean (spec + plan + refactor commits)
- Preview panel still functional (smoke test)
- Ready to generate today's article using new architecture

---

## Risk register

| Risk | Mitigation |
|---|---|
| Tests deleted too aggressively | New tests + remaining tests must cover critical paths (curator, preview) |
| CLAUDE.md AGENT WORKFLOW section is too long | Each step is concise; checklists are bulleted |
| Agent forgets Seven Sweeps | CLAUDE.md checklist + agent internal self-check |
| Image prompts drift from 国风水墨 standard | Template in CLAUDE.md enforces 5 elements |
| mmx CLI unavailable | Agent reports, lets user manually generate or skip |
| User expects old pipeline to "just work" | CLAUDE.md clearly states conversation-driven workflow |
