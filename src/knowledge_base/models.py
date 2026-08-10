"""Seed 数据模型。"""
from dataclasses import dataclass, field, fields, asdict
from typing import List, Optional
import json
from pathlib import Path


@dataclass
class Seed:
    id: str
    poem_title: str
    poem_author: str
    poem_dynasty: str
    poem_content: str
    cold_fact_brief: str
    cold_fact_detail: str
    source_urls: List[str] = field(default_factory=list)
    verified: bool = False
    verification_date: Optional[str] = None
    tags: List[str] = field(default_factory=list)
    tone_options: List[str] = field(default_factory=lambda: ["学术", "脑洞"])
    suggested_visual: str = ""
    created_at: str = ""

    def to_dict(self) -> dict:
        return asdict(self)

    @classmethod
    def from_dict(cls, d: dict) -> "Seed":
        # 过滤掉未知字段，避免旧 schema 的 seeds.json 加载失败
        valid = {f.name for f in fields(cls)}
        filtered = {k: v for k, v in d.items() if k in valid}
        return cls(**filtered)


def load_seeds(path: Path) -> List[Seed]:
    if not path.exists():
        return []
    data = json.loads(path.read_text(encoding="utf-8"))
    return [Seed.from_dict(item) for item in data]


def save_seeds(seeds: List[Seed], path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        json.dumps([s.to_dict() for s in seeds], ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
