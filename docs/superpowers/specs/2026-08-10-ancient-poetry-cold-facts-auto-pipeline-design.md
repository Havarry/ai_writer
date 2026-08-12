# 古诗词冷知识自动生产与多平台适配系统 - 设计文档

- **日期**：2026-08-10
- **作者**：brainstorming session
- **目标读者**：实现者（人 + Agent）
- **状态**：设计稿（待用户审阅）

## 1. 目标与范围

### 1.1 一句话目标

搭建一个本地运行的 Python 系统，每天从"古诗词冷知识"知识库选 1 个主题，**生成 5 份按平台格式定制的图文内容**（公众号/小红书/头条/知乎/抖音），经过**去 AI 味**处理和 **Kimi CLI 预审**，落到本地文件，由人工手动复制发布到 5 个平台。

### 1.2 范围内（IN SCOPE）

- 古诗词冷知识（公领域素材）的知识库构建、AI 自动采集、AI 抽检
- 每天自动策展（结合近 7 天网络热点）
- 5 平台格式适配器（每平台独立配图与文案风格）
- 去 AI 味的两步法处理
- Kimi CLI 预审（敏感词 / AI 味 / 事实 / 格式 4 项）
- 本地 Web 仪表盘（预览、一键复制、问题高亮、状态全量详情）
- 本机 Mac/Windows 持续运行（FastAPI + APScheduler）

### 1.3 范围外（OUT OF SCOPE）

- **不**自动发布到任何平台（用户手动复制粘贴）
- **不**做账号管理、cookie 管理、平台 API 授权
- **不**做跨平台账号矩阵调度
- **不**做内容变现、流量分析、AB 测试
- **不**做语音/音乐生成（M3 + 图片 + 文字已覆盖核心需求；语音/音乐预留接口，不在 v1 实现）
- **不**做多用户/团队协作

### 1.4 成功标准

- 每天 8:00 自动产出 1 个主题 + 5 份平台定制内容 + 13 张配图 + Kimi 预审报告
- 端到端耗时 < 15 分钟（含 13 张图生成）
- Kimi 预审 4 项全通过率 ≥ 80%（不通过也产出，由人工决定）
- AI 味评分 < 0.1（Kimi 0-1 打分）
- 用户在仪表盘 1 眼能看出"今天能发什么"和"哪里要改"

## 2. 核心约束

| 维度 | 决定 | 原因 |
|---|---|---|
| 自动化程度 | **半自动**：AI 生成 + 人工分发 | 避免封号、保留人工判断 |
| 运行环境 | 本机 Mac/Windows 持续运行 | 零云成本、零运维 |
| 技术栈 | Python 3.12+ + MiniMax-M3（Anthropic 兼容 API） + FastAPI + APScheduler | 与项目名 `ai_writer` 一致；用户已选 M3 |
| 预算 | 完全免费 | 起步阶段；本机运行 + 官方 API 按量付费 |
| 内容质量 | 去 AI 味强制 | 头条 2024 起对 AI 全自动内容有扣分机制 |
| 合规策略 | Kimi CLI 预审 4 项全检查 + 仪表盘高亮 + 人工决定 | 跨模型预审能避免自审盲点 |
| 平台账号 | 用户已拥有 5 个账号 | 同步起跑 |
| 节奏 | 每天 1 个主题，5 份平台格式 | 避免单账号高频被识别为机刷 |
| 安全 | `.env` + `.gitignore` + 不在对话中传 key | 防止泄露 |

## 3. 系统架构

### 3.1 模块结构

```
ai_writer/
├── src/
│   ├── knowledge_base/        # 模块 1：知识库
│   │   ├── seeds/             # 原始素材（按诗人/朝代组织）
│   │   ├── harvester.py       # AI 自动从公领域采集 seeds
│   │   ├── sampler.py         # AI 抽检（10 选 3 验证）
│   │   ├── curator.py         # 每天选主题（结合热点）
│   │   └── verifier.py        # 事实核查（维基/百度/中华诗词网）
│   │
│   ├── writer/                # 模块 2：内容生成
│   │   ├── prompts/           # 按平台拆分的 prompt 模板（YAML）
│   │   ├── de_ai_polish.py    # 去 AI 味两步法
│   │   └── platforms/         # 5 平台格式适配器
│   │       ├── base.py        # 抽象基类
│   │       ├── wechat.py      # 公众号
│   │       ├── xiaohongshu.py # 小红书
│   │       ├── toutiao.py     # 头条
│   │       ├── zhihu.py       # 知乎
│   │       └── douyin.py      # 抖音
│   │
│   ├── image_gen/             # 模块 3：图片生成
│   │   ├── generator.py       # MiniMax 图片模型封装
│   │   └── styles/            # 5 套平台专属风格
│   │
│   ├── reviewer/              # 模块 4：Kimi CLI 预审
│   │   ├── kimi_client.py     # subprocess 封装（调本地 kimi）
│   │   ├── prompts/
│   │   │   ├── sensitivity.txt
│   │   │   ├── ai_flavor.txt
│   │   │   ├── fact_check.txt
│   │   │   └── format_check.txt
│   │   └── reviewer.py        # 并行调 4 项，输出 JSON 报告
│   │
│   ├── app.py                 # 模块 5：FastAPI 仪表盘
│   ├── scheduler.py           # 模块 6：APScheduler 调度
│   ├── minimax_client.py      # 统一 M3 客户端（文字）
│   └── utils/                 # 重试、路径、incident log
│
├── config/
│   ├── .env.example           # 真实格式示例
│   ├── .env                   # gitignore
│   ├── prompts/               # 所有 prompt 模板
│   └── seeds.example.json     # 示例 seeds
│
├── data/                      # gitignore
│   ├── articles.db            # SQLite
│   ├── seeds.json             # 已采集的 seeds
│   ├── review_reports/        # 每日预审报告
│   └── incidents.log          # 错误日志
│
├── output/                    # gitignore
│   └── 2026-08-10/
│       ├── wechat.md
│       ├── xiaohongshu.md
│       ├── toutiao.md
│       ├── zhihu.md
│       ├── douyin.md
│       └── images/            # 当日 13 张图
│
├── tests/
├── docs/
├── .gitignore
├── requirements.txt
└── README.md
```

### 3.2 数据流

```
[08:00 daily_job 触发]
         ↓
[1] curator.pick_seed()
    ├─ 读 data/seeds.json（已 verified）
    ├─ 拉近 7 天热点（微博热搜/知乎热榜）
    ├─ 排除最近 60 天已写主题
    └─ 选 1 个主题 + 建议调性
         ↓
[2] verifier.check(seed)
    ├─ 并行调 维基 / 百度 / 中华诗词网
    └─ 输出 {pass, issues[]}
         ↓
[3] 5 平台并行生成（asyncio.gather）
    ├─ writer/platforms/wechat.py    (学术, 1500-3000字)
    ├─ writer/platforms/xiaohongshu.py (脑洞, 9图+200-500字)
    ├─ writer/platforms/toutiao.py   (脑洞, 1图+300-500字)
    ├─ writer/platforms/zhihu.py     (学术, 1图+800-1500字)
    └─ writer/platforms/douyin.py    (脑洞, 1图+50-100字)
         ↓
[4] de_ai_polish.polish_all(5 篇)
    ├─ Step 1: 黑名单短语检测
    └─ Step 2: M3 上下文改写
         ↓
[5] image_gen.generate_all(13 张图)
    ├─ 小红书 9 张 3:4
    ├─ 公众号 1 张 900×500
    ├─ 头条 1 张 1080×720
    ├─ 知乎 1 张 1200×800
    └─ 抖音 1 张 1080×1920
         ↓
[6] reviewer.run_kimi_check(5 篇)
    ├─ 敏感词 (parallel)
    ├─ AI 味 (parallel)
    ├─ 事实核查 (parallel)
    └─ 格式合规 (parallel)
         ↓
[7] 落到 output/<日期>/
    ├─ 5 个 .md 文件
    ├─ images/ 目录
    └─ data/review_reports/<日期>.json
         ↓
[8] SQLite 写记录
    └─ data/articles.db
         ↓
[仪表盘刷新 / 下次人工查看]
```

### 3.3 关键设计决策

- **5 平台共享 1 个主题**：避免每平台选不同主题导致"同一天讲 5 个不相关的事"的违和感
- **双调性系统**：每平台固定调性（学术/脑洞），平台适配器内部把"同主题"渲染成"不同调性"
- **每平台独立配图**：13 张图保证视觉差异化（小红书尤其需要 9 图）
- **跨模型预审**：用 Kimi 预审 M3 生成的内容，跨模型能有效避免"自审盲点"
- **仪表盘为唯一交互界面**：CLI 命令只用于启动和 dry-run

## 4. 关键算法与数据契约

### 4.1 Seed 数据结构

```json
{
  "id": "poem_0017",
  "poem_title": "静夜思",
  "poem_author": "李白",
  "poem_dynasty": "唐",
  "poem_content": "床前明月光，疑是地上霜。举头望明月，低头思故乡。",
  "cold_fact_brief": "'床'不是卧具，是胡床（坐具），唐代人坐胡床赏月",
  "cold_fact_detail": "胡床由西域传入，类似今天的马扎。1982 年考古发现的唐代胡床实物显示其高度约 50cm，使用时垂足而坐，与现代坐具不同。多数学者据此推断李白诗中'床前'实为坐于胡床赏月，并非卧床。",
  "source_urls": ["https://...", "https://..."],
  "verified": true,
  "verification_date": "2026-08-10",
  "tags": ["李白", "唐诗", "月", "思乡"],
  "tone_options": ["学术", "脑洞"],
  "suggested_visual": "月光下的胡床，人坐姿赏月",
  "created_at": "2026-08-10T08:00:00Z"
}
```

### 4.2 平台适配器接口

```python
class BasePlatformAdapter:
    def render(self, seed: Seed, tone: Tone, today_hot: str) -> PlatformContent:
        """同步返回：调 M3 生成内容"""
    
    def validate(self, content: PlatformContent) -> ValidationResult:
        """校验标题字数、正文长度、tag 数量"""
    
    def to_markdown(self, content: PlatformContent) -> str:
        """转成可读 markdown（含图片引用）"""

@dataclass
class PlatformContent:
    platform: str           # 'wechat' / 'xiaohongshu' / ...
    title: str
    body: str
    tags: list[str]
    image_prompts: list[str]   # 喂给图片生成
    meta: dict                 # 平台特殊字段
```

### 4.3 5 平台格式约束

| 平台 | 标题 | 正文 | 图片 | 调性 |
|---|---|---|---|---|
| 公众号 | 16-25 字 | 1500-3000 字 | 1 题图(900×500) + 3-5 正文图 | 学术 |
| 小红书 | ≤20 字 + emoji | 200-500 字 | 9 张 (1242×1660, 3:4) | 脑洞 |
| 头条 | ≤30 字 | 300-500 字 | 1 封面 (1080×720) | 脑洞 |
| 知乎 | 30-50 字 | 800-1500 字 | 1 插图 (1200×800) | 学术 |
| 抖音 | ≤15 字 | 50-100 字 | 1 首图 (1080×1920) | 脑洞 |

### 4.4 Kimi 预审返回格式

```json
{
  "date": "2026-08-10",
  "seed_id": "poem_0017",
  "platforms": {
    "wechat": {
      "sensitivity": {"pass": true, "issues": []},
      "ai_flavor": {"pass": false, "score": 0.18, "issues": [
        {"location": "第2段第3句", "phrase": "值得注意的是", "suggestion": "删除"}
      ]},
      "fact_check": {"pass": true, "issues": []},
      "format_check": {"pass": true, "issues": []}
    },
    "xiaohongshu": {...},
    ...
  }
}
```

## 5. 错误处理与可观测性

### 5.1 重试 + 软降级

`utils/retry.py` 装饰器：
- max_attempts=3，backoff=[2, 4, 8] 秒
- retryable: RateLimit, Timeout, Network, APITemporary
- 不可重试: AuthError, ContentPolicyViolation

降级矩阵：

| 组件失败 | 降级行为 |
|---|---|
| curator | 选最近 30 天最久没写过的主题，仪表盘 ⚠️ |
| verifier | 跳过核查，标 ⚠️"未做事实核查" |
| 单平台生成 | 跳过该平台，标 ❌ |
| 单风格配图 | 用默认古风水墨兜底图 |
| Kimi CLI 不可用 | 跳过预审，标 ⚠️"未预审" |
| 整个进程崩溃 | 仪表盘顶部红条，手动重跑 |

所有失败写 `data/incidents.log`：`{timestamp, module, error_type, retries, final_state}`。

### 5.2 仪表盘 3 Tab

**Tab 1：今日**（默认）
- 5 平台卡片：✅/⚠️/❌ + 4 项预审分 + 配图数 + 字符数
- 展开：完整文本 + Kimi 问题高亮 + 配图缩略图
- 一键复制按钮

**Tab 2：历史**
- 日历视图，点日期看详情

**Tab 3：详情/诊断**
- 最近 10 次执行全量日志（按模块折叠）
- 每个 API 调用的耗时、token 数、成本估算
- `incidents.log` 列表

## 6. 调度与运行模式

```python
# scheduler.py
def daily_job():
    run_pipeline(date=date.today())

if __name__ == "__main__":
    scheduler = BackgroundScheduler()
    scheduler.add_job(daily_job, 'cron', hour=8, minute=0)
    scheduler.start()
    uvicorn.run(app, host="127.0.0.1", port=5000)
```

**手动触发**：
- 仪表盘"立即生成今日"按钮
- `python daily.py` 跑今日
- `python daily.py --date=2026-08-11 --platforms=wechat --dry-run`（dry-run 模式：不调 API，跑 fixture）

**入口**：
- `python run.py` 启动仪表盘 + 调度器
- 浏览器打开 `http://127.0.0.1:5000`

## 7. 测试策略

`tests/` 只对**纯函数**做单测，不 mock 外部 API：

| 测试文件 | 目标函数 | 测什么 |
|---|---|---|
| test_curator.py | pick_seed | 排除已写过、热点加权、verified 过滤 |
| test_verifier.py | parse_wiki_response | 解析容错 |
| test_reviewer.py | parse_kimi_response | 非 JSON/字段缺失兜底 |
| test_platforms.py | 各平台 validate() | 标题字数、正文长度、tag 数量 |
| test_paths.py | daily_dir | 跨日切换、retry 后缀 |
| test_de_ai_polish.py | detect_ai_phrases | 黑名单短语识别、位置标注 |

**集成验证**：`python daily.py --dry-run` 端到端跑（不调 API）。

## 8. 配置与安全

- `config/.env.example` 入 git（含字段说明）
- `config/.env` 不入 git（真实 key）
- 所有 prompt 入 `config/prompts/`，方便后续改
- `config/seeds.example.json` 入 git

**`.gitignore`**（双重保险）：
```
.env
data/articles.db
data/seeds.json
data/review_reports/
data/incidents.log
output/
__pycache__/
.venv/
```

**API key 处理原则**：
- 实现阶段要求用户直接把新 key 写到本地 `.env`，**不**通过对话传递
- 用户在 brainstorming 期间粘贴的旧 key `sk-cp-7ey...` 已被标记为需轮换

## 9. 实施顺序

1. 项目骨架（目录、.gitignore、requirements、FastAPI 跑通）
2. MiniMax 客户端（M3 文字）
3. Kimi CLI 客户端（subprocess 封装）
4. 知识库采集器 + 抽检（先跑出 50 条 seeds）
5. 策展器（含热点融合）
6. 5 平台适配器（先公众号一个端到端）
7. 去 AI 味两步法
8. Kimi 预审 4 项
9. 配图生成
10. 仪表盘 UI（FastAPI + 简单 HTML/JS）
11. 调度器
12. 集成 dry-run

## 10. 待定 / 后续

以下不在 v1 范围，记录备查：

- 语音/音乐生成（M3 提供能力，预留 `audio_gen/` 目录，不实现）
- 多账号矩阵（v1 单账号）
- 跨平台数据回流分析
- 私域沉淀（公众号粉丝引流到企业微信）
- 知识库来源扩展（接入豆瓣/微博话题）

## 11. 风险与对策

| 风险 | 影响 | 对策 |
|---|---|---|
| M3 编造诗名/作者/朝代 | 严重（误导读者） | 事实核查 + Kimi 再核 + seeds.json 锁原始内容 |
| AI 味过重被平台降权 | 中 | 两步法 + Kimi 评分 < 0.1 |
| 单平台封号 | 高 | 软降级只跳过该平台 |
| Kimi CLI 不可用 | 中 | 跳过预审，仪表盘明示 |
| API key 泄露 | 严重 | .env + .gitignore + 不在对话传 key |
| 热点 API 不可用（微博/知乎） | 中 | 降级为"不结合热点，纯随机选题"；记录 incident |
| 13 张图成本失控 | 中 | 仪表盘显示当日成本估算，超阈值告警 |

## 12. 用户确认的逐节答复（历史记录）

1. 自动化程度：半自动
2. 运行环境：本机 Mac/Windows
3. 技术栈：Python + MiniMax-M3
4. 知识库来源：全 AI 自动 + 抽检 + 热点结合
5. 冷知识调性：双调性（学术/脑洞）按平台区分
6. 配图：每平台独立（13 张/天）
7. 事实核查：权威站（维基/百度/中华诗词网）
8. 平台账号：5 个都有
9. 月预算：完全免费
10. 合规：标记 + 推送（不直接拒绝，不自动重写）
11. 方案选型：本地 Web 仪表盘
12. 错误处理：3 次重试 + 软降级
13. 可观测性：全量详情
14. 测试：核心纯函数单测
15. API key：.env + 严格 gitignore

---

> **下一步**：用户审阅本 spec。审阅通过后调用 `superpowers:writing-plans` skill 写实现计划。
