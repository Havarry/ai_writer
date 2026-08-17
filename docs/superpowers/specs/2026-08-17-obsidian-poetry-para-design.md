# Obsidian PARA 中国诗词知识库 — 设计 Spec

> 创建日期：2026-08-17
> 状态：草稿，待 review
> 维护者：wz

## 一、目的

为 wz 搭建一个**专业/教学级**的 Obsidian PARA 知识库，主题为中国古典诗词，服务三种并行业务场景：

1. **教学/讲解**（公众号「古诗词冷知识」、课堂释文）
2. **创作灵感**（诗词创作、书法、绘画意象库）
3. **亲子蒙学**（陪孩子读诗、启蒙、教材进度）

知识库需在"做事"和"沉淀知识"之间找到平衡，既能高效产出公众号文章，又能长期积累可复用的诗词知识网络。

---

## 二、范围

### 包含

- vault 目录结构（PARA 四区 + Templates + System + Attachments）
- 6 个知识轴（诗/词/曲/赋/文 + 诗人 + 主题 + 意象 + 典故 + 蒙学 + 技法）
- 每类笔记的 frontmatter schema
- MOC（Map of Content）三层结构与设计原则
- Templater 模板清单
- Dataview 查询库（常用查询集合）
- PARA 流转规则与维护 workflow
- 数据导入策略（基于 `chinese-poetry/chinese-poetry` 数据集）
- 备份与版本控制

### 不包含

- 实际数据导入脚本实现（实施阶段）
- 公众号文写作流程（已有 ai_writer pipeline）
- 视觉设计（图标、封面图） — v1 不做
- 多用户协作 — 单用户 vault
- 移动端适配 — 桌面优先
- 与 ai_writer pipeline 的数据双向同步 — 仅预留 frontmatter schema 兼容

---

## 三、目录结构

```
PoetryVault/
├── .obsidian/                          # Obsidian 配置（plugins 启用、模板路径等）
├── 00 Inbox/                           # PARA-P: 当下在做的事，未归档
│   ├── 2026-08-16 查李白写月诗清单.md    # 临时任务卡，14 天未推进自动归档
│   └── _MOC Inbox 处理流程.md
├── 01 Areas/                           # PARA-A: 持续经营的领域
│   ├── 公众号-古诗词冷知识/
│   │   ├── 已发布（Archives 子集）/
│   │   └── 选题清单（动态）/
│   ├── 诗词创作/
│   │   ├── 我的习作/
│   │   └── 灵感素材（moc → 02 Resources）/
│   └── 蒙学-陪孩子读诗/
│       ├── 教材进度（蒙学 80 首）/
│       └── 孩子反馈笔记/
├── 02 Resources/                       # PARA-R: 核心知识（结构化）
│   ├── _MOC 诗词总览.md                # 顶层 MOC（Map of Content）
│   ├── 诗/
│   │   ├── _MOC 诗.md
│   │   ├── 唐诗/
│   │   │   ├── _MOC 唐诗.md
│   │   │   ├── 五言古诗/
│   │   │   ├── 七言古诗/
│   │   │   ├── 五言律诗/
│   │   │   ├── 七言律诗/
│   │   │   └── 五言绝句 + 七言绝句/
│   │   ├── 宋诗/
│   │   └── 历代诗（先秦/汉/魏晋南北朝/元明清）/
│   ├── 词/
│   │   ├── _MOC 词.md
│   │   ├── 唐五代词/
│   │   └── 宋词/
│   │       ├── _MOC 宋词.md
│   │       ├── 婉约派/
│   │       ├── 豪放派/
│   │       └── 词牌（蝶恋花/水调歌头/...）/
│   ├── 曲/  赋/  文/  （楚辞/古文/骈文等）
│   ├── 诗人/
│   │   ├── _MOC 诗人索引.md            # A-Z 索引 + 时期索引
│   │   ├── 唐代/
│   │   │   ├── 李白/
│   │   │   │   ├── 李白.md            # 一位诗人一页（MOC 性质）
│   │   │   │   └── 作品（链接到 02 Resources/诗/...）/
│   │   │   ├── 杜甫/
│   │   │   └── ...
│   │   ├── 宋代/
│   │   └── 历代/
│   ├── 主题/
│   │   ├── _MOC 主题索引.md
│   │   ├── 月/  边塞/  送别/  思乡/  山水/  田园/  爱情/  ...
│   │   └── 节日（春节/中秋/七夕/重阳/...）/
│   ├── 意象/
│   │   ├── _MOC 意象库.md
│   │   ├── 自然（明月/孤舟/长亭/...）/
│   │   └── 人文（酒/剑/笙箫/...）/
│   ├── 典故/
│   │   ├── _MOC 典故库.md
│   │   └── 历史典故（鸿门宴/赤壁/...）/ 文学典故（烂柯/黄粱/...）/
│   ├── 蒙学/
│   │   ├── _MOC 蒙学 80 首.md          # 给家长用的
│   │   ├── 一年级（10 首）/
│   │   ├── 二年级（10 首）/
│   │   └── ...
│   └── 创作技法/
│       ├── _MOC 创作技法.md
│       ├── 格律（平仄/押韵/对仗）/
│       ├── 修辞（用典/比喻/借代/...）/
│       └── 词牌/曲牌/
├── 03 Archives/                        # PARA-X: 归档
│   ├── 已完成的项目（按年月）/
│   └── 历史笔记（早期收藏）/
├── 04 Templates/                       # Templater 模板源
│   ├── 诗.md   诗人.md   主题.md   意象.md
│   ├── 典故.md   蒙学单首.md   MOC.md
│   └── 公众号文.md   习作.md
├── 05 Attachments/                     # 图片/PDF（古画、字帖扫描）
└── 99 System/                          # 系统文件
    ├── _Dataview 查询库.md            # 收藏常用查询
    ├── _PARA 使用规范.md
    └── _Tag 体系.md
```

### 关键约定

- `_MOC` 前缀（`_`）— Obsidian 文件排序时下划线开头排最前，约定为 MOC 索引页
- Resources 内部六维度并存：诗（按体裁+朝代）、诗人（按朝代）、主题、意象、典故、蒙学、技法 — **同一首诗只在诗/人/主题其中一个轴下是"主页面"**，其余用双向链接
- Areas 里只放"动态产物"（公众号文章、习作、孩子进度）；知识性内容放 Resources
- Templates 与 System 分离：Templates 给 Templater 用，System 放规范文档

---

## 四、MOC 设计

### 三层结构

```
第 1 层：入口 MOC（导航用）
├─ 02 Resources/_MOC 诗词总览.md          ← 顶层：六轴全览
├─ 01 Areas/_MOC 我的创作领域.md          ← Areas 入口
└─ 02 Resources/诗/_MOC 诗.md              ← 单轴入口

第 2 层：分类 MOC（聚合用）
├─ 02 Resources/诗/唐诗/_MOC 唐诗.md       ← "诗"轴下"唐诗"切片
├─ 02 Resources/词/宋词/_MOC 宋词.md
├─ 02 Resources/诗人/_MOC 诗人索引.md      ← A-Z + 时期 + 流派三个视图
└─ 02 Resources/主题/_MOC 主题索引.md

第 3 层：节点 MOC（某一诗人/主题的"知识网络"）
├─ 02 Resources/诗人/李白/李白.md          ← 李白这一节点
├─ 02 Resources/主题/月/_MOC 月.md        ← "月"主题下所有作品+研究
└─ 02 Resources/意象/明月/_MOC 明月意象.md
```

### MOC 设计原则

1. 顶层 MOC 永远只有 5-7 个，互相之间双向链接，不下钻
2. 节点 MOC 是"主页面"（如李白.md），内含 Dataview 查询 + 双向链接 + 自己的研究
3. **诗作页（如《静夜思.md》）只放原文 + 100 字简评 + 关键赏析要点**；深度内容放在主题/诗人的 MOC 里，避免重复

---

## 五、双向链接规则

### 链接类型

| 链接类型 | 语法 | 出现在哪里 |
|---|---|---|
| 嵌入 wikilink | `[[李白]]` | 文本流、frontmatter（被 backlink 索引）|
| 嵌入段落 | `[[李白#月诗研究]]` | 精确跳到某节点 |
| 嵌入整页 | `![[李白]]` | 当前页内嵌一段（少用）|
| 标签 | `#诗/唐诗` | 全文搜索 + Dataview 聚合 |

### frontmatter 用例

```yaml
author: "[[李白]]"                          # wikilink，便于 Dataview 字符串匹配
themes: ["[[主题/月]]", "[[主题/思乡]]"]      # 多主题，数组
imagery: ["[[意象/明月]]"]                   # 意象清单
related: ["[[主题/月/_MOC 月]]"]              # 横向链接
```

### 主页面 vs 引用页

- **主页面**（如李白.md、月/_MOC 月.md）：包含 Dataview 聚合 + 手工研究专题
- **引用页**（如静夜思.md、主题/月/月下诗列表）：只放事实 + 简评 + 双向 link

---

## 六、Frontmatter Schema

### 通用字段（所有笔记都有）

```yaml
type: <诗|词|曲|赋|文|诗人|主题|意象|典故|蒙学|技法|Areas|Project|MOC|Template>
id: <唯一 slug, 用于 Dataview JOIN>
title: <展示标题>
created: <YYYY-MM-DD>
updated: <YYYY-MM-DD>
tags: [<tag1>, <tag2>]
status: <未读|已读|精读|已讲解|草稿|已完成|已归档>
difficulty: <蒙学-低|蒙学-中|进阶|研究级>
sources:
  - <原始数据来源 URL / 引用书名>
```

### 诗/词/曲（作品页）

```yaml
type: 诗                    # 或 词/曲
id: tang-libai-jingyesi
title: 静夜思
author: "[[李白]]"           # wikilink
dynasty: 唐
form: 五言绝句              # 律/绝/古风/词牌/曲牌
themes:                     # 多主题
  - "[[主题/月]]"
  - "[[主题/思乡]]"
imagery:                    # 意象清单
  - "[[意象/明月]]"
  - "[[意象/霜]]"
allusions: []               # 典故清单
rhyme: [-ang]               # 韵部（创作用）
meter_verified: true        # 平仄已校验
related:                    # 同主题/同诗人的横向 link
  - "[[主题/月/_MOC 月]]"
sources:
  - "[[chinese-poetry]] 全唐诗"
```

### 诗人/词人页

```yaml
type: 诗人
id: poet-libai
title: 李白
dynasty: 唐
birth_death: "701-762"
forms: [诗, 赋, 词]
style_tags: [浪漫主义, 道家, 豪放]
related_poets:
  - "[[杜甫]]"
  - "[[王维]]"
  - "[[苏轼]]"
sources:
  - 新唐书·李白传
  - 瞿蜕园《李白集校注》
```

### 主题/意象/典故页

```yaml
type: 主题                    # 或 意象/典故
id: theme-yue
title: 月
category: 主题                # 主题/意象/典故
aliases: [月亮, 月华, 蟾宫]   # 中文别名，便于 search
related_poets: [李白, 苏轼, 李煜]
cultural_meanings: [思乡, 团圆, 孤独, 永恒]
sources:
  - 闻一多《唐诗杂论》
  - 钱钟书《管锥编》
```

### MOC 索引页

```yaml
type: MOC
id: moc-poetry-overview
title: 诗词总览
level: 顶层                  # 顶层/分类/节点
scope: 全部                  # 全部/诗/词/唐诗/李白/月
```

---

## 七、Tag 体系

### 状态类（machine-actionable）

```
#status/未读      #status/已读      #status/精读      #status/已讲解
#status/已完成    #status/草稿      #status/已归档
```

### 维度类（cross-axis filter）

```
#axis/诗  #axis/词  #axis/曲  #axis/赋  #axis/文
#axis/诗人  #axis/主题  #axis/意象  #axis/典故  #axis/技法
```

### 朝代类（filter）

```
#dynasty/先秦  #dynasty/汉  #dynasty/魏晋  #dynasty/南北朝
#dynasty/唐  #dynasty/宋  #dynasty/元  #dynasty/明  #dynasty/清
```

### 用途类（filter，对接 Areas）

```
#use/教学  #use/创作  #use/蒙学  #use/研究
```

### 优先级（个人）

```
#priority/high  #priority/medium  #priority/low
```

### 使用规则

- **frontmatter 的 `tags` 字段是主战场**，便于 Dataview 聚合
- 内文里的 `#tag` 只用于临时标注（如批注时打的 #todo）
- 一个笔记的 tags 控制在 **3-7 个**，多了反而失去信号
- Tag 不重复 frontmatter 已有字段（不写 `#author/李白`，已用 `author` 字段）

---

## 八、Templates 与 Dataview

### Templater 模板清单（`04 Templates/`）

```
├── 诗.md             # type:诗
├── 词.md             # type:词
├── 曲.md
├── 诗人.md
├── 主题.md
├── 意象.md
├── 典故.md
├── MOC.md            # MOC 索引页
├── 蒙学单首.md       # 蒙学专用，含难度分级
├── 公众号文.md       # Areas 公众号
├── 习作.md           # Areas 创作
├── 孩子笔记.md       # Areas 蒙学-陪读
└── Inbox 速记.md     # Inbox 快速捕获
```

模板核心：frontmatter 全 schema + Dataview 查询占位符 + 必要段落（"一句话赏析"等）的引导文字。

### Dataview 查询库（`99 System/_Dataview 查询库.md`）

常用查询分组：

```dataview
# 所有含"月"的作品
LIST
FROM "02 Resources"
WHERE contains(themes, "[[主题/月]]")

# 李白所有七言绝句
TABLE id, title
FROM "02 Resources/诗"
WHERE author = "[[李白]]" AND form = "七言绝句"

# 蒙学一年级 10 首（按难度筛）
LIST
FROM "02 Resources"
WHERE difficulty = "蒙学-低"
SORT id ASC

# 状态为"精读"的所有笔记
LIST
FROM "02 Resources"
WHERE status = "精读"

# 本周创建的笔记
LIST
FROM ""
WHERE file.cday >= date(today) - dur(7 days)
```

---

## 九、PARA 流转规则

### 流转图

```
                          ┌────────────────────────┐
                          │ 00 Inbox（速记）        │
                          │ 14 天未动 → 自动归档    │
                          └────────────┬───────────┘
                                       │
              ┌────────────────────────┼─────────────────────────┐
              ▼                        ▼                         ▼
    ┌─────────────────┐      ┌──────────────────┐     ┌──────────────────┐
    │ 01 Areas         │      │ 02 Resources     │     │ 03 Archives      │
    │ (持续经营的领域)  │      │ (沉淀的知识)      │     │ (已完成/历史)     │
    └────────┬─────────┘      └────────┬─────────┘     └────────┬─────────┘
             │                         │                        ▲
             │   ┌─────────────────────┘                        │
             │   │  Areas 项目结束                              │
             └───┴─────────────────────────────────────────────┘
```

### Inbox 处理 SOP（每周一次，5 分钟）

1. 打开 `00 Inbox/`
2. 看每个文件 mtime，>14 天的考虑归档（用户确认放宽到 14 天，原为 7 天）
3. 性质判定：
   - 是不是要做的项目？→ 移到 `01 Areas/<对应领域>/`
   - 是不是查询到的新知识？→ 移到 `02 Resources/<对应维度>/`
   - 已经过期/失效？→ 直接移到 `03 Archives/历史笔记/`
4. 在原位置建一个 `00 Inbox/_MOC Inbox 处理流程.md` 写时间戳 checklist

---

## 十、数据导入策略

### 数据源

**`chinese-poetry/chinese-poetry`**（GitHub 49K+ ⭐）
- 5.5 万首唐诗、2.2 万宋词、26 万宋诗
- 1.4 万唐宋诗人、1564 宋代词人
- 诗经 305 首、楚辞 19 篇、论语、四书五经、元曲、曹操集
- 全部 JSON 格式 + SQLite

### 下载与存放

```bash
cd ~/Documents/ObsidianVault/PoetryVault
mkdir -p .sources && cd .sources
git clone --depth 1 https://github.com/chinese-poetry/chinese-poetry.git
```

### 导入策略（不全量）

| 数据集 | 体量 | 策略 |
|---|---|---|
| 全唐诗（5.5 万）| 大 | 导入作者主页 + 名篇 1000 首（自动按点赞/选本筛）|
| 全宋词（2.2 万）| 中 | 全部导入（数量可控），按词牌聚合 |
| 全宋诗（26 万）| 极大 | **不导入**，仅作者主页 + 选本 |
| 诗经/楚辞/论语/四书 | 小 | 全部导入 |
| 元曲 | 中 | 全部导入 |
| 蒙学（千家诗/蒙求）| 小 | 全部导入，标记 `difficulty: 蒙学-低` |

### 原则

- **必入**：作者主页 + 选本代表作品（唐诗三百首、宋词三百首、千家诗、蒙学）
- **可选入**：研究某位诗人时，按需追加
- **不入**：宋诗 26 万首（仅留作者主页）

### 导入流程

1. `scripts/import_poetry.py` — 读 chinese-poetry JSON，按朝代/作者/体裁分流，输出 markdown 到 `02 Resources` 对应目录
2. `scripts/build_mocs.py` — 扫描已导入的诗人列表，自动建诗人主页；扫描已导入的诗作，按朝代/体裁/主题建 MOC 索引页
3. 命名规范：`<朝代>-<作者拼音首字母>-<标题拼音>.md`

---

## 十一、维护 Workflow

### 周一：Inbox 处理（5 分钟）

按 §九 Inbox SOP 处理。

### 周二/四/六：精读（每天 15 分钟，共 45 分钟/周）

每周精读 **3 首**（用户确认，原为周 1 首）。

1. 打开 Dataview 查询"未读 + 蒙学-低"的前 5 首
2. 选 1 首读完
3. 更新 frontmatter `status: 精读`
4. 在主题/诗人的 MOC 加一条研究条目

### 周五：MOC 更新（10 分钟）

1. 看本周新增的诗作/笔记
2. 在对应 MOC 里手工 link 一遍（Dataview 自动聚合是基础，但**手工排序的"研究专题"段才是灵魂**）
3. 检查哪些 MOC 的 Dataview 查询失败（rename 或路径变了需要修）

### 月末：归档（10 分钟）

1. 检查 Areas 里有没有已完成但没归档的项目
2. 检查 Resources 里有没有"已读但再也不会看"的笔记 → 移到 Archives
3. 检查 Inbox 是否有>30 天的"僵尸"笔记 → 强制归档

---

## 十二、备份与版本控制

```
~/Documents/ObsidianVault/
├── .obsidian/      # 配置（gitignore，机器特定）
├── 00 Inbox/
├── 01 Areas/
├── 02 Resources/
├── 03 Archives/
├── 04 Templates/
├── 05 Attachments/
├── 99 System/
└── .sources/       # 原始数据（gitignore）
```

- vault 整体进 git（不包含 `.obsidian/` 和 `.sources/`）
- 每月打一个 tag（如 `v2026-08-31`）方便回滚
- 附件（PDF/图片）单独存 `05 Attachments/`，不散落到笔记目录

---

## 十三、依赖（Obsidian Plugins）

**必需插件**（PARA + 文学专用栈）：

| 插件 | 用途 |
|---|---|
| **Dataview** | MOC 主体、跨笔记聚合查询 |
| **Templater** | 模板化创建笔记（frontmatter + 内容骨架）|
| **Calendar** | 时间轴视图（按日/周看 Inbox 与新增笔记）|
| **Projects** | 看板视图（按 status / area 看板切换）|
| **Tag Wrangler** | 大规模 tag 管理（重命名/合并/批量）|
| **Natural Language Dates** | 中文原生日期支持（如 `[[2026年8月17日]]`）|

启用策略：全部启用，统一在 `.obsidian/app.json` 配置。

---

## 十四、成功标准

1. ✅ vault 目录结构按 §三 完整建立
2. ✅ Templates 中 12 个模板全部可用
3. ✅ chinese-poetry 数据导入按 §十 策略完成（必入项）
4. ✅ 顶层 MOC + 至少 5 个分类 MOC + 至少 10 个诗人主页节点 MOC
5. ✅ Dataview 查询库可用，至少 10 个常用查询
6. ✅ 完整 README 放在 vault 根目录，说明使用规范
7. ✅ git 初始化完成，第一次 tag（如 `v0.1.0-bootstrap`）

---

## 十五、开放问题

1. 与 ai_writer pipeline 的关系 — v1 不做双向同步。后续可考虑：vault 笔记直接被 pipeline 消费作为种子（已通过 `id` + `verified: true` 字段预留接口）。
2. 蒙学 80 首选目 — v1 先用千家诗 + 小学语文课本目录，后续根据孩子进度调整。
3. 公众号文章是否进 vault — 是，放 `01 Areas/公众号-古诗词冷知识/`，与 ai_writer 的 `output/<date>/` 通过 git 双向同步（不在 v1 范围）。

---

## 附录 A：相关决策日志

| 决策 | 用户选择 | 日期 |
|---|---|---|
| 规模 | 专业/教学级（5000+ 首）| 2026-08-17 |
| 场景 | 教学 + 创作 + 蒙学（多选）| 2026-08-17 |
| 数据源 | chinese-poetry/chinese-poetry | 2026-08-17 |
| Vault 位置 | ~/Documents/ObsidianVault/PoetryVault | 2026-08-17 |
| 插件栈 | PARA + 文学专用（6 件）| 2026-08-17 |
| PARA 方案 | 语义化 PARA（方案 B）| 2026-08-17 |
| 诗作页深度 | 100 字简评 + 关键赏析要点 | 2026-08-17 |
| Dataview 作 MOC 主体 | 接受 | 2026-08-17 |
| Inbox 归档期限 | 14 天 | 2026-08-17 |
| 数据导入策略 | 不全量，先作者主页 + 选本 | 2026-08-17 |
| 精读频率 | 周 3 首 | 2026-08-17 |
