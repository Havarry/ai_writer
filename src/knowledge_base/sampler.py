"""Seed 抽检器：从候选中抽 N 条，AI 二验。"""
import json
import random
from typing import List, Tuple
from src.minimax_client import MinimaxClient
from src.knowledge_base.models import Seed


VERIFY_PROMPT = """你是古诗词校对员。检查以下 JSON 数组中每条 seed 的事实准确性。

每条返回：
{{
  "id": "原 id",
  "verified": true/false,
  "reason": "如果 verified=false，说明错在哪"
}}

判定标准：
1. 诗名/作者/朝代是否对应准确
2. 诗的原文是否一字不差
3. 冷知识是否有合理依据（不能是 AI 编造）

待验证数据：
{seeds_json}

只返回 JSON 数组，不要解释。"""


class SeedSampler:
    def __init__(
        self,
        client: MinimaxClient = None,
        sampling_size: int = 3,
        pass_threshold: float = 2/3,
    ):
        self.client = client or MinimaxClient()
        self.sampling_size = sampling_size
        self.pass_threshold = pass_threshold

    def pick_for_verification(self, seeds: List[Seed]) -> List[Seed]:
        k = min(self.sampling_size, len(seeds))
        return random.sample(seeds, k)

    def verify_batch(self, seeds: List[Seed]) -> List[Seed]:
        """对传入的 seeds 二验，更新 verified 字段。"""
        if not seeds:
            return []
        seeds_json = json.dumps([s.to_dict() for s in seeds], ensure_ascii=False, indent=2)
        result = self.client.complete(
            system="你是古诗词校对员。",
            user=VERIFY_PROMPT.format(seeds_json=seeds_json),
            max_tokens=2048,
            temperature=0.1,
        )
        raw = result.text.strip()
        if raw.startswith("```"):
            raw = raw.split("```")[1]
            if raw.startswith("json"):
                raw = raw[4:]
            raw = raw.strip()
        verdicts = json.loads(raw)
        verdict_map = {v["id"]: v for v in verdicts}
        for s in seeds:
            v = verdict_map.get(s.id)
            if v:
                s.verified = bool(v.get("verified", False))
        return seeds

    def acceptable(self, seeds: List[Seed]) -> Tuple[bool, float]:
        """计算抽检通过率，返回 (是否达标, 通过率)。"""
        if not seeds:
            return False, 0.0
        sample = self.pick_for_verification(seeds)
        self.verify_batch(sample)
        passed = sum(1 for s in sample if s.verified)
        ratio = passed / len(sample)
        return ratio >= self.pass_threshold, ratio
