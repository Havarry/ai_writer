"""平台适配器抽象基类。"""
from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from typing import List, Optional
from src.knowledge_base.models import Seed


@dataclass
class PlatformContent:
    platform: str
    title: str
    body: str
    tags: List[str] = field(default_factory=list)
    image_prompts: List[str] = field(default_factory=list)
    meta: dict = field(default_factory=dict)


@dataclass
class ValidationResult:
    ok: bool
    errors: List[str] = field(default_factory=list)


class Tone:
    ACADEMIC = "学术"
    FUN = "脑洞"


class BasePlatformAdapter(ABC):
    platform: str = "base"
    default_tone: str = Tone.ACADEMIC
    image_count: int = 1

    def __init__(self, client=None, prompt_loader=None):
        self.client = client
        self.prompt_loader = prompt_loader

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
