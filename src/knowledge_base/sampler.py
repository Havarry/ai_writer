"""Seed 抽检器：从候选中抽 N 条，AI 二验。"""
import json
import random
from typing import List, Optional, Tuple
from src.minimax_client import MinimaxClient
from src.knowledge_base.models import Seed
from src.knowledge_base.harvester import _strip_markdown_fence


VERIFY_PROMPT = """你是古诗词校对员。检查以下 JSON 数组中每条 seed 的事实准确性。

每条返回：
{{
  "id": "原 id",
  "verified": true/false,
  "reason": "如果 verified=false，说明错在哪"
}}

判定标准（必须三项全部通过才 verified=true）：
1. 诗名/作者/朝代是否对应准确
2. 诗的原文是否一字不差
3. 冷知识是否有合理依据（不能是 AI 编造）

待验证数据：
{seeds_json}

只返回 JSON 数组，不要解释。"""


def _validate_verdicts(verdicts: list, expected_ids: set) -> Tuple[bool, str, dict]:
    """校验 verdicts schema。

    返回 (ok, error_msg, id->verdict dict)。
    严格 1:1 ID 匹配，verdict 必须是 JSON 布尔（不接受字符串）。
    """
    if not isinstance(verdicts, list):
        return False, f"verdicts is not a list: {type(verdicts).__name__}", {}
    if len(verdicts) != len(expected_ids):
        return False, f"verdict count {len(verdicts)} != expected {len(expected_ids)}", {}
    seen = set()
    out = {}
    for v in verdicts:
        if not isinstance(v, dict):
            return False, f"verdict is not dict: {v!r}", {}
        vid = v.get("id")
        if not isinstance(vid, str) or vid not in expected_ids:
            return False, f"unknown or non-string id: {vid!r}", {}
        if vid in seen:
            return False, f"duplicate id: {vid!r}", {}
        seen.add(vid)
        verified_raw = v.get("verified")
        if not isinstance(verified_raw, bool):
            return False, f"verified must be JSON bool, got {type(verified_raw).__name__}: {verified_raw!r}", {}
        out[vid] = v
    return True, "", out


class SeedSampler:
    def __init__(
        self,
        client: Optional[MinimaxClient] = None,
        sampling_size: int = 3,
        pass_threshold: float = 2/3,
    ):
        if sampling_size <= 0:
            raise ValueError(f"sampling_size must be > 0, got {sampling_size}")
        if not 0.0 <= pass_threshold <= 1.0:
            raise ValueError(f"pass_threshold must be in [0, 1], got {pass_threshold}")
        self.client = client or MinimaxClient()
        self.sampling_size = sampling_size
        self.pass_threshold = pass_threshold

    def pick_for_verification(self, seeds: List[Seed], rng: Optional[random.Random] = None) -> List[Seed]:
        """抽取子集。rng 参数用于测试注入确定性。"""
        k = min(self.sampling_size, len(seeds))
        if k == 0:
            return []
        sampler = rng.random if rng is not None else random.random
        # 用传入的 RNG 走 random.sample
        if rng is not None:
            return rng.sample(seeds, k)
        return random.sample(seeds, k)

    def verify_batch(self, seeds: List[Seed]) -> List[Seed]:
        """对传入的 seeds 二验，更新 verified 字段。失败保守保留原值。"""
        if not seeds:
            return []
        # 只发事实字段，避免 anchor 在 verified 标签上
        factual = [
            {k: s.to_dict()[k] for k in (
                "id", "poem_title", "poem_author", "poem_dynasty",
                "poem_content", "cold_fact_brief", "cold_fact_detail",
            )}
            for s in seeds
        ]
        seeds_json = json.dumps(factual, ensure_ascii=False, indent=2)
        result = self.client.complete(
            system="你是古诗词校对员。",
            user=VERIFY_PROMPT.format(seeds_json=seeds_json),
            max_tokens=2048,
            temperature=0.1,
        )
        raw = _strip_markdown_fence(result.text)
        try:
            verdicts = json.loads(raw)
        except json.JSONDecodeError as e:
            # 失败保守：原 verified 值不变
            return seeds
        ok, err, vmap = _validate_verdicts(verdicts, {s.id for s in seeds})
        if not ok:
            # 失败保守：原 verified 值不变
            return seeds
        for s in seeds:
            v = vmap.get(s.id)
            if v is not None:
                s.verified = v["verified"]
        return seeds

    def acceptable(self, seeds: List[Seed], rng: Optional[random.Random] = None) -> Tuple[bool, float]:
        """计算抽检通过率，返回 (是否达标, 通过率)。失败保守返回 (False, 0.0)。"""
        if not seeds:
            return False, 0.0
        sample = self.pick_for_verification(seeds, rng=rng)
        self.verify_batch(sample)
        passed = sum(1 for s in sample if s.verified)
        ratio = passed / len(sample)
        return ratio >= self.pass_threshold, ratio