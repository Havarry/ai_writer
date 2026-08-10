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


_FENCE_BLOCK_RE = re.compile(
    r"```(?:json|JSON|jsonc|JSON5)?\s*\n?(.*?)\n?```",
    re.IGNORECASE | re.DOTALL,
)


def _parse_json_response(text: str) -> Any:
    """解析 M3 返回的 JSON 文本，容错 markdown fence 和前导文字。"""
    m = _FENCE_BLOCK_RE.search(text)
    s = m.group(1).strip() if m else text.strip()
    try:
        return json.loads(s)
    except json.JSONDecodeError as e:
        snippet = text[:200].replace("\n", " ")
        raise AdapterResponseError(
            f"Failed to parse JSON from model response. Snippet: {snippet!r}"
        ) from e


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
