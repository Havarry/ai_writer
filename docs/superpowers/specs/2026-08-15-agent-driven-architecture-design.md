# Agent-Driven Architecture — Design Spec

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this design task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Refactor the AI Writer pipeline from "automated M3 text generation" to "agent-driven content creation". Claude (me) generates article text directly via conversation using the copy-editing SKILL. mmx CLI is used only for non-text operations (image generation, search research, TTS, music, quota monitoring).

**Architecture:** Pure deletion + CLAUDE.md documentation. No new code. agent is the primary generator. Existing pipeline components (adapters, scripts, DB writes) become secondary/backup.

**Tech Stack:** Bash, mmx CLI subprocess, copy-editing SKILL (already installed at `.claude/skills/copy-editing/`). No new dependencies.

---

## Context

User wants to switch from "pipeline automates everything" to "agent (me) drives content via conversation". Key reasons:

1. **Content quality**: M3 text chat produces generic content. Agent with SKILL (Seven Sweeps framework) produces better.
2. **Image relevance**: Hardcoded template prompts → content-aware prompts derived from article body.
3. **Image style**: 9:16 vertical (mobile-first) + 国风水墨 style consistently.
4. **Control**: User wants conversation-driven generation, not silent cron.
5. **mmx CLI scope**: Still useful for non-text ops (image, search, TTS, music, quota).

Decisions:
- **Trigger**: conversation (user asks each day)
- **Workflow**: Agent uses mmx CLI + Bash directly, no script orchestrator
- **Adapters**: delete wechat.py / toutiao.py + yamls
- **Curator/Review/Polish**: simplify — curator only for topic candidate list, Seven Sweeps replaces de-AI polish
- **Scripts**: delete daily_pipeline.py + render_xiaohongshu.py + related
- **articles.db**: delete (no DB tracking)
- **Preview panel**: keep (browser verification)
- **Image prompt**: agent writes ad-hoc each time
- **Hot topic research**: every conversation via mmx search

---

## Components

### Files to delete (12)

```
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
```

Plus all tests that depend on deleted code:
- `tests/test_writer/test_wechat.py` (uses mmx text chat)
- `tests/test_writer/test_remaining_platforms.py` (deleted in prior session)
- `tests/test_pipeline.py` (uses adapters + daily_pipeline)
- `tests/test_app.py` tests that depend on 5-platform rendering

### Files to keep (with minor edits)

```
src/utils/preview_helpers.py                # unchanged
src/app.py                                  # unchanged (preview panel)
src/templates/preview.html                  # unchanged
src/templates/preview_index.html            # unchanged
src/templates/preview_missing.html          # unchanged
src/templates/index.html                    # unchanged
src/static/preview.css                      # unchanged
src/knowledge_base/curator.py               # SIMPLIFY: remove search call, just list_verified()
src/knowledge_base/models.py                # unchanged
data/seeds.json                             # unchanged
src/minimax_cli/                            # unchanged (parsers; agent may use directly)
src/image_gen/generator.py                  # unchanged (mmx CLI wrapper reference)
src/utils/incident_log.py                   # unchanged
.claude/skills/copy-editing/                # unchanged (installed last session)
```

### Files to create (1)

```
CLAUDE.md (modified, see below)
```

### CLAUDE.md new sections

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

---

## Data flow

```
User: "帮我生成今天的文章"
    ↓
Agent (Claude) in conversation:
    ↓
1. mmx search query → hot topics JSON
2. Read data/seeds.json → candidate list
3. Pick topic (curator simple logic + search keywords match)
4. Compose article #1 (公众号) via Seven Sweeps
5. Compose article #2 (头条) via Seven Sweeps (same angle)
6. Design image prompt #1 (公众号) → call mmx image generate → save
7. Design image prompt #2 (头条) → call mmx image generate → save
8. Write markdown via Bash Write tool
9. Report to user: "今天生成完成，preview 在 /preview/<date>"
    ↓
User: reviews in browser → approves or requests edits
    ↓
Agent: applies edits via Bash Edit tool (with .md.bak if file existed)
```

No orchestrator. No pipeline script. Agent + Bash + mmx CLI.

---

## Error handling

| 情形 | 行为 |
|---|---|
| mmx search 超时 / 失败 | 报告 + 用硬编码 fallback "今日古诗词热点" |
| mmx image generate 失败（timeout / 401 / 内容审核） | 报告原始错误，建议改 prompt 或换图片 |
| 文件已存在 | 备份为 `.md.bak` 再写 |
| 图片生成超时（mmx 拥塞） | 报告，建议稍后重试 |
| 七大 sweeps 任意一项未满足 | 在内部 self-check 时补足 |
| curator 无可用 seed（12 个全部近期用过） | 报告 + 让用户提供新选题 |
| mmx CLI 未安装 | 报告 `MmXNotInstalledError`，建议安装 |

---

## Testing

### Unit tests (preserve what still applies)

```
tests/test_pipeline_2platforms.py    # DELETE (no pipeline anymore)
tests/test_articles_db_clean.py     # DELETE (no DB)
tests/test_app_2platforms.py        # DELETE (no 5-platform → 2-platform; just one platform now)
tests/test_pipeline.py              # DELETE
tests/test_writer/                   # DELETE wechat tests (no adapter)
tests/test_minimax_cli/test_speech.py  # already deleted (audio removed)
```

New tests:
```
tests/test_curator_simplified.py    # verify list_verified() returns list; no mmx call
tests/test_image_prompt_template.py # verify template has 5 elements (style/main/comp/texture/neg)
tests/test_seven_sweeps_in_claudemd.py  # verify CLAUDE.md contains full 7-item checklist
tests/test_no_legacy_pipeline.py    # verify scripts/daily_pipeline.py gone; no articles.db; no adapter imports
```

### Manual smoke

1. Run conversation: "帮我生成今天的文章"
2. Verify agent: searches → writes 2 .md + 2 images → reports preview URL
3. Browser `/preview/<date>` shows 2 cards
4. Verify Seven Sweeps applied (count check by reading markdown)

---

## Out of scope

| Item | Reason |
|---|---|
| Pipeline automation (cron scheduler) | User wants conversation-driven |
| Kimi review integration | Seven Sweeps covers; Kimi CLI optional |
| TTS / audio feature | Deleted in prior spec |
| Multi-account matrix | CLAUDE.md excludes |
| Video / music | Out of scope per prior spec |
| Seed feedback learning (scoring loop) | Curator only topic library; agent doesn't score |
| Webhook / email notifications | incident log sufficient |
| Auto-commit | Agent writes via Bash; user decides commit |
| Real-time dashboard monitoring | preview panel enough |

---

## Open questions

### Q1: curator 简化范围？
**Decision**: `list_verified()` 返回列表；`pick_seed()` 保留（向后兼容），但 agent 用 list + 简单逻辑选。

### Q2: image 失败时是否自动重试？
**Decision**: 不自动。Agent 报告，让用户决定。

### Q3: archive 历史文章吗？
**Decision**: 不做。`output/` 本就 gitignored。

### Q4: 重新生成时如何避免覆盖？
**Decision**: Agent 写前检测文件 → 有则备份 `.md.bak`。用户可用 `--force` 强制覆盖（约定）。

---

## Migration checklist (user runs once)

None — pure deletion. After commit, the pipeline no longer auto-generates. User runs agent conversation daily.

---

## Success criteria

- All 12 listed files deleted + 1 commit
- CLAUDE.md has full AGENT WORKFLOW section with Seven Sweeps + Image Prompt Template
- `tests/test_curator_simplified.py` + 3 other new tests pass
- `tests/test_no_legacy_pipeline.py` confirms no orphan code references
- User can run conversation "帮我生成今天的文章" → 2 .md + 2 images appear
- Today's article (2026-08-15) re-generated via new workflow to confirm end-to-end works

---

## Risk register

| Risk | Mitigation |
|---|---|
| Agent forgets Seven Sweeps → generic content | CLAUDE.md has checklist; agent internal self-check before write |
| Image prompts drift from 国风水墨 standard | Image prompt template in CLAUDE.md enforces 5 elements |
| Curator simplified too much → poor topic choice | Keep `list_verified()` for visibility; user can override seed choice |
| Existing tests broken by deletion | Plan covers which tests to delete; ~38 tests deleted |
| User expects old pipeline to "just work" | CLAUDE.md clearly states new workflow is conversation-driven |
| mmx CLI unavailable during conversation | Agent reports, lets user manually generate or skip |
