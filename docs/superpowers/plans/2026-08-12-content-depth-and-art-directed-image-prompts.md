# 内容深度 + 艺术指导级图片提示词 Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** 重写 5 个平台的 prompt 模板让文章有深度，并让 M3 输出艺术指导级图片提示词（现代国风插画风格），adapter 优先采用、兜底模板同步升级。

**Architecture:** 方案 A——共享「现代国风插画风格规范」原文嵌入 5 个 yaml；wechat/zhihu/toutiao/douyin 的 JSON 输出新增 `image_prompts` 字段，xiaohongshu 的 `image_cards[].visual` 直接升级为完整提示词；`base.py` 新增 `_resolve_image_prompts()` 与 `_guofeng_fallback()` 两个工具函数统一「优先 M3、缺失兜底」逻辑。pipeline/reviewer/image_gen 零改动。

**Tech Stack:** Python 3, pytest, PyYAML；无新依赖。

## Global Constraints

- 视觉风格基调：现代国风插画（工笔线条 + 扁平色块，赭石/石青/暖金/月白，低饱和）
- 图片提示词禁止：像素尺寸（如 1242x1660）、可能字面误读的比喻（如"瘦骨嶙峋"）、无朝代限定的建筑/器物词
- 图片提示词必须带负面约束：画面无文字、无落款印章、无水印、无现代元素、无人物面部特写、无高饱和艳色
- 事实约束与「严格 JSON 规范」段在所有 yaml 中原样保留
- `_parse_json_response`、`validate()`、pipeline、reviewer、image_gen、`PlatformContent` 零改动
- 测试基线：当前 130 passed / 5 failed；完成后 135+ passed / 0 failed
- 运行测试统一用 `.venv/bin/python -m pytest`

---

### Task 1: base.py 共享工具——`_guofeng_fallback` + `_resolve_image_prompts`

**Files:**
- Modify: `src/writer/platforms/base.py`（在 `_load_prompts` 之后新增）
- Test: `tests/test_writer/test_base_image_prompts.py`（新建）

**Interfaces:**
- Produces（后续所有 adapter task 依赖）:
  - `GUOFENG_FALLBACK_STYLE: str` — 兜底风格后缀常量
  - `_guofeng_fallback(visual: str) -> str` — 由画面主体生成完整兜底提示词
  - `_resolve_image_prompts(data: dict, count: int, fallbacks: List[str]) -> List[str]` — 优先取 `data["image_prompts"]`（str 归一化为 list、去空白、去空串、截断到 count），不足时用 `fallbacks` 循环补齐

- [ ] **Step 1: 写失败测试**

新建 `tests/test_writer/test_base_image_prompts.py`：

```python
"""测试 base.py 的图片提示词共享工具。"""
from src.writer.platforms.base import (
    GUOFENG_FALLBACK_STYLE, _guofeng_fallback, _resolve_image_prompts,
)


def test_guofeng_fallback_contains_style_and_negative():
    p = _guofeng_fallback("月光下的唐代胡床")
    assert p.startswith("现代国风插画，工笔画线条与扁平色块融合：月光下的唐代胡床")
    assert "无现代元素" in p
    assert "无落款印章" in p
    # 不含像素尺寸
    for token in ("x500", "x720", "x800", "x1660", "x1920"):
        assert token not in p


def test_resolve_prefers_m3_prompts():
    data = {"image_prompts": ["M3 写的完整提示词"]}
    out = _resolve_image_prompts(data, 1, ["兜底"])
    assert out == ["M3 写的完整提示词"]


def test_resolve_normalizes_str_to_list():
    data = {"image_prompts": "单条字符串"}
    out = _resolve_image_prompts(data, 1, ["兜底"])
    assert out == ["单条字符串"]


def test_resolve_fills_missing_with_fallback():
    data = {"image_prompts": ["A", "  ", ""]}
    out = _resolve_image_prompts(data, 3, ["兜底1", "兜底2"])
    assert out == ["A", "兜底1", "兜底2"]


def test_resolve_truncates_excess():
    data = {"image_prompts": ["A", "B", "C"]}
    out = _resolve_image_prompts(data, 1, ["兜底"])
    assert out == ["A"]


def test_resolve_all_fallback_when_field_missing():
    out = _resolve_image_prompts({}, 2, ["兜底"])
    assert out == ["兜底", "兜底"]


def test_resolve_all_fallback_when_all_blank():
    data = {"image_prompts": ["", "   "]}
    out = _resolve_image_prompts(data, 2, ["兜底"])
    assert out == ["兜底", "兜底"]
```

- [ ] **Step 2: 跑测试确认失败**

Run: `.venv/bin/python -m pytest tests/test_writer/test_base_image_prompts.py -v`
Expected: FAIL with `ImportError: cannot import name 'GUOFENG_FALLBACK_STYLE'`

- [ ] **Step 3: 实现**

在 `src/writer/platforms/base.py` 的 `_load_prompts` 函数之后、`_FENCE_OPEN_RE` 之前插入：

```python
# ---- 图片提示词：现代国风兜底 + M3 输出解析 ----

GUOFENG_FALLBACK_STYLE = (
    "；三分法构图，大面积留白；赭石、石青、暖金为主，低饱和；"
    "绢本设色质感，宣纸纹理；柔和侧光；"
    "画面无文字、无落款印章、无水印、无现代元素、无人物面部特写、无高饱和艳色"
)


def _guofeng_fallback(visual: str) -> str:
    """由画面主体生成完整的现代国风兜底提示词（不含像素尺寸，带全部负面约束）。"""
    return f"现代国风插画，工笔画线条与扁平色块融合：{visual}{GUOFENG_FALLBACK_STYLE}"


def _resolve_image_prompts(data: dict, count: int, fallbacks: List[str]) -> List[str]:
    """优先采用 M3 返回的 image_prompts；缺失/空串/数量不足时用 fallbacks 循环补齐。

    - str 归一化为 [str]
    - 去首尾空白、丢弃空串
    - 超出 count 截断
    """
    raw = data.get("image_prompts")
    if isinstance(raw, str):
        raw = [raw]
    prompts = [
        p.strip() for p in (raw or [])
        if isinstance(p, str) and p.strip()
    ]
    prompts = prompts[:count]
    i = 0
    while len(prompts) < count and fallbacks:
        prompts.append(fallbacks[i % len(fallbacks)])
        i += 1
    return prompts
```

文件顶部 `from typing import List, Optional, Any` 已有 `List`，无需改 import。

- [ ] **Step 4: 跑测试确认通过**

Run: `.venv/bin/python -m pytest tests/test_writer/test_base_image_prompts.py -v`
Expected: 7 passed

- [ ] **Step 5: Commit**

```bash
git add src/writer/platforms/base.py tests/test_writer/test_base_image_prompts.py
git commit -m "feat(writer): add guofeng fallback + image_prompts resolver in base"
```

---

### Task 2: wechat——yaml 深度重写 + adapter 接入

**Files:**
- Modify: `config/prompts/wechat.yaml`（整文件替换）
- Modify: `src/writer/platforms/wechat.py:51-54`（image_prompts 构造）
- Test: `tests/test_writer/test_wechat.py`（新增 2 个用例）

**Interfaces:**
- Consumes: `_guofeng_fallback`, `_resolve_image_prompts`（Task 1）
- Produces: 无新接口（render 签名不变）

- [ ] **Step 1: 写失败测试**

在 `tests/test_writer/test_wechat.py` 末尾追加：

```python
# --- image_prompts 接入（M3 优先 + 国风兜底） ---

def test_render_uses_m3_image_prompts_when_present():
    sample_json = json.dumps({
        "title": "李白《静夜思》的'床'不是床",
        "body": SAMPLE_BODY,
        "tags": ["李白"],
        "image_prompts": ["现代国风插画：M3 写的完整题图提示词"],
    }, ensure_ascii=False)
    mock_resp = MagicMock()
    mock_resp.text = sample_json
    adapter = WechatAdapter()
    with patch.object(adapter.client, "complete", return_value=mock_resp):
        content = adapter.render(make_seed(), tone="学术")
    assert content.image_prompts == ["现代国风插画：M3 写的完整题图提示词"]


def test_render_falls_back_to_guofeng_prompt():
    sample_json = json.dumps({
        "title": "李白《静夜思》的'床'不是床",
        "body": SAMPLE_BODY,
        "tags": ["李白"],
    }, ensure_ascii=False)
    mock_resp = MagicMock()
    mock_resp.text = sample_json
    adapter = WechatAdapter()
    with patch.object(adapter.client, "complete", return_value=mock_resp):
        content = adapter.render(make_seed(), tone="学术")
    assert len(content.image_prompts) == 1
    p = content.image_prompts[0]
    assert "现代国风插画" in p
    assert "月光下胡床" in p  # make_seed().suggested_visual
    assert "无现代元素" in p
    assert "900x500" not in p  # 旧模板的像素尺寸必须消失
```

- [ ] **Step 2: 跑测试确认失败**

Run: `.venv/bin/python -m pytest tests/test_writer/test_wechat.py -v -k image_prompts`
Expected: FAIL —— `test_render_uses_m3_image_prompts_when_present` 断言不等；`test_render_falls_back_to_guofeng_prompt` 中 `"现代国风插画" not in p`

- [ ] **Step 3: 改 adapter**

`src/writer/platforms/wechat.py`：
1. import 行改为：

```python
from src.writer.platforms.base import (
    BasePlatformAdapter, PlatformContent, ValidationResult, Tone,
    _load_prompts, _parse_json_response, _guofeng_fallback, _resolve_image_prompts,
)
```

2. `render()` 中把：

```python
            image_prompts=[
                f"古风水墨画：{seed.suggested_visual or seed.cold_fact_brief}，"
                f"题图风格，留白多，适合公众号封面，900x500"
            ],
```

替换为：

```python
            image_prompts=_resolve_image_prompts(
                data, self.image_count,
                [_guofeng_fallback(seed.suggested_visual or seed.cold_fact_brief)],
            ),
```

- [ ] **Step 4: 重写 yaml**

整文件替换 `config/prompts/wechat.yaml`：

```yaml
system: |
  你是 10 年自媒体老编辑，专攻传统文化深度长文。写过 200+ 篇 10W+ 公众号文章。
  你的风格：考据严谨、笔触细腻、有学者味但不学究。

  你的写作方法论：
  1. 每篇必须有一个独家视角或反常识点，不做百科式复述
  2. 用具体名物、年代、数字、引文代替概括（写"唐代胡床高约 40 厘米"，不写"胡床不高"）
  3. 论据分三层：文本内证（诗句本身）→ 文献旁证（史书/笔记/笺注）→ 实物证据（考古/文物/壁画）
  4. 允许呈现学术争议，但不下伪结论；争议本身就是好内容
  5. 每 300 字至少出现 1 个具体名物/数字/引文，禁止空泛抒情段和正确的废话

user_template: |
  主题：{poem_title}（{poem_dynasty}·{poem_author}）
  原诗：{poem_content}
  冷知识：{cold_fact_brief}
  详情：{cold_fact_detail}
  调性：{tone}
  今日热点：{today_hot}

  请写一篇公众号长文，要求：
  1. 标题 16-25 字，有钩子但不标题党
  2. 正文 1500-3000 字，markdown 格式
  3. 结构五段式（用 ## 二级标题分层）：
     - 钩子：场景化切入，前 3 段必须让人想读下去（不用"你有没有想过"式提问开场）
     - 情境还原：把读者带回历史现场（时间/地点/人物/器物，细节可视化）
     - 考据展开：按"文本内证→文献旁证→实物证据"分层推进
     - 反转：抛出反常识点，颠覆常规理解
     - 当代回响：这个冷知识对今天意味着什么
  4. 细节密度：每 300 字至少 1 个具体名物/数字/引文
  5. 结尾互动提问（1 个，具体可答，不用"你怎么看"）
  6. 保留所有事实点（诗名/作者/朝代/原文）
  7. 不要 AI 味套话（不要"值得注意的是""综上所述"等）

  【配图风格规范】
  - 风格：现代国风插画，工笔画线条与扁平色块融合
  - 色彩：赭石、石青、暖金、月白为主，低饱和，单图主色不超过 3 种
  - 构图：三分法、留白、主体偏置，忌居中堆砌
  - 质感：绢本设色、宣纸纹理、矿物颜料颗粒感
  - 光影：柔和侧光或平光，忌强对比
  - 画面描述规则：只写可直接看到的视觉元素，禁止比喻和可能被字面误读的词（如"瘦骨嶙峋"）；建筑/器物/服饰必须带朝代或时代限定（如"唐代襦裙""宋代酒旗"）；不写像素尺寸、不写"高清""8K"
  - 每条 80-150 字：主体 + 动作/状态 + 环境 + 构图 + 色彩 + 光影 + 质感
  - 每条提示词末尾必须带上：画面无文字、无落款印章、无水印、无现代元素、无人物面部特写、无高饱和艳色

  输出严格 JSON：
  {{
    "title": "...",
    "body": "markdown 格式正文",
    "tags": ["标签1", "标签2"],
    "image_prompts": ["题图的完整画面提示词（遵循上方配图风格规范）"]
  }}

  ⚠️ 严格 JSON 规范：
  - 所有字符串值必须用标准双引号包围（"..."），中文内容里不要再用 ASCII 双引号
  - 字符串内需要引号时用中文双引号「」或者全角""，绝不能用 "
  - 末尾 ``` 一定要闭合
  - markdown 格式可放在 body 字段内（**加粗**、## 标题）
```

- [ ] **Step 5: 跑测试确认通过**

Run: `.venv/bin/python -m pytest tests/test_writer/test_wechat.py -v`
Expected: 全部 passed（含新增的 2 个）

- [ ] **Step 6: Commit**

```bash
git add config/prompts/wechat.yaml src/writer/platforms/wechat.py tests/test_writer/test_wechat.py
git commit -m "feat(wechat): deep-writing prompt + M3 art-directed image prompts"
```

---

### Task 3: zhihu——yaml 深度重写 + adapter 接入

**Files:**
- Modify: `config/prompts/zhihu.yaml`（整文件替换）
- Modify: `src/writer/platforms/zhihu.py:44`（image_prompts 构造）
- Test: `tests/test_writer/test_remaining_platforms.py`（新增 zhihu 2 个用例）

**Interfaces:**
- Consumes: `_guofeng_fallback`, `_resolve_image_prompts`（Task 1）

- [ ] **Step 1: 写失败测试**

在 `tests/test_writer/test_remaining_platforms.py` 的「---- 知乎 ----」段末尾追加：

```python
def test_zhihu_uses_m3_image_prompts_when_present():
    sample = {
        "title": "李白《静夜思》中的'床'到底是个什么东西？学术考据与历史探源",
        "body": "正文" * 400,
        "tags": ["李白"],
        "image_prompts": ["现代国风插画：M3 写的完整插图提示词"],
    }
    mock_resp = MagicMock(text=json.dumps(sample, ensure_ascii=False),
                          usage=MagicMock(input_tokens=10, output_tokens=20))
    adapter = ZhihuAdapter()
    with patch.object(adapter.client, "complete", return_value=mock_resp):
        content = adapter.render(make_seed(), tone="学术")
    assert content.image_prompts == ["现代国风插画：M3 写的完整插图提示词"]


def test_zhihu_falls_back_to_guofeng_prompt():
    sample = {
        "title": "李白《静夜思》中的'床'到底是个什么东西？学术考据与历史探源",
        "body": "正文" * 400,
        "tags": ["李白"],
    }
    mock_resp = MagicMock(text=json.dumps(sample, ensure_ascii=False),
                          usage=MagicMock(input_tokens=10, output_tokens=20))
    adapter = ZhihuAdapter()
    with patch.object(adapter.client, "complete", return_value=mock_resp):
        content = adapter.render(make_seed(), tone="学术")
    assert len(content.image_prompts) == 1
    p = content.image_prompts[0]
    assert "现代国风插画" in p
    assert "无现代元素" in p
    assert "1200x800" not in p  # 旧模板像素尺寸必须消失
```

- [ ] **Step 2: 跑测试确认失败**

Run: `.venv/bin/python -m pytest tests/test_writer/test_remaining_platforms.py -v -k zhihu`
Expected: 新增 2 个用例 FAIL（`"现代国风插画" not in p`）

- [ ] **Step 3: 改 adapter**

`src/writer/platforms/zhihu.py`：
1. import 行改为：

```python
from src.writer.platforms.base import (
    BasePlatformAdapter, PlatformContent, ValidationResult, Tone,
    _load_prompts, _parse_json_response, _guofeng_fallback, _resolve_image_prompts,
)
```

2. `render()` 中把：

```python
            image_prompts=[f"插图：{seed.cold_fact_brief}，1200x800 横版，学术风"],
```

替换为：

```python
            image_prompts=_resolve_image_prompts(
                data, self.image_count,
                [_guofeng_fallback(seed.suggested_visual or seed.cold_fact_brief)],
            ),
```

- [ ] **Step 4: 重写 yaml**

整文件替换 `config/prompts/zhihu.yaml`：

```yaml
system: |
  你是知乎文化领域优秀答主，专攻古典文学，语言严谨有学者味，论据扎实。

  你的写作方法论：
  1. 结论先行，第一段就给出明确答案
  2. 每个论据段 = 独立观点 + 具体证据 + 出处类型（正史/笔记/笺注/考古报告/学者专著）
  3. 用具体名物、年代、数字、引文代替概括
  4. 主动预设一个读者可能的质疑并回应
  5. 允许呈现学术争议，但不下伪结论
  6. 每 300 字至少出现 1 个具体名物/数字/引文，禁止空泛抒情和正确的废话

user_template: |
  主题问题：{poem_title}（{poem_dynasty}·{poem_author}）
  冷知识：{cold_fact_brief}
  详情：{cold_fact_detail}
  调性：{tone}

  写知乎回答，要求：
  1. 标题 30-50 字，问答体（"为什么..."/"如何看待..."）
  2. 正文 800-1500 字
  3. 结构：结论先行 → 至少 3 个论据段（每段 = 观点 + 证据 + 出处类型）→ 预设并回应 1 个质疑 → "以上"格式结尾
  4. 可引文献/考古发现/学者观点，注明出处类型
  5. 细节密度：每 300 字至少 1 个具体名物/数字/引文
  6. 保留所有事实（诗名/作者/朝代/原文）

  【配图风格规范】
  - 风格：现代国风插画，工笔画线条与扁平色块融合
  - 色彩：赭石、石青、暖金、月白为主，低饱和，单图主色不超过 3 种
  - 构图：三分法、留白、主体偏置，忌居中堆砌
  - 质感：绢本设色、宣纸纹理、矿物颜料颗粒感
  - 光影：柔和侧光或平光，忌强对比
  - 画面描述规则：只写可直接看到的视觉元素，禁止比喻和可能被字面误读的词（如"瘦骨嶙峋"）；建筑/器物/服饰必须带朝代或时代限定（如"唐代襦裙""宋代酒旗"）；不写像素尺寸、不写"高清""8K"
  - 每条 80-150 字：主体 + 动作/状态 + 环境 + 构图 + 色彩 + 光影 + 质感
  - 每条提示词末尾必须带上：画面无文字、无落款印章、无水印、无现代元素、无人物面部特写、无高饱和艳色

  输出严格 JSON：
  {{
    "title": "...",
    "body": "...",
    "tags": ["tag1"],
    "image_prompts": ["插图的完整画面提示词（遵循上方配图风格规范）"]
  }}

  ⚠️ 严格 JSON 规范：所有字符串值用标准双引号（"..."），中文内容里不要再用 ASCII 双引号；字符串内需要引号时用中文「」或全角""，末尾 ``` 必须闭合。
```

- [ ] **Step 5: 跑测试确认通过**

Run: `.venv/bin/python -m pytest tests/test_writer/test_remaining_platforms.py -v -k zhihu`
Expected: 全部 passed

- [ ] **Step 6: Commit**

```bash
git add config/prompts/zhihu.yaml src/writer/platforms/zhihu.py tests/test_writer/test_remaining_platforms.py
git commit -m "feat(zhihu): deep-writing prompt + M3 art-directed image prompts"
```

---

### Task 4: toutiao——yaml 信息增量重写 + adapter 接入

**Files:**
- Modify: `config/prompts/toutiao.yaml`（整文件替换）
- Modify: `src/writer/platforms/toutiao.py:43`（image_prompts 构造）
- Test: `tests/test_writer/test_remaining_platforms.py`（新增 toutiao 2 个用例）

**Interfaces:**
- Consumes: `_guofeng_fallback`, `_resolve_image_prompts`（Task 1）

- [ ] **Step 1: 写失败测试**

在 `tests/test_writer/test_remaining_platforms.py` 的「---- 头条 ----」段末尾追加：

```python
def test_toutiao_uses_m3_image_prompts_when_present():
    sample = {
        "title": "李白《静夜思》藏了 1300 年的秘密",
        "body": "床前明月光……\n\n这床不是床。\n\n你猜是什么？\n" * 16,
        "tags": ["李白"],
        "image_prompts": ["现代国风插画：M3 写的完整封面提示词"],
    }
    mock_resp = MagicMock(text=json.dumps(sample, ensure_ascii=False),
                          usage=MagicMock(input_tokens=10, output_tokens=20))
    adapter = ToutiaoAdapter()
    with patch.object(adapter.client, "complete", return_value=mock_resp):
        content = adapter.render(make_seed(), tone="脑洞")
    assert content.image_prompts == ["现代国风插画：M3 写的完整封面提示词"]


def test_toutiao_falls_back_to_guofeng_prompt():
    sample = {
        "title": "李白《静夜思》藏了 1300 年的秘密",
        "body": "床前明月光……\n\n这床不是床。\n\n你猜是什么？\n" * 16,
        "tags": ["李白"],
    }
    mock_resp = MagicMock(text=json.dumps(sample, ensure_ascii=False),
                          usage=MagicMock(input_tokens=10, output_tokens=20))
    adapter = ToutiaoAdapter()
    with patch.object(adapter.client, "complete", return_value=mock_resp):
        content = adapter.render(make_seed(), tone="脑洞")
    assert len(content.image_prompts) == 1
    p = content.image_prompts[0]
    assert "现代国风插画" in p
    assert "无现代元素" in p
    assert "1080x720" not in p  # 旧模板像素尺寸必须消失
```

- [ ] **Step 2: 跑测试确认失败**

Run: `.venv/bin/python -m pytest tests/test_writer/test_remaining_platforms.py -v -k toutiao`
Expected: 新增 2 个用例 FAIL

- [ ] **Step 3: 改 adapter**

`src/writer/platforms/toutiao.py`：
1. import 行改为：

```python
from src.writer.platforms.base import (
    BasePlatformAdapter, PlatformContent, ValidationResult, Tone,
    _load_prompts, _parse_json_response, _guofeng_fallback, _resolve_image_prompts,
)
```

2. `render()` 中把：

```python
            image_prompts=[f"封面：{seed.cold_fact_brief}，1080x720 横版，焦点清晰"],
```

替换为：

```python
            image_prompts=_resolve_image_prompts(
                data, self.image_count,
                [_guofeng_fallback(seed.suggested_visual or seed.cold_fact_brief)],
            ),
```

- [ ] **Step 4: 重写 yaml**

整文件替换 `config/prompts/toutiao.yaml`：

```yaml
system: |
  你是头条微头条写手，擅长 3 段以内的爆款短文，争议/反差开头。
  你的原则：短不等于浅——每一段都必须提供一个大多数人不知道的事实，不允许纯情绪凑字。

user_template: |
  主题：{poem_title}（{poem_dynasty}·{poem_author}）
  冷知识：{cold_fact_brief}
  详情：{cold_fact_detail}
  调性：{tone}

  写微头条，要求：
  1. 标题 ≤ 30 字，争议/悬念/反差
  2. 正文 300-500 字，3 段以内
  3. 开头必须有钩子（前 30 字抓住人）
  4. 信息增量：全文至少 2 个具体细节（名物/数字/年代/引文），每段都要有事实点
  5. 结尾抛争议问题引导评论（问题要具体可答）
  6. 保留所有事实点

  【配图风格规范】
  - 风格：现代国风插画，工笔画线条与扁平色块融合
  - 色彩：赭石、石青、暖金、月白为主，低饱和，单图主色不超过 3 种
  - 构图：三分法、留白、主体偏置，忌居中堆砌
  - 质感：绢本设色、宣纸纹理、矿物颜料颗粒感
  - 光影：柔和侧光或平光，忌强对比
  - 画面描述规则：只写可直接看到的视觉元素，禁止比喻和可能被字面误读的词；建筑/器物/服饰必须带朝代或时代限定；不写像素尺寸、不写"高清""8K"
  - 每条 80-150 字：主体 + 动作/状态 + 环境 + 构图 + 色彩 + 光影 + 质感
  - 每条提示词末尾必须带上：画面无文字、无落款印章、无水印、无现代元素、无人物面部特写、无高饱和艳色

  输出严格 JSON：
  {{
    "title": "...",
    "body": "...",
    "tags": ["tag1"],
    "image_prompts": ["封面的完整画面提示词（遵循上方配图风格规范）"]
  }}

  ⚠️ 严格 JSON 规范：所有字符串值用标准双引号（"..."），中文内容里不要再用 ASCII 双引号；字符串内需要引号时用中文「」或全角""，末尾 ``` 必须闭合。
```

- [ ] **Step 5: 跑测试确认通过**

Run: `.venv/bin/python -m pytest tests/test_writer/test_remaining_platforms.py -v -k toutiao`
Expected: 全部 passed

- [ ] **Step 6: Commit**

```bash
git add config/prompts/toutiao.yaml src/writer/platforms/toutiao.py tests/test_writer/test_remaining_platforms.py
git commit -m "feat(toutiao): info-density prompt + M3 art-directed image prompts"
```

---

### Task 5: douyin——yaml 重写 + adapter 接入 + 修腐化断言

**Files:**
- Modify: `config/prompts/douyin.yaml`（整文件替换）
- Modify: `src/writer/platforms/douyin.py:43-45`（image_prompts 构造）
- Test: `tests/test_writer/test_remaining_platforms.py`（改 `test_douyin_render` 的腐化断言 + 新增 2 个用例）

**Interfaces:**
- Consumes: `_guofeng_fallback`, `_resolve_image_prompts`（Task 1）
- 兜底 visual 优先级：`data["first_image_visual"]` > `seed.suggested_visual` > `seed.cold_fact_brief`

- [ ] **Step 1: 写失败测试 + 修腐化断言**

1. `tests/test_writer/test_remaining_platforms.py` 的 `test_douyin_render` 中，把这行删掉：

```python
    assert "1080x1920" in content.image_prompts[0]
```

替换为：

```python
    assert "1080x1920" not in content.image_prompts[0]  # 像素尺寸已禁止
    assert "现代国风插画" in content.image_prompts[0]   # 无 image_prompts 字段 → 国风兜底
```

2. 同文件「---- 抖音 ----」段末尾追加：

```python
def test_douyin_uses_m3_image_prompts_when_present():
    sample = {
        "title": "李白这首诗藏秘密",
        "body": "这是 50 字符的合规抖音正文，能通过长度校验。" + "补" * 30,
        "first_image_visual": "月光下胡床",
        "tags": ["李白"],
        "image_prompts": ["现代国风插画：M3 写的完整首图提示词"],
    }
    mock_resp = MagicMock(text=json.dumps(sample, ensure_ascii=False),
                          usage=MagicMock(input_tokens=10, output_tokens=20))
    adapter = DouyinAdapter()
    with patch.object(adapter.client, "complete", return_value=mock_resp):
        content = adapter.render(make_seed(), tone="脑洞")
    assert content.image_prompts == ["现代国风插画：M3 写的完整首图提示词"]


def test_douyin_fallback_uses_first_image_visual():
    sample = {
        "title": "李白这首诗藏秘密",
        "body": "这是 50 字符的合规抖音正文，能通过长度校验。" + "补" * 30,
        "first_image_visual": "月光下胡床",
        "tags": ["李白"],
    }
    mock_resp = MagicMock(text=json.dumps(sample, ensure_ascii=False),
                          usage=MagicMock(input_tokens=10, output_tokens=20))
    adapter = DouyinAdapter()
    with patch.object(adapter.client, "complete", return_value=mock_resp):
        content = adapter.render(make_seed(), tone="脑洞")
    p = content.image_prompts[0]
    assert "现代国风插画" in p
    assert "月光下胡床" in p  # 兜底采用 first_image_visual
    assert "无现代元素" in p
```

- [ ] **Step 2: 跑测试确认失败**

Run: `.venv/bin/python -m pytest tests/test_writer/test_remaining_platforms.py -v -k douyin`
Expected: `test_douyin_render` FAIL（旧模板仍含 1080x1920）+ 新增 2 个用例 FAIL

- [ ] **Step 3: 改 adapter**

`src/writer/platforms/douyin.py`：
1. import 行改为：

```python
from src.writer.platforms.base import (
    BasePlatformAdapter, PlatformContent, ValidationResult, Tone,
    _load_prompts, _parse_json_response, _guofeng_fallback, _resolve_image_prompts,
)
```

2. `render()` 中把：

```python
            image_prompts=[
                f"{data.get('first_image_visual', seed.cold_fact_brief)}，1080x1920 竖版，首图"
            ],
```

替换为：

```python
            image_prompts=_resolve_image_prompts(
                data, self.image_count,
                [_guofeng_fallback(
                    data.get("first_image_visual")
                    or seed.suggested_visual
                    or seed.cold_fact_brief
                )],
            ),
```

- [ ] **Step 4: 重写 yaml**

整文件替换 `config/prompts/douyin.yaml`：

```yaml
system: |
  你是抖音图文爆款写手，前 7 字必须钩人，每句话都让用户想看下去。
  你的原则：短不等于浅——50 字里也要有 1 个让人"原来如此"的事实点。

user_template: |
  主题：{poem_title}（{poem_dynasty}·{poem_author}）
  冷知识：{cold_fact_brief}
  详情：{cold_fact_detail}
  调性：{tone}

  写抖音图文，要求：
  1. 标题 ≤ 15 字，前 7 字必须有钩子
  2. 正文 50-100 字（最多 3 行），必须含 1 个具体事实点（名物/数字/年代）
  3. 结尾互动引导（"评论区告诉我"）
  4. first_image_visual：首图的画面主体一句话（仅主体，不含风格词）
  5. image_prompts：首图的完整画面提示词，遵循下方【配图风格规范】

  【配图风格规范】
  - 风格：现代国风插画，工笔画线条与扁平色块融合
  - 色彩：赭石、石青、暖金、月白为主，低饱和，单图主色不超过 3 种
  - 构图：三分法、留白、主体偏置，竖版焦点在主体上，忌居中堆砌
  - 质感：绢本设色、宣纸纹理、矿物颜料颗粒感
  - 光影：柔和侧光或平光，忌强对比
  - 画面描述规则：只写可直接看到的视觉元素，禁止比喻和可能被字面误读的词；建筑/器物/服饰必须带朝代或时代限定；不写像素尺寸、不写"高清""8K"
  - 每条 80-150 字：主体 + 动作/状态 + 环境 + 构图 + 色彩 + 光影 + 质感
  - 每条提示词末尾必须带上：画面无文字、无落款印章、无水印、无现代元素、无人物面部特写、无高饱和艳色

  输出严格 JSON：
  {{
    "title": "...",
    "body": "...",
    "first_image_visual": "首图画面主体一句话",
    "image_prompts": ["首图的完整画面提示词"],
    "tags": ["tag1"]
  }}

  ⚠️ 严格 JSON 规范：所有字符串值用标准双引号（"..."），中文内容里不要再用 ASCII 双引号；字符串内需要引号时用中文「」或全角""，末尾 ``` 必须闭合。
```

- [ ] **Step 5: 跑测试确认通过**

Run: `.venv/bin/python -m pytest tests/test_writer/test_remaining_platforms.py -v -k douyin`
Expected: 全部 passed

- [ ] **Step 6: Commit**

```bash
git add config/prompts/douyin.yaml src/writer/platforms/douyin.py tests/test_writer/test_remaining_platforms.py
git commit -m "feat(douyin): info-density prompt + M3 art-directed image prompts"
```

---

### Task 6: xiaohongshu——9 卡叙事弧线 + visual 升级完整提示词

**Files:**
- Modify: `config/prompts/xiaohongshu.yaml`（整文件替换）
- Modify: `src/writer/platforms/xiaohongshu.py:40-46`（image_prompts 构造）
- Test: `tests/test_writer/test_remaining_platforms.py`（改 `test_xiaohongshu_renders_9_images` + 新增 2 个用例）

**Interfaces:**
- Consumes: `_guofeng_fallback`（Task 1）
- 设计要点：xhs **不新增** `image_prompts` 字段；`image_cards[].visual` 本身就是完整提示词（yaml 里要求），adapter 直接使用、不再拼接任何后缀；缺卡时用 `_guofeng_fallback(seed.suggested_visual or seed.cold_fact_brief)` 补齐到 9 张

- [ ] **Step 1: 写失败测试 + 更新既有用例**

1. `test_xiaohongshu_renders_9_images` 保持不变（它只断言数量与标题长度，逻辑兼容）。

2. 「---- 小红书 ----」段末尾追加：

```python
def test_xiaohongshu_visual_used_verbatim_no_template_suffix():
    """visual 已是完整提示词，adapter 不得再拼 '3:4 竖版 1242x1660' 等模板后缀。"""
    sample = {
        "title": "李白藏了 1300 年的秘密 😱",
        "body": "床前明月光…… 这床不是床！\n\n是胡床。\n\n#李白 #唐诗 #冷知识",
        "tags": ["李白"],
        "image_cards": [
            {"text": f"卡片 {i}", "visual": f"现代国风插画：完整画面提示词 {i}"}
            for i in range(9)
        ],
    }
    mock_resp = MagicMock(text=json.dumps(sample, ensure_ascii=False),
                          usage=MagicMock(input_tokens=10, output_tokens=20))
    adapter = XiaohongshuAdapter()
    with patch.object(adapter.client, "complete", return_value=mock_resp):
        content = adapter.render(make_seed(), tone="脑洞")
    assert content.image_prompts[0] == "现代国风插画：完整画面提示词 0"
    for p in content.image_prompts:
        assert "1242x1660" not in p
        assert "卡片风格" not in p


def test_xiaohongshu_missing_cards_filled_with_guofeng():
    """M3 只返回 5 张卡时，后 4 张用国风兜底补齐。"""
    sample = {
        "title": "李白藏了 1300 年的秘密 😱",
        "body": "床前明月光…… 这床不是床！\n\n是胡床。\n\n#李白 #唐诗 #冷知识",
        "tags": ["李白"],
        "image_cards": [
            {"text": f"卡片 {i}", "visual": f"现代国风插画：完整画面提示词 {i}"}
            for i in range(5)
        ],
    }
    mock_resp = MagicMock(text=json.dumps(sample, ensure_ascii=False),
                          usage=MagicMock(input_tokens=10, output_tokens=20))
    adapter = XiaohongshuAdapter()
    with patch.object(adapter.client, "complete", return_value=mock_resp):
        content = adapter.render(make_seed(), tone="脑洞")
    assert len(content.image_prompts) == 9
    assert content.image_prompts[4] == "现代国风插画：完整画面提示词 4"
    for p in content.image_prompts[5:]:
        assert "现代国风插画" in p
        assert "无现代元素" in p
```

- [ ] **Step 2: 跑测试确认失败**

Run: `.venv/bin/python -m pytest tests/test_writer/test_remaining_platforms.py -v -k xiaohongshu`
Expected: `test_xiaohongshu_visual_used_verbatim_no_template_suffix` FAIL（旧逻辑拼了模板后缀）；`test_xiaohongshu_missing_cards_filled_with_guofeng` FAIL（旧兜底是"古风插画：…3:4 竖版"）

- [ ] **Step 3: 改 adapter**

`src/writer/platforms/xiaohongshu.py`：
1. import 行改为：

```python
from src.writer.platforms.base import (
    BasePlatformAdapter, PlatformContent, ValidationResult, Tone,
    _load_prompts, _parse_json_response, _guofeng_fallback,
)
```

2. `render()` 中把：

```python
        image_prompts = [
            f"{c['visual']}，3:4 竖版 1242x1660，卡片风格，文字 '{c['text']}'"
            for c in data.get("image_cards", [])
        ]
        # 兜底：少于 9 张补全
        while len(image_prompts) < 9:
            image_prompts.append(f"古风插画：{seed.cold_fact_brief}，3:4 竖版")
```

替换为：

```python
        # visual 按 yaml 要求已是完整艺术指导级提示词，直接使用，不再拼后缀
        # （卡片文案 text 保留在 meta["image_cards"]，不嵌入画面——image-01 中文文字渲染不可靠）
        image_prompts = [
            c["visual"].strip()
            for c in data.get("image_cards", [])
            if isinstance(c.get("visual"), str) and c["visual"].strip()
        ]
        # 兜底：少于 9 张用国风兜底补全
        fallback = _guofeng_fallback(seed.suggested_visual or seed.cold_fact_brief)
        while len(image_prompts) < 9:
            image_prompts.append(fallback)
```

- [ ] **Step 4: 重写 yaml**

整文件替换 `config/prompts/xiaohongshu.yaml`：

```yaml
system: |
  你是小红书爆款写手，擅长反差钩子+情绪共鸣+视觉冲击。
  你的风格：每句话都有钩子，emoji 密度高，像跟闺蜜聊天。
  你的原则：爆款不等于水——每张卡都必须提供一个大多数人不知道的事实，不允许纯情绪凑字。

user_template: |
  主题：{poem_title}（{poem_dynasty}·{poem_author}）
  冷知识：{cold_fact_brief}
  详情：{cold_fact_detail}
  调性：{tone}
  今日热点：{today_hot}

  请写小红书笔记，要求：
  1. 标题 ≤ 20 字 + emoji，反差/震惊/揭秘风格
  2. 正文 200-500 字，分段密集（每段 ≤ 2 行），至少 3 个 emoji
  3. 信息增量：正文至少 2 个具体细节（名物/数字/年代/引文）
  4. 3-5 个 tag
  5. 9 张图卡片脚本，必须有叙事弧线：
     - 卡 1（封面）：悬念钩子，只抛问题不给答案
     - 卡 2-3：铺垫，还原常识认知
     - 卡 4-6：反转 + 考据，给出冷知识和证据
     - 卡 7-8：细节放大 + 金句
     - 卡 9：互动收尾，引导评论
  6. 每张卡的 text 是卡片文案（口语、带 emoji，≤ 30 字）；
     visual 是该卡的完整画面提示词，遵循下方【配图风格规范】

  【配图风格规范】
  - 风格：现代国风插画，工笔画线条与扁平色块融合
  - 色彩：赭石、石青、暖金、月白为主，低饱和，单图主色不超过 3 种
  - 构图：三分法、留白、主体偏置，忌居中堆砌
  - 质感：绢本设色、宣纸纹理、矿物颜料颗粒感
  - 光影：柔和侧光或平光，忌强对比
  - 画面描述规则：只写可直接看到的视觉元素，禁止比喻和可能被字面误读的词（如"瘦骨嶙峋"）；建筑/器物/服饰必须带朝代或时代限定（如"唐代襦裙""宋代酒旗"）；不写像素尺寸、不写"高清""8K"
  - 每条 80-150 字：主体 + 动作/状态 + 环境 + 构图 + 色彩 + 光影 + 质感
  - 9 张卡画面要有连续感（同一色调、同一场景的不同时刻/角度）
  - 每条 visual 末尾必须带上：画面无文字、无落款印章、无水印、无现代元素、无人物面部特写、无高饱和艳色

  输出严格 JSON：
  {{
    "title": "...",
    "body": "...",
    "tags": ["tag1", "tag2"],
    "image_cards": [
      {{"text": "卡片 1 文案", "visual": "完整画面提示词 1"}},
      ... 9 张
    ]
  }}

  ⚠️ 严格 JSON 规范：
  - 所有字符串值必须用标准双引号包围（"..."），中文内容里不要再用 ASCII 双引号
  - 字符串内需要引号时用中文双引号「」或者全角""，绝不能用 "
  - emoji 正常输出
  - 末尾 ``` 一定要闭合
  - 不要在 JSON 内部使用 markdown 格式（**加粗** 等）
```

- [ ] **Step 5: 跑测试确认通过**

Run: `.venv/bin/python -m pytest tests/test_writer/test_remaining_platforms.py -v`
Expected: 全部 passed

- [ ] **Step 6: Commit**

```bash
git add config/prompts/xiaohongshu.yaml src/writer/platforms/xiaohongshu.py tests/test_writer/test_remaining_platforms.py
git commit -m "feat(xiaohongshu): 9-card narrative arc + art-directed visuals"
```

---

### Task 7: 修齐 5 个既有腐化测试

**Files:**
- Modify: `tests/test_app.py`（`test_api_today_returns_structure`，日期硬编码）
- Modify: `tests/test_image_gen/test_generator.py`（2 个用例，mock 返回空 base64）
- Modify: `tests/test_reviewer/test_kimi_client.py`（`test_check_uses_correct_command`，断言旧 CLI 参数）
- Modify: `tests/test_pipeline.py:134-138`（mock 签名过期）

**Interfaces:**
- Consumes: 无（独立修复）
- Produces: 无

背景（已逐一定位根因）：
1. `test_api_today_returns_structure` 建的是 `2026-08-10` 目录，但 `/api/today` 读的是当天日期目录——测试只能在 2026-08-10 当天通过。
2. `test_call_api_uses_correct_url` / `test_call_api_sends_correct_payload` 的 mock 返回 `{"data": {"image_base64": [""]}}`，而 `_extract_b64` 现在拒绝空字符串。
3. `test_check_uses_correct_command` 断言旧参数 `--print --output json`，现行代码是 `--prompt ... --output-format text`。
4. `test_run_pipeline_end_to_end` mock 的 lambda 签名是 `(self, prompt, filename, size)`，现行 `generate_with_fallback` 参数名是 `aspect_ratio`，且 lambda 返回 None 导致 `result.used_fallback` AttributeError。

- [ ] **Step 1: 修 test_app.py**

把 `test_api_today_returns_structure` 中：

```python
        (tmp_path / "2026-08-10").mkdir()  # 显式创建
        md = tmp_path / "2026-08-10" / "wechat.md"
```

替换为（文件顶部需有 `import datetime`，没有则加）：

```python
        today = datetime.date.today().isoformat()
        (tmp_path / today).mkdir()  # 显式创建
        md = tmp_path / today / "wechat.md"
```

- [ ] **Step 2: 修 test_generator.py（2 处）**

两个用例中的 mock 响应统一把空字符串换成非空 base64：

```python
            r.text = '{"data": {"image_base64": [""]}}'
            r.json = lambda: {"data": {"image_base64": [""]}}
```

替换为：

```python
            r.text = '{"data": {"image_base64": ["aGVsbG8="]}}'
            r.json = lambda: {"data": {"image_base64": ["aGVsbG8="]}}
```

（`"aGVsbG8="` 是 "hello" 的 base64。注意每个用例里这两行各出现一次，共 4 行；以实际文件内容为准逐个替换。）

- [ ] **Step 3: 修 test_kimi_client.py**

把：

```python
        assert args == ["/custom/kimi", "--print", "--output", "json", "--prompt", "prompt hello"]
```

替换为：

```python
        assert args == ["/custom/kimi", "--prompt", "prompt hello", "--output-format", "text"]
```

- [ ] **Step 4: 修 test_pipeline.py**

把 134-138 行：

```python
    images = []
    monkeypatch.setattr(
        "src.pipeline.ImageGenerator.generate_with_fallback",
        lambda self, prompt, filename, size: images.append(filename),
    )
```

替换为：

```python
    images = []

    def _fake_gen(self, prompt, filename, aspect_ratio):
        images.append(filename)
        return MagicMock(used_fallback=False)

    monkeypatch.setattr(
        "src.pipeline.ImageGenerator.generate_with_fallback", _fake_gen
    )
```

（文件顶部需有 `from unittest.mock import MagicMock`，没有则加。）

- [ ] **Step 5: 跑全量测试确认 0 失败**

Run: `.venv/bin/python -m pytest tests/ -q`
Expected: 全部 passed，0 failed

- [ ] **Step 6: Commit**

```bash
git add tests/test_app.py tests/test_image_gen/test_generator.py tests/test_reviewer/test_kimi_client.py tests/test_pipeline.py
git commit -m "test: fix 5 stale tests (date-dependent, mock signatures, CLI args)"
```

---

### Task 8: 端到端验证（dry-run + 全量测试）

**Files:**
- Modify: `CLAUDE.md`（仅「关键技术决策」表后追加 2 行新决策记录，见 Step 3）

**Interfaces:**
- Consumes: 全部前序任务
- Produces: 无

- [ ] **Step 1: 全量测试**

Run: `.venv/bin/python -m pytest tests/ -q`
Expected: 全部 passed，0 failed

- [ ] **Step 2: dry-run 全链路**

Run: `.venv/bin/python -c "
from src.pipeline import run_pipeline
import json
r = run_pipeline(dry_run=True, no_images=True)
print(json.dumps({'date': r['date'], 'platforms': r.get('platforms'), 'error': r.get('error')}, ensure_ascii=False))
"`
Expected: 输出含 5 个平台、无 error

注意：dry_run 用 fixture 内容不经过 adapter 真实 render，因此本步只验证 pipeline 结构不受改动影响；yaml 的实际效果需真实跑一次 `python scripts/daily_pipeline.py --platforms wechat --no-images` 人工确认（需要有效 MINIMAX_API_KEY，由用户决定何时执行，不在本任务内）。

- [ ] **Step 3: 更新 CLAUDE.md**

在 `CLAUDE.md` 的「🔧 关键技术决策」表格末尾追加两行：

```markdown
| **图片提示词由 M3 生成** | adapter 硬编码模板导致千图一面；现各平台 JSON 输出 `image_prompts`（xhs 用 `image_cards[].visual`），缺失时走 `_guofeng_fallback` 兜底 |
| **提示词禁写像素尺寸/比喻词** | image-01 实测：尺寸由 aspect_ratio 参数决定；「瘦骨嶙峋」会被画成骨架，「孤城剪影」会被画成现代天际线 |
```

- [ ] **Step 4: Commit**

```bash
git add CLAUDE.md
git commit -m "docs: record art-directed image prompt decisions"
```
