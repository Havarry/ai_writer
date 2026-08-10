"""Seed 采集器：从公领域 AI 自动采集候选 seeds。"""
import datetime
import json
import logging
import re
from typing import List
from src.minimax_client import MinimaxClient
from src.knowledge_base.models import Seed

logger = logging.getLogger(__name__)


HARVEST_PROMPT = """你是古诗词研究员。从《全唐诗》《全宋词》《诗经》等公领域作品中找出 10 条"冷知识"型话题。

每条格式严格按 JSON 数组返回：
[
  {
    "id": "poem_0001",
    "poem_title": "...",
    "poem_author": "...",
    "poem_dynasty": "...",
    "poem_content": "原诗全文（不超过 30 字）",
    "cold_fact_brief": "一句话冷知识",
    "cold_fact_detail": "2-3 句话考据细节",
    "source_urls": ["至少 1 个权威源 URL"],
    "tags": ["诗人", "朝代", "主题"]
  }
]

要求：
1. 冷知识必须有学术/典故/民俗/语言学等非显而易见角度
2. 不能是常见名篇的常见解读
3. 诗名/作者/朝代/原文必须 100% 准确
4. source_urls 用维基百科/百度百科/中华诗词网

只返回 JSON 数组，不要任何解释。"""


_REQUIRED_FIELDS = ("id", "poem_title", "poem_author", "poem_dynasty",
                    "poem_content", "cold_fact_brief", "cold_fact_detail")


def _strip_markdown_fence(raw: str) -> str:
    """去除 ```json ... ``` 包裹（容忍前导文字、大小写、变体）。"""
    # 找到 ```json ... ``` 块并提取内部内容（容忍前导文字、大小写、变体 json/JSON/jsonc）
    m = re.search(
        r"```(?:json|JSON|jsonc|JSON5)?\s*\n?(.*?)\n?```",
        raw,
        flags=re.IGNORECASE | re.DOTALL,
    )
    if m:
        return m.group(1).strip()
    return raw.strip()


def _coerce_source_urls(value) -> list:
    """M3 偶尔返回 string 而不是 list，归一化。"""
    if value is None:
        return []
    if isinstance(value, str):
        return [value]
    if isinstance(value, list):
        return [str(u) for u in value]
    return []


class SeedHarvester:
    def __init__(self, client: MinimaxClient = None):
        self.client = client or MinimaxClient()

    def harvest(self) -> List[Seed]:
        result = self.client.complete(
            system=HARVEST_PROMPT,
            user="请生成 10 条候选 seeds",
            max_tokens=4096,
            temperature=0.8,
        )
        raw = _strip_markdown_fence(result.text)
        items = json.loads(raw)
        now = datetime.datetime.now(datetime.timezone.utc).isoformat()
        seeds: List[Seed] = []
        for idx, item in enumerate(items):
            try:
                # 字段完整性检查
                missing = [f for f in _REQUIRED_FIELDS if not item.get(f)]
                if missing:
                    logger.warning(f"harvest item {idx} missing fields {missing}, skipping")
                    continue
                seeds.append(Seed(
                    id=str(item["id"]),
                    poem_title=str(item["poem_title"]),
                    poem_author=str(item["poem_author"]),
                    poem_dynasty=str(item["poem_dynasty"]),
                    poem_content=str(item["poem_content"]),
                    cold_fact_brief=str(item["cold_fact_brief"]),
                    cold_fact_detail=str(item["cold_fact_detail"]),
                    source_urls=_coerce_source_urls(item.get("source_urls")),
                    verified=False,
                    tags=item.get("tags", []) or [],
                    created_at=now,
                ))
            except (KeyError, TypeError, ValueError) as e:
                logger.warning(f"harvest item {idx} failed to construct: {e}, skipping")
                continue
        return seeds
