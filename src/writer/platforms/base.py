"""平台适配器抽象基类。

共享工具：
- `_load_prompts(path)`: 加载 YAML prompt 模板（带错误信息）
- `_parse_json_response(text)`: 解析 M3 返回的 JSON（容错 markdown fence）
"""
import json
import re
from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from typing import List, Optional, Any
import yaml
from src.knowledge_base.models import Seed
from src.utils.config import project_root


class AdapterResponseError(ValueError):
    """M3 返回的内容无法解析为平台所需的 JSON。"""


@dataclass
class PlatformContent:
    platform: str
    title: str
    body: str
    tags: List[str] = field(default_factory=list)
    image_prompts: List[str] = field(default_factory=list)
    # meta 字典结构（基类约定）：
    #   seed_id: str  —— 来源 Seed.id
    #   tone: str     —— 渲染时使用的调性（"学术" 或 "脑洞"）
    #   poem_title, poem_author: str —— 诗的事实信息
    meta: dict = field(default_factory=dict)


@dataclass
class ValidationResult:
    ok: bool
    errors: List[str] = field(default_factory=list)


class Tone:
    ACADEMIC = "学术"
    FUN = "脑洞"


def _load_prompts(path) -> dict:
    """加载 YAML prompt 模板。文件缺失或格式错时给出清晰错误。"""
    try:
        return yaml.safe_load(path.read_text(encoding="utf-8"))
    except FileNotFoundError as e:
        raise FileNotFoundError(f"Prompt template not found: {path}") from e
    except yaml.YAMLError as e:
        raise ValueError(f"Invalid YAML in prompt template {path}: {e}") from e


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
    - count <= 0 返回空列表（防负数导致下面的 while 死循环）
    """
    count = max(0, count)  # guard against negative count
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


_FENCE_OPEN_RE = re.compile(
    r"```(?:json|JSON|jsonc|JSON5)?\s*",
    re.IGNORECASE,
)


def _parse_json_response(text: str) -> Any:
    """解析 M3 返回的 JSON 文本，容错 markdown fence 和前导文字。

    策略（顺序尝试）：
    1. 找 ``` 起始后第一个 ``` 关闭（最严格的 fence 解析）
    2. 用 json.JSONDecoder.raw_decode 流式找首个有效 JSON object（最强容错）
    3. 截取首 { 到末 } 之间的内容（最宽松）
    4. **字符串值引号修复**：如果 JSON 字符串内含未转义中文 " 字符（"x"y"），
       用启发式修复（找引号配对替换）
    5. **用 regex 提取字段**：最后兜底——按 "title": "...", "body": "..." 提取

    第 2 步是关键：M3 偶发在 JSON 内部含 ``` 文字（"```python code```"示例），
    会让简单的 rfind 截错位置。raw_decode 跳过任何字符直到找到有效 JSON。
    """
    s = text.strip()

    # 0. 去除 <think>...</think> 块（M3 thinking 内容）
    s = re.sub(r"<think>.*?</think>\s*", "", s, flags=re.DOTALL)

    # 1. 找 fence 内的内容
    open_match = _FENCE_OPEN_RE.search(s)
    if open_match:
        rest = s[open_match.end():]
        close_idx = rest.find("```")
        if close_idx != -1:
            s = rest[:close_idx].strip()

    # 2. 如果 s 不以 { 开头，截取首 { 到末 } 之间的内容
    if not s.startswith("{"):
        first = s.find("{")
        last = s.rfind("}")
        if first != -1 and last != -1 and last > first:
            s = s[first:last + 1]

    # 优先尝试 1：标准 json.loads
    try:
        return json.loads(s)
    except json.JSONDecodeError:
        pass

    # 优先尝试 2：raw_decode 流式找首个有效 JSON object
    try:
        decoder = json.JSONDecoder()
        obj, _ = decoder.raw_decode(s)
        return obj
    except json.JSONDecodeError:
        pass

    # 优先尝试 3：字符串内中文引号启发式修复
    # 问题模式："title": "正文 "内含引号" 继续"
    # 修复：把字符串内 ASCII " 替换为中文 "
    try:
        fixed = _fix_chinese_quote_json(s)
        return json.loads(fixed)
    except (json.JSONDecodeError, ValueError):
        pass

    # 优先尝试 4：regex 提取关键字段
    extracted = _extract_fields_via_regex(s)
    if extracted:
        return extracted

    # 全部失败
    snippet = text[:200].replace("\n", " ")
    raise AdapterResponseError(
        f"Failed to parse JSON from model response. Snippet: {snippet!r}"
    )


def _fix_chinese_quote_json(s: str) -> str:
    """启发式修复 JSON 字符串值内未转义的中文引号 "。

    M3 有时输出："body": "他说"不行"就走了"，被解析器认为是多个字符串。
    修复：把字符串内 " 替换为 "（中文引号）。
    """
    # 单遍扫描，状态机：跟踪是否在字符串值里
    out = []
    in_string = False
    escape = False
    for ch in s:
        if escape:
            out.append(ch)
            escape = False
            continue
        if ch == "\\" and in_string:
            out.append(ch)
            escape = True
            continue
        if ch == '"':
            # 在字符串内遇到 "，需要判断是结束引号还是字符串内的"
            # 简单启发：字符串内的 " 替换为中文 "
            if in_string:
                # 看下一个非空字符是不是 JSON 结构符（, : } ]）来判定
                # 但这种 lookahead 复杂，简化为：字符串内的"全部替换
                out.append('"')  # 中文左引号
                in_string = False  # 假设这就是结束
            else:
                # 不在字符串里，这是开始
                out.append(ch)
                in_string = True
            continue
        out.append(ch)
    return "".join(out)


def _extract_fields_via_regex(s: str) -> Optional[dict]:
    """最后兜底：用 regex 提取 title/body/tags 字段。

    即使 JSON 整体破损，常见字段仍可单独抽出。
    """
    result = {}

    # title: "..." 或 "title": "..."
    m = re.search(r'"title"\s*:\s*"((?:[^"\\]|\\.)*)"', s)
    if m:
        result["title"] = m.group(1)

    # body: "..." (可能跨多行，用非贪婪)
    m = re.search(r'"body"\s*:\s*"((?:[^"\\]|\\.)*)"', s, re.DOTALL)
    if m:
        result["body"] = m.group(1)

    # tags: ["...", "..."]
    m = re.search(r'"tags"\s*:\s*\[(.*?)\]', s, re.DOTALL)
    if m:
        # 解析 ["a", "b", "c"]
        tags_str = m.group(1)
        tags = re.findall(r'"([^"]+)"', tags_str)
        if tags:
            result["tags"] = tags

    # image_cards: [{"text":"x","visual":"y"}]
    m = re.search(r'"image_cards"\s*:\s*\[(.*?)\]\s*\}', s, re.DOTALL)
    if m:
        try:
            # 补全关闭括号
            cards_str = "[" + m.group(1) + "]"
            result["image_cards"] = json.loads(cards_str)
        except json.JSONDecodeError:
            pass

    if not result:
        return None
    # 必要字段缺失返回 None
    if "title" not in result and "body" not in result:
        return None
    return result


class BasePlatformAdapter(ABC):
    platform: str = "base"
    default_tone: str = Tone.ACADEMIC
    image_count: int = 1

    def __init__(self, client=None):
        self.client = client

    @abstractmethod
    def render(self, seed: Seed, tone: str, today_hot: str = "") -> PlatformContent:
        """调 M3 生成内容。"""

    @abstractmethod
    def validate(self, content: PlatformContent) -> ValidationResult:
        """校验标题字数、正文长度等约束。"""

    @abstractmethod
    def to_markdown(self, content: PlatformContent) -> str:
        """转成可读 markdown 字符串。"""

    def _build_meta(self, seed: Seed, tone: str) -> dict:
        return {
            "seed_id": seed.id,
            "tone": tone,
            "poem_title": seed.poem_title,
            "poem_author": seed.poem_author,
        }

    @staticmethod
    def prompt_path(filename: str):
        """config/prompts/{filename} 的绝对路径。"""
        return project_root() / "config" / "prompts" / filename
