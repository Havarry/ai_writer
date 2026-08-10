"""测试种子抽检器。"""
import json
import pytest
from unittest.mock import patch, MagicMock
from src.knowledge_base.sampler import SeedSampler
from src.knowledge_base.models import Seed


def make_seed(id: str, title: str = "静夜思") -> Seed:
    return Seed(
        id=id, poem_title=title, poem_author="李白", poem_dynasty="唐",
        poem_content="床前明月光", cold_fact_brief="b", cold_fact_detail="d",
    )


def test_sampler_picks_subset(tmp_path, monkeypatch):
    monkeypatch.setenv("MINIMAX_API_KEY", "test_key")
    seeds = [make_seed(f"poem_{i:04d}") for i in range(10)]
    sampler = SeedSampler(sampling_size=3)
    picked = sampler.pick_for_verification(seeds)
    assert len(picked) == 3
    assert all(s.id.startswith("poem_") for s in picked)


def test_sampler_marks_verified(tmp_path, monkeypatch):
    monkeypatch.setenv("MINIMAX_API_KEY", "test_key")
    seeds = [make_seed(f"poem_{i:04d}") for i in range(3)]
    sampler = SeedSampler()
    mock_resp = MagicMock()
    mock_resp.text = json.dumps([
        {"id": "poem_0000", "verified": True, "reason": "诗名作者对"},
        {"id": "poem_0001", "verified": True, "reason": "OK"},
        {"id": "poem_0002", "verified": False, "reason": "作者朝代错"},
    ])
    mock_resp.usage = MagicMock(input_tokens=10, output_tokens=20)
    with patch("src.knowledge_base.sampler.MinimaxClient.complete", return_value=mock_resp):
        verified = sampler.verify_batch(seeds)
    by_id = {s.id: s for s in verified}
    assert by_id["poem_0000"].verified is True
    assert by_id["poem_0001"].verified is True
    assert by_id["poem_0002"].verified is False


def test_sampler_passing_threshold(tmp_path, monkeypatch):
    monkeypatch.setenv("MINIMAX_API_KEY", "test_key")
    seeds = [make_seed(f"poem_{i:04d}") for i in range(10)]
    sampler = SeedSampler(sampling_size=10, pass_threshold=0.5)
    mock_resp = MagicMock()
    mock_resp.text = json.dumps([
        {"id": f"poem_{i:04d}", "verified": i < 6, "reason": ""}
        for i in range(10)
    ])
    mock_resp.usage = MagicMock(input_tokens=10, output_tokens=20)
    with patch("src.knowledge_base.sampler.MinimaxClient.complete", return_value=mock_resp):
        is_acceptable, ratio = sampler.acceptable(seeds)
    assert is_acceptable is True
    assert ratio == 0.6
