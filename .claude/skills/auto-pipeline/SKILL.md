---
name: auto-pipeline
description: 跑古诗词冷知识图文每日生产 pipeline。生成 5 平台（公众号/小红书/头条/知乎/抖音）的图文 + 13 张图 + Kimi/M3 预审。Use when user says "跑 pipeline" / "跑今日" / "重新生成" / "run pipeline" / "今日内容".
---

# Auto Pipeline Skill

## 用途

一键跑 `ai_writer` 项目的完整内容生产流水线，输出 5 平台图文 + 13 张配图 + Kimi/M3 预审报告。

## 何时调用

- 用户说"跑 pipeline"、"跑今日"、"今日内容"、"重新生成"、"补图"
- 用户给日期"跑 2026-08-15"
- 用户给平台"只跑小红书 + 知乎"
- 用户说"快速跑一遍不要图"

## 工作流

### Step 1: 检查环境

```bash
cd /Users/wz/Documents/iFun/github/ai_writer
source .venv/bin/activate
ls config/.env   # 确认 API key 存在
```

如果 `.env` 不存在或没 `MINIMAX_API_KEY`，**停下来告诉用户**写 key。

### Step 2: 跑 pipeline

**首选命令**（无参数 = 跑今天 5 平台 + 图片 + 预审）：

```bash
python scripts/daily_pipeline.py
```

**带参数**：

```bash
# 用户说"快速跑一遍"（不调图片 API，只文字）
python scripts/daily_pipeline.py --no-images

# 用户说"只跑小红书 + 知乎"
python scripts/daily_pipeline.py --platforms xiaohongshu,zhihu

# 用户说"跑指定日期"
python scripts/daily_pipeline.py --date 2026-08-15

# 用户说"测试一下不要真 API"
python scripts/daily_pipeline.py --dry-run

# 用户说"强制用某个 seed"
python scripts/daily_pipeline.py --seed-id poem_lps_horse
```

### Step 3: 看结果

```bash
# 1. 列出输出文件
ls -la output/$(date +%Y-%m-%d)/

# 2. 看 Kimi 预审报告
cat data/review_reports/$(date +%Y-%m-%d).json | python -m json.tool | head -80

# 3. 看 incidents
tail -20 data/incidents.log
```

### Step 4: 给用户最终交付清单

按以下模板回复：

```
=== 今天（YYYY-MM-DD）已生成 ===
主题：<seed 诗名>（<朝代>·<作者>）
冷知识：<cold_fact_brief>

5 平台 + 13 张图：
  📱 公众号  1 张  wechat.md (X chars) [真图/占位]
  📕 小红书  9 张  xiaohongshu.md (X chars) [状态]
  📰 头条    1 张  toutiao.md (X chars) [状态]
  🔵 知乎    1 张  zhihu.md (X chars) [状态]
  🎵 抖音    1 张  douyin.md (X chars) [状态]

Kimi 预审: pass=X / fail=X
需修复 issues:
  - 平台X: 5 处 fact_check（"某表述无史据"）
  - 平台Y: 3 处 ai_flavor（"值得一提"等套话）
```

## 常见参数组合速查

| 用户说 | 命令 |
|---|---|
| "跑今日" | `python scripts/daily_pipeline.py` |
| "快速跑（无图）" | `python scripts/daily_pipeline.py --no-images` |
| "只跑头条" | `python scripts/daily_pipeline.py --platforms toutiao` |
| "跑指定日期" | `python scripts/daily_pipeline.py --date YYYY-MM-DD` |
| "测试不真 API" | `python scripts/daily_pipeline.py --dry-run` |
| "Kimi 跑不动了用 M3" | 正常命令即可（Kimi 不可用自动切 M3） |
| "重跑今天 Kimi 复审" | `python scripts/kimi_review_only.py` |

## 排错

如果用户说"卡了"或脚本 hang：

1. 检查 `ps aux | grep "rerun_today\|pipeline"` 是否有残留进程
2. `pkill -f "rerun_today" 2>/dev/null`
3. 重跑
4. 30s 单请求 timeout 已经在 minimax_client.py 里，60s 在 image_gen 里，180s 在 kimi_client 里

## 关键文件位置

- `scripts/daily_pipeline.py` — 主入口
- `src/pipeline.py` — pipeline 实现
- `src/minimax_client.py` — M3 客户端（30s timeout）
- `src/image_gen/generator.py` — 图片生成（base64 模式）
- `src/reviewer/reviewer.py` — Kimi 预审（带 M3 fallback）
- `config/prompts/` — 5 平台 + 4 预审的 prompt 模板
- `data/seeds.json` — 种子库（12+ 条古诗词 verified 知识）
- `CLAUDE.md` — 项目说明
