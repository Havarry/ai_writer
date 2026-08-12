# Auto Pipeline — Examples

## Example 1: 跑今日完整 pipeline

```bash
cd /Users/wz/Documents/iFun/github/ai_writer
source .venv/bin/activate
python scripts/daily_pipeline.py
```

**预期输出**：
```
=== 古诗词冷知识图文每日生产 ===
日期: 2026-08-11
参数: platforms=all, no_images=False, no_review=False, dry_run=False, seed_id=None

--- summary ---
seed: poem_lps_horse - 凉州词 (唐·王翰)
cold_fact: 葡萄和葡萄酒是张骞通西域后才传入中原的
platforms: ['wechat', 'xiaohongshu', 'toutiao', 'zhihu', 'douyin']

=== 输出文件 ===
  wechat.md            7963 bytes
  xiaohongshu.md       2947 bytes
  toutiao.md           1647 bytes
  zhihu.md             3370 bytes
  douyin.md             810 bytes
  images/  13 张 (13 张真图)
```

## Example 2: 跑指定日期 + 只 2 个平台

```bash
python scripts/daily_pipeline.py --date 2026-08-09 --platforms wechat,zhihu
```

## Example 3: 快速跑（不调图片 API，只文字）

```bash
python scripts/daily_pipeline.py --no-images
```

**输出**：
- 5 篇 markdown ✅
- 0 张图（节省 5-8 分钟）
- Kimi 预审 ✅

## Example 4: 测试模式（不调任何 API）

```bash
python scripts/daily_pipeline.py --dry-run
```

**输出**：
- 5 篇 markdown（用 fake content，2000 字符 "x"）
- 0 张图
- 0 预审
- 用于测试代码逻辑

## Example 5: 强制使用某个 seed

```bash
python scripts/daily_pipeline.py --seed-id poem_lps_horse
```

**当 curator 选过其他主题，但你需要专门为某 seed 重跑时用**。

## Example 6: 排错场景

### 场景 1: 脚本 hang
```bash
# 检查残留进程
ps aux | grep -E "rerun_today|python.*pipeline" | grep -v grep

# kill
pkill -f "rerun_today" 2>/dev/null
pkill -f "python.*pipeline" 2>/dev/null

# 重跑
python scripts/daily_pipeline.py
```

### 场景 2: 图片全失败
```bash
# 看具体错误
tail -20 data/incidents.log | grep image

# 直接测图片 API
python -c "
import requests, os
r = requests.post('https://api.minimaxi.com/image_generation',
    headers={'Authorization': f'Bearer {os.environ[\"MINIMAX_API_KEY\"]}', 'Content-Type': 'application/json'},
    json={'model': 'image-01', 'prompt': 'cat', 'aspect_ratio': '1:1', 'response_format': 'base64'},
    timeout=30)
print(r.status_code, r.text[:200])
"
```

### 场景 3: Kimi 额度耗尽（自动 fallback M3）
正常跑就行 — `Reviewer` 自动检测 Kimi 配额错（"rate limit"/"quota"/"402" 等关键字）切到 MiniMax M3 fallback。

## Example 7: 重跑今天 Kimi 预审（不重跑 pipeline）

```bash
python scripts/kimi_review_only.py
```

只跑 Kimi/M3 预审（4 项 × N 平台），不调 M3 文字或 MiniMax 图片。快。

## Example 8: 补生成单个平台

```bash
# 单补小红书
python scripts/render_xiaohongshu.py
```

如果之前某平台 M3 文字 API 失败，只重跑那一个。
