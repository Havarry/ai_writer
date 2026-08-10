"""Seed 采集器：从公领域 AI 自动采集候选 seeds。"""
import datetime
import json
from typing import List
from src.minimax_client import MinimaxClient
from src.knowledge_base.models import Seed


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
        raw = result.text.strip()
        # 去掉可能的 markdown code fence
        if raw.startswith("```"):
            raw = raw.split("```")[1]
            if raw.startswith("json"):
                raw = raw[4:]
            raw = raw.strip()
        items = json.loads(raw)
        now = datetime.datetime.now(datetime.timezone.utc).isoformat()
        seeds = []
        for item in items:
            seeds.append(Seed(
                id=item["id"],
                poem_title=item["poem_title"],
                poem_author=item["poem_author"],
                poem_dynasty=item["poem_dynasty"],
                poem_content=item["poem_content"],
                cold_fact_brief=item["cold_fact_brief"],
                cold_fact_detail=item["cold_fact_detail"],
                source_urls=item.get("source_urls", []),
                verified=False,
                tags=item.get("tags", []),
                created_at=now,
            ))
        return seeds
