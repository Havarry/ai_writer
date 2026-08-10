"""测试 Seed 采集器（mock M3）。"""
import json
import pytest
from unittest.mock import patch, MagicMock
from src.knowledge_base.harvester import SeedHarvester, _strip_markdown_fence
from src.knowledge_base.models import Seed, load_seeds, save_seeds
from src.minimax_client import MinimaxClient


SAMPLE_JSON = json.dumps([
    {
        "id": "poem_test_01",
        "poem_title": "静夜思",
        "poem_author": "李白",
        "poem_dynasty": "唐",
        "poem_content": "床前明月光，疑是地上霜。",
        "cold_fact_brief": "床是胡床",
        "cold_fact_detail": "胡床由西域传入。",
        "source_urls": ["https://zh.wikipedia.org/wiki/静夜思"],
        "tags": ["李白", "唐诗"],
    }
], ensure_ascii=False)


def _make_mock_response(text: str):
    r = MagicMock()
    r.text = text
    r.usage = MagicMock(input_tokens=100, output_tokens=200)
    return r


def test_harvester_parses_valid_json(monkeypatch):
    monkeypatch.setenv("MINIMAX_API_KEY", "test_key")
    with patch.object(MinimaxClient, "complete", return_value=_make_mock_response(SAMPLE_JSON)):
        seeds = SeedHarvester().harvest()
    assert len(seeds) == 1
    assert seeds[0].id == "poem_test_01"
    assert seeds[0].poem_author == "李白"
    assert seeds[0].verified is False


def test_harvester_handles_markdown_fence(monkeypatch):
    monkeypatch.setenv("MINIMAX_API_KEY", "test_key")
    fenced = f"```json\n{SAMPLE_JSON}\n```"
    with patch.object(MinimaxClient, "complete", return_value=_make_mock_response(fenced)):
        seeds = SeedHarvester().harvest()
    assert len(seeds) == 1
    assert seeds[0].poem_title == "静夜思"


def test_seed_roundtrip(tmp_path):
    seeds = [Seed(
        id="x1", poem_title="t", poem_author="a", poem_dynasty="d",
        poem_content="c", cold_fact_brief="b", cold_fact_detail="d",
    )]
    p = tmp_path / "seeds.json"
    save_seeds(seeds, p)
    loaded = load_seeds(p)
    assert len(loaded) == 1
    assert loaded[0].id == "x1"


def test_load_seeds_missing_file(tmp_path):
    p = tmp_path / "nonexistent.json"
    assert load_seeds(p) == []


# --- 新增：malformed input 防御 ---

def test_from_dict_ignores_unknown_fields():
    s = Seed.from_dict({
        "id": "x1", "poem_title": "t", "poem_author": "a", "poem_dynasty": "d",
        "poem_content": "c", "cold_fact_brief": "b", "cold_fact_detail": "d",
        "stale_field_removed_in_v2": "should be ignored",
    })
    assert s.id == "x1"


def test_harvester_skips_items_missing_required_field(monkeypatch):
    monkeypatch.setenv("MINIMAX_API_KEY", "test_key")
    bad = json.dumps([
        {"id": "x1", "poem_title": "t", "poem_author": "a", "poem_dynasty": "d",
         "poem_content": "c", "cold_fact_brief": "b", "cold_fact_detail": "d"},
        {"id": "x2", "poem_title": "no author field"},  # 缺 author/dynasty/content/brief/detail
    ], ensure_ascii=False)
    with patch.object(MinimaxClient, "complete", return_value=_make_mock_response(bad)):
        seeds = SeedHarvester().harvest()
    assert len(seeds) == 1
    assert seeds[0].id == "x1"


def test_harvester_coerces_source_urls_string(monkeypatch):
    monkeypatch.setenv("MINIMAX_API_KEY", "test_key")
    item = json.loads(SAMPLE_JSON)[0]
    item["source_urls"] = "https://zh.wikipedia.org/wiki/静夜思"  # string instead of list
    text = json.dumps([item], ensure_ascii=False)
    with patch.object(MinimaxClient, "complete", return_value=_make_mock_response(text)):
        seeds = SeedHarvester().harvest()
    assert len(seeds) == 1
    assert seeds[0].source_urls == ["https://zh.wikipedia.org/wiki/静夜思"]


def test_harvester_handles_prose_before_fence(monkeypatch):
    monkeypatch.setenv("MINIMAX_API_KEY", "test_key")
    text = f"下面是结果：\n```json\n{SAMPLE_JSON}\n```"
    with patch.object(MinimaxClient, "complete", return_value=_make_mock_response(text)):
        seeds = SeedHarvester().harvest()
    assert len(seeds) == 1


def test_strip_markdown_fence_variants():
    assert _strip_markdown_fence("```json\n[1]\n```") == "[1]"
    assert _strip_markdown_fence("```JSON\n[1]\n```") == "[1]"
    assert _strip_markdown_fence("```\n[1]\n```") == "[1]"
    assert _strip_markdown_fence("下面是：\n```json\n[1]\n```") == "[1]"
    assert _strip_markdown_fence("[1]") == "[1]"  # no fence
