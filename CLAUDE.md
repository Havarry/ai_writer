# AI Writer Harness — 古诗词冷知识图文每日生产

> 一个完整、可重用的内容自动化 harness：从 verified seeds 库到 2 平台图文 + 2 张图 + Kimi/M3 预审。

## 📖 项目目的

为个人/团队内容创作者提供一个**端到端的图文生产流水线**，把"古诗词冷知识"这种垂直内容做成可日更的产品。

- **2 平台覆盖**：公众号、今日头条（agent 对话驱动生成，mmx CLI 只用于非文本操作）
- **每平台独立调性**：公众号/知乎=学术，小红书/头条/抖音=脑洞
- **每平台独立格式**：标题字数、正文长度、图片比例（aspect_ratio）都不同
- **质量保证**：去 AI 味 + Kimi 跨模型预审 + MiniMax M3 fallback
- **健壮性**：每步 try/except 包裹，单平台失败不影响其他

## 🏗️ 系统架构

```
ai_writer/
├── data/
│   ├── seeds.json              # 古诗词冷知识种子库（verified=true 才能用）
│   ├── review_reports/<date>.json  # Kimi/M3 预审报告
│   ├── articles.db             # SQLite 文章记录（status=ready/review_failed/...）
│   └── incidents.log           # 错误事件日志
├── config/
│   ├── .env                    # 真实 API key（gitignore）
│   ├── .env.example            # 配置模板
│   └── prompts/                 # 2 平台 + 4 预审的 prompt 模板
├── src/
│   ├── minimax_client.py       # M3 文字客户端（OpenAI 协议）
│   ├── knowledge_base/
│   │   ├── models.py           # Seed dataclass + load/save_seeds
│   │   ├── harvester.py        # AI 自动从公领域采集
│   │   ├── sampler.py          # 抽样 AI 二验
│   │   └── curator.py          # 选主题（60 天 dedup + 热点加权）
│   ├── writer/
│   │   ├── platforms/          # 2 平台适配器（wechat + toutiao）
│   │   └── de_ai_polish.py     # 去 AI 味（黑名单 + M3 改写 + 兜底）
│   ├── reviewer/
│   │   ├── kimi_client.py      # Kimi CLI subprocess 封装（带 M3 fallback）
│   │   └── reviewer.py         # 4 项并行预审（sensitivity/ai_flavor/fact_check/format_check）
│   ├── image_gen/
│   │   └── generator.py        # MiniMax image-01 base64 模式
│   ├── pipeline.py             # 主流程（10 步 + try/except 全包裹）
│   ├── scheduler.py            # APScheduler 8:00 触发
│   └── app.py                  # FastAPI 仪表盘（http://127.0.0.1:5055/）
├── scripts/
│   ├── daily_pipeline.py       # ⭐ 一键入口（推荐）
│   └── kimi_review_only.py     # 只跑 Kimi 预审（不重跑 pipeline）
├── tests/                      # 130+ tests
├── run.py                      # 启动仪表盘 + 调度器
├── docs/
│   ├── superpowers/specs/      # 设计 spec
│   └── superpowers/plans/      # 实施 plan
└── CLAUDE.md                   # ← 本文件
```

## 🚀 快速开始

### 1. 准备环境

```bash
cd /Users/wz/Documents/iFun/github/ai_writer
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt

# 写 API key
cp config/.env.example config/.env
# 编辑 config/.env，填入 MINIMAX_API_KEY（必须同时有 text + image 权限）
```

### 2. 跑今日 pipeline

```bash
python scripts/daily_pipeline.py
```

预期输出：
- 2 篇 markdown 到 `output/<date>/`（wechat.md + toutiao.md）
- 2 张图到 `output/<date>/images/`（wechat_1.png + toutiao_1.png）
- Kimi/M3 预审报告到 `data/review_reports/<date>.json`

### 3. 可选参数

```bash
python scripts/daily_pipeline.py --date 2026-08-15      # 跑指定日期
python scripts/daily_pipeline.py --platforms wechat    # 只跑部分平台（wechat 或 toutiao）
python scripts/daily_pipeline.py --no-images            # 跳过图片（快）
python scripts/daily_pipeline.py --no-review              # 跳过预审
python scripts/daily_pipeline.py --seed-id poem_lps_horse  # 强制指定 seed
python scripts/daily_pipeline.py --dry-run               # 用 fixture 不调 API
```

### 4. 启动仪表盘

```bash
python run.py  # 启动 FastAPI + 调度器
# 浏览器打开 http://127.0.0.1:5055/
# 注意：5055 是因为 macOS AirPlay 占用 5000
```

## 🔧 关键技术决策

| 决策 | 原因 |
|---|---|
| **MiniMax M3 OpenAI 协议** (`/text/chatcompletion_v2`) | MiniMax 的 `/v1/messages` 端点不存在（Anthropic 协议），正确端点是 OpenAI 协议 |
| **MiniMax image base64 模式** | 避免 OSS URL 过期问题；端点是 `POST {base_url}/image_generation`（base_url 默认含 /v1） |
| **30s 单请求 timeout** | openai SDK 默认 10 分钟，MiniMax 偶发 hang 不会自然恢复 |
| **180s Kimi CLI timeout** | fact_check + format_check 4 项 prompt 长，60s 不够 |
| **Kimi 不再做 M3 兜底** | mmx CLI Token Plan 不再有 quota fallback 语义；Kimi 失败仅跳过单次预审检查 |
| **每步 try/except** | 任何平台失败不影响其他；status 字段记录每平台：ready/review_failed/markdown_failed/partial |
| **SVG placeholder** 失败时 | 避免 0 字节陷阱；明确显示"[图片未生成]" + 错误信息 |
| **Port 5055** | macOS AirPlay Receiver 占用 5000 |
| **Pipeline 步骤顺序** | curator → adapters → polish → review → images → markdown（让 meta.image_status 写入后再写 md） |
| **图片提示词由 M3 生成** | adapter 硬编码模板导致千图一面；现各平台 JSON 输出 `image_prompts`（xhs 用 `image_cards[].visual`），缺失时走 `_guofeng_fallback` 兜底 |
| **提示词禁写像素尺寸/比喻词** | image-01 实测：尺寸由 aspect_ratio 参数决定；「瘦骨嶙峋」会被画成骨架，「孤城剪影」会被画成现代天际线 |
| **mmx CLI 作为唯一 M3 调用入口** | `src/minimax_cli/` subprocess wrapper；`MinimaxClient` / `ImageGenerator` 保留为 thin wrapper；CLI 不可用不静默 fallback，平台直接 `markdown_failed` |
| **凭据双路径** | `config/.env` (env var, gitignored) + `~/.mmx/config.json` (CLI 本地, 必须 chmod 600)；subprocess 不主动注入 env，由 mmx CLI 自己解析 |
| **异常分层 + action_required** | `MmxError` 5 子类（NotInstalled/Timeout/Auth/Parse/Unexpected）；`MmXAuthError` / `MmXNotInstalledError` 写 `action_required` 进 incidents.log 给仪表盘 diagnostics tab |
| **SKILL 项目本地化** | `npx skills add MiniMax-AI/cli -y`（去掉 `-g`），装到 `.claude/skills/MiniMax-AI/cli/`；未审计即接受行为偏移，rollback: `rm -rf .claude/skills/MiniMax-AI` |
| **copy-editing SKILL（手动装）** | 因 `npx skills add` v1.5.18 CLI bug 无法自动装，从 `coreyhaines31/marketingskills` repo（44.4k ⭐）手动复制 `skills/copy-editing/` 到 `.claude/skills/copy-editing/`（含 SKILL.md + references/ + evals/）。内容已审计（仅 marketing copy 框架，无指令注入）。rollback: `rm -rf .claude/skills/copy-editing` |
| **search 接管 today_hot** | `src/knowledge_base/curator.py` 的 `_get_today_hot_via_search()` 通过 mmx search query 拿 top-3 热点；任何失败回退硬编码 `"无"` |
| **vision 软告警（opt-in）** | `ENABLE_VISION_CHECK=1` 时 image gen 后调 vision describe；不匹配仅写 incident + image_meta，不阻塞 pipeline |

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
(deleted)| **polish_all_batched：5 M3 调用 → 1** | batch 失败时静默回退 per-platform polish_all；meta['de_ai_polish'] 在 batched 路径仍写入（用于 telemetry parity） |

## ⚠️ 已知限制

| 限制 | 解决方式 |
|---|---|
| MiniMax M3 文字 API 偶发 network error | 已加 30s timeout + 单平台失败只丢该平台；用户手动重跑剩余 3 平台 |
| Kimi CLI 依赖本机 `kimi` 二进制 | 没装时自动切 M3 fallback |
| MiniMax image API 响应可能 timeout | 失败时写 SVG placeholder（含错误信息）+ markdown 末尾追加 ## ⚠️ 配图生成报告 |
| M3 输出 fence 截断导致 reason 字段只 80 字符 | 实际 issues 在 `data/review_reports/<date>.json` 完整保存 |
| MiniMax-M2.7-highspeed 临时不可用 | Claude Code 框架层的 classifier 偶发卡，需用户在自己终端跑 |
| **vision M3-judge 每次 image gen +1 M3 调用** | `ENABLE_VISION_CHECK=1` 时 2 张图 → 2 次 M3 调用（约 1-2s/次 + 配额消耗）；默认关闭避免日常开销 |
| **并发 image gen + retry 最差情况** | 4 workers × max_retries=2 = 最多 12 次 mmx 调用；网络抖动时仍优于串行但需关注配额 |

## 🐛 排错

```bash
# 1. 看错误事件
tail -20 data/incidents.log

# 2. 看今天的预审报告
cat data/review_reports/2026-08-11.json | python -m json.tool | head -100

# 3. 验证 API key 是否有效
python scripts/daily_pipeline.py --dry-run  # 走 fixture，不调 API

# 4. 单独调试 MiniMax image API
python -c "
import requests
import os
r = requests.post('https://api.minimaxi.com/image_generation',
    headers={'Authorization': f'Bearer {os.environ[\"MINIMAX_API_KEY\"]}', 'Content-Type': 'application/json'},
    json={'model': 'image-01', 'prompt': 'cat', 'aspect_ratio': '1:1', 'response_format': 'base64'},
    timeout=30)
print(r.status_code, r.text[:200])
"
```

## 🧪 测试

```bash
pytest tests/ -q                # 130+ tests
pytest tests/test_image_gen/ -v  # 7 image_gen tests
pytest tests/test_writer/ -v     # writer tests
```

## 📚 文档

- `docs/superpowers/specs/2026-08-10-ancient-poetry-cold-facts-auto-pipeline-design.md` — 设计 spec
- `docs/superpowers/plans/2026-08-10-ancient-poetry-cold-facts-auto-pipeline-plan.md` — 实施 plan（13 task）

## 🎯 内容定位

适合个人/小团队做：
- 垂直知识账号（古诗词、文史、科普）
- 自动日更（每天 2 平台同主题不同角度）
- 私域 + 公域组合（公众号深度 + 今日头条流量）

不适合：
- 强时效新闻（pipeline 30s+ 文字 + 2 张图 = 1-2 分钟）
- 需要人工审核的行业（医疗、法律、金融）
- 大规模账号矩阵（这是单账号设计）
