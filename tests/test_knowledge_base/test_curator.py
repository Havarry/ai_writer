"""测试策展器。"""
import datetime
import pytest
from unittest.mock import patch, MagicMock
from src.knowledge_base.curator import Curator
from src.knowledge_base.models import Seed


def make_seed(id: str, tags: list, verified: bool = True) -> Seed:
    return Seed(
        id=id, poem_title="t", poem_author="a", poem_dynasty="d",
        poem_content="c", cold_fact_brief="b", cold_fact_detail="d",
        tags=tags, verified=verified,
    )


def test_curator_excludes_recently_used(tmp_path):
    seeds = [make_seed(f"poem_{i:04d}", ["李白", "月"]) for i in range(5)]
    # 模拟 3 条最近 60 天写过
    recent_ids = {f"poem_000{i}" for i in range(3)}
    curator = Curator(seeds=seeds, recent_used_ids=recent_ids, hot_keywords=[])
    picked = curator.pick_seed()
    assert picked is not None
    assert picked.id not in recent_ids


def test_curator_only_verified_seeds(tmp_path):
    seeds = [
        make_seed("poem_0001", ["李白"], verified=True),
        make_seed("poem_0002", ["苏轼"], verified=False),
    ]
    curator = Curator(seeds=seeds, recent_used_ids=set(), hot_keywords=[])
    picked = curator.pick_seed()
    assert picked.id == "poem_0001"


def test_curator_hot_keyword_boost(tmp_path):
    seeds = [
        make_seed("poem_0001", ["李白", "月"]),
        make_seed("poem_0002", ["杜甫", "春"]),
    ]
    curator = Curator(
        seeds=seeds, recent_used_ids=set(),
        hot_keywords=["杜甫", "春", "清明"],
    )
    picked = curator.pick_seed()
    assert picked.id == "poem_0002"  # 杜甫+春 在热点里


def test_curator_returns_none_when_empty():
    curator = Curator(seeds=[], recent_used_ids=set(), hot_keywords=[])
    assert curator.pick_seed() is None
