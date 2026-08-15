# Remove 3 Platforms (douyin / zhihu / xiaohongshu) — Design Spec

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this design task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Delete the 抖音 / 知乎 / 小红书 platform adapters, their prompts, audio feature, tests, generated artifacts, and historical DB rows. Keep only 公众号 + 今日头条.

**Architecture:** Pure deletion — no new code. Touch ADAPTERS dicts, aspect_map, preview templates, .env, CLAUDE.md. Single commit. 270+ tests should pass with new test cases for the 2-platform world.

**Tech Stack:** bash, sqlite3 CLI, edit. No new deps.

---

## Context

User wants to simplify the AI Writer pipeline to 2 platforms (公众号 + 今日头条). All related code, generated artifacts, and historical DB rows for the 3 dropped platforms must be removed.

Decisions:
- **Scope**: full purge — code + generated output + DB rows + review reports (for affected dates)
- **Audio**: delete entire `src/audio_gen/` module + with_audio plumbing (was xhs+douyin only)
- **articles.db**: clean ALL rows for the 3 dropped platforms (not just 2026-08-13)
- **Approach**: single commit, direct file delete + reference fixup

After this spec, daily pipeline produces 2 markdown files + 2 images per run.

---

## Files to delete (18 total)

```
config/prompts/xiaohongshu.yaml
config/prompts/zhihu.yaml
config/prompts/douyin.yaml
src/writer/platforms/xiaohongshu.py
src/writer/platforms/zhihu.py
src/writer/platforms/douyin.py
src/audio_gen/__init__.py
src/audio_gen/tts.py
tests/test_audio_gen/__init__.py
tests/test_audio_gen/test_tts.py
tests/test_writer/test_xhs_audio.py
tests/test_writer/test_douyin_audio.py
tests/test_minimax_cli/test_speech.py
tests/test_tts_chinese_default.py
```

Plus entire dirs:
- `src/audio_gen/`
- `tests/test_audio_gen/`

## Files to modify (7)

```
src/pipeline.py                  # ADAPTERS, aspect_map, with_audio plumbing, image loop
src/app.py                       # /api/today + /preview/<date> loops
src/templates/preview.html       # platformNames dict
src/templates/index.html         # nav links (if any)
config/.env.example              # drop MINIMAX_VOICE_DEFAULT
CLAUDE.md                        # update 5→2 platforms, drop audio decision row
scripts/daily_pipeline.py        # regenerate with --platforms all now meaning 2
```

## Files to delete (artifacts + data)

```
output/2026-08-13/xiaohongshu.md          # 5493B
output/2026-08-13/zhihu.md                # 4012B
output/2026-08-13/douyin.md               # 1707B
output/2026-08-13/images/xiaohongshu_*.png  # 9 files
output/2026-08-13/images/zhihu_1.png
output/2026-08-13/images/douyin_1.png
data/review_reports/2026-08-13.json      # contains only deleted platforms' reviews
```

## SQL

```sql
DELETE FROM articles WHERE platform IN ('douyin', 'zhihu', 'xiaohongshu');
```

`output/2026-08-13/` directory will then have only `wechat.md` + `toutiao.md` + `images/wechat_1.png` + `images/toutiao_1.png`.

---

## Data flow after change

```
run_pipeline(date_str, with_audio=False)  # with_audio param kept for API compat but ignored
  ↓
curator picks seed (search + dedup unchanged)
  ↓
for p in ADAPTERS:  # {"wechat", "toutiao"}
    adapter = ADAPTERS[p]()
    content = adapter.render(seed, tone, today_hot)
  ↓
polish_all → Reviewer → _generate_all_images (2 tasks: wechat_1, toutiao_1)
  ↓
2 markdown files + 2 images + 2 DB rows
```

---

## Error handling

| 情形 | 行为 |
|---|---|
| `git rm` 失败（权限） | Bash 报错；停止 commit；修复后重试 |
| SQL DELETE 失败 | sqlite3 报错；停止；检查 lock |
| 引用检查 grep 命中 deleted module | 自审失败；强制检查修复 |
| 残留 import | pytest collection 失败；立即发现 |

---

## Testing

### Unit tests（修改或新增 7 个）

```python
# tests/test_pipeline_2platforms.py (NEW)
def test_adapters_dict_has_only_wechat_toutiao():
    from src.pipeline import ADAPTERS
    assert set(ADAPTERS.keys()) == {"wechat", "toutiao"}

def test_aspect_map_has_only_2_platforms():
    from src.pipeline import _generate_all_images
    # assert only 2 platforms in aspect_map (inspect via _generate_all_images behavior)

def test_pipeline_dry_run_produces_2_platforms():
    """End-to-end: dry-run produces only wechat.md + toutiao.md."""

def test_no_imports_of_deleted_modules():
    """grep-style: no file should import from src.writer.platforms.{douyin,zhihu,xiaohongshu}."""

def test_no_yaml_prompt_files_for_deleted():
    from pathlib import Path
    assert not Path("config/prompts/xiaohongshu.yaml").exists()
    assert not Path("config/prompts/zhihu.yaml").exists()
    assert not Path("config/prompts/douyin.yaml").exists()

# tests/test_articles_db_clean.py (NEW)
def test_articles_db_has_no_deleted_platforms(tmp_path):
    """After cleanup, no rows for the 3 deleted platforms in articles.db."""

# tests/test_app.py (MODIFY existing preview tests)
def test_preview_date_returns_2_platform_grid(client, tmp_path, monkeypatch):
    """Verify /preview/<date> renders only 2 cards."""
```

### Full suite

`pytest tests/ -q` should still pass (was 270, add ~5 new = 275+).

### Visual smoke (manual)

```bash
python run.py &
# Browser http://localhost:5055/preview/2026-08-13
# Should see only 公众号 + 头条 cards
```

---

## Out of scope

| Item | Reason |
|---|---|
| Refactor ADAPTERS to plugin registry | YAGNI — current dict works |
| Rename platforms (wechat → public_account) | User didn't ask |
| Alias deleted platforms | Clean break, no aliases |
| Backup deleted files to `legacy/` | User chose full purge |
| Clean old review_reports files (other dates) | Only 2026-08-13 affected |
| Refactor `with_audio` to accept any platform | Audio code is deleted entirely |

---

## Open questions

### Q1: `with_audio` parameter in run_pipeline
**Decision**: Remove entirely. `daily_pipeline.py` no longer accepts `--with-audio`. Simpler.

### Q2: `MINIMAX_VOICE_DEFAULT` env var
**Decision**: Remove from `.env.example` and `config/.env`. If users had it set, it becomes a no-op (TTSGenerator no longer exists). No deprecation warning needed.

### Q3: scripts/daily_pipeline.py
**Decision**: Regenerate via Edit tool (it currently has `--with-audio` flag — remove). Keep `--platforms` flag working (now only 2 platforms to choose from).

---

## Migration checklist (user runs once after commit)

None — pure deletion. No data migration needed. The pipeline becomes 2-platform immediately after commit.

---

## Success criteria

- `git status` clean after single commit
- 275+ tests passing (was 270 + 5 new)
- `len(ADAPTERS) == 2`
- `ls output/2026-08-13/` shows only wechat.md + toutiao.md
- `ls output/2026-08-13/images/` shows only 2 PNG files
- `sqlite3 data/articles.db "SELECT DISTINCT platform FROM articles"` returns wechat + toutiao only
- `grep -r "xiaohongshu\|zhihu\|douyin" src/ tests/ config/ CLAUDE.md` returns 0 results
- Dry-run pipeline returns 2 platforms, no error

---

## Risk register

| Risk | Mitigation |
|---|---|
| Forgot reference in random file → runtime error | grep-check + 270 tests will catch |
| articles.db SQL fails (locked) | retry; or run from single connection |
| Daily pipeline cron / scheduler still references deleted platforms | check `src/scheduler.py` (doesn't import ADAPTERS but might have hardcoded list) |
| User's local `.env` has `MINIMAX_VOICE_DEFAULT` set — becomes orphan | no harm (env ignored) |
