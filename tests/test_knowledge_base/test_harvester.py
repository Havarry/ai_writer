"""测试 Seed 采集器（mock M3）。"""
import json
import pytest
from unittest.mock import patch, MagicMock
from src.knowledge_base.harvester import SeedHarvester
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


def test_harvester_parses_valid_json(monkeypatch):
    monkeypatch.setenv("MINIMAX_API_KEY", "test_key")
    mock_resp = MagicMock()
    mock_resp.text = SAMPLE_JSON
    mock_resp.usage = MagicMock(input_tokens=100, output_tokens=200)
    with patch.object(MinimaxClient, "complete", return_value=mock_resp):
        harvester = SeedHarvester()
        seeds = harvester.harvest()
    assert len(seeds) == 1
    assert seeds[0].id == "poem_test_01"
    assert seeds[0].poem_author == "李白"
    assert seeds[0].verified is False


def test_harvester_handles_markdown_fence(monkeypatch):
    monkeypatch.setenv("MINIMAX_API_KEY", "test_key")
    fenced = f"```json\n{SAMPLE_JSON}\n```"
    mock_resp = MagicMock()
    mock_resp.text = fenced
    mock_resp.usage = MagicMock(input_tokens=100, output_tokens=200)
    with patch.object(MinimaxClient, "complete", return_value=mock_resp):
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
