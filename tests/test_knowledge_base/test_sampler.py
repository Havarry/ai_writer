"""测试种子抽检器。"""
import json
import random
import pytest
from unittest.mock import patch, MagicMock
from src.knowledge_base.sampler import SeedSampler, _validate_verdicts
from src.knowledge_base.models import Seed


def make_seed(id: str, title: str = "静夜思", verified: bool = False) -> Seed:
    return Seed(
        id=id, poem_title=title, poem_author="李白", poem_dynasty="唐",
        poem_content="床前明月光", cold_fact_brief="b", cold_fact_detail="d",
        verified=verified,
    )


def _mock_verdicts(mapping: dict) -> MagicMock:
    """mapping: {seed_id: bool} → mock response."""
    verdicts = [{"id": sid, "verified": v, "reason": ""} for sid, v in mapping.items()]
    r = MagicMock()
    r.text = json.dumps(verdicts, ensure_ascii=False)
    r.usage = MagicMock(input_tokens=10, output_tokens=20)
    return r


# --- 行为测试 ---

def test_pick_uses_random_sample(monkeypatch):
    monkeypatch.setenv("MINIMAX_API_KEY", "test_key")
    seeds = [make_seed(f"poem_{i:04d}") for i in range(10)]
    sampler = SeedSampler(sampling_size=3)
    with patch("random.sample", return_value=seeds[:3]) as mock_sample:
        picked = sampler.pick_for_verification(seeds)
    assert mock_sample.called
    args, _ = mock_sample.call_args
    assert args[0] == seeds  # 完整种群
    assert args[1] == 3       # 期望 k
    assert len(picked) == 3


def test_pick_with_injected_rng_is_deterministic(monkeypatch):
    monkeypatch.setenv("MINIMAX_API_KEY", "test_key")
    seeds = [make_seed(f"poem_{i:04d}") for i in range(5)]
    rng = random.Random(42)
    sampler = SeedSampler(sampling_size=3)
    picked = rng.sample(seeds, 3)  # reference (consumes one call)
    # 用同一 seed 的新 RNG，模拟"独立实验得到相同结果"
    rng2 = random.Random(42)
    picked2 = sampler.pick_for_verification(seeds, rng=rng2)
    assert [s.id for s in picked] == [s.id for s in picked2]


def test_pick_clamps_to_population(monkeypatch):
    monkeypatch.setenv("MINIMAX_API_KEY", "test_key")
    seeds = [make_seed(f"poem_{i:04d}") for i in range(2)]
    sampler = SeedSampler(sampling_size=10)  # 大于种群
    picked = sampler.pick_for_verification(seeds)
    assert len(picked) == 2


def test_verify_marks_pass_and_fail(monkeypatch):
    monkeypatch.setenv("MINIMAX_API_KEY", "test_key")
    seeds = [make_seed(f"poem_{i:04d}") for i in range(3)]
    sampler = SeedSampler()
    mock = _mock_verdicts({"poem_0000": True, "poem_0001": True, "poem_0002": False})
    with patch("src.knowledge_base.sampler.MinimaxClient.complete", return_value=mock):
        verified = sampler.verify_batch(seeds)
    by_id = {s.id: s for s in verified}
    assert by_id["poem_0000"].verified is True
    assert by_id["poem_0001"].verified is True
    assert by_id["poem_0002"].verified is False


def test_verify_strips_markdown_fence(monkeypatch):
    monkeypatch.setenv("MINIMAX_API_KEY", "test_key")
    seeds = [make_seed("poem_0000")]
    sampler = SeedSampler()
    fenced = '```json\n[{"id": "poem_0000", "verified": true, "reason": ""}]\n```'
    mock = MagicMock(text=fenced, usage=MagicMock(input_tokens=1, output_tokens=1))
    with patch("src.knowledge_base.sampler.MinimaxClient.complete", return_value=mock):
        verified = sampler.verify_batch(seeds)
    assert verified[0].verified is True


def test_acceptable_pass_rate(monkeypatch):
    monkeypatch.setenv("MINIMAX_API_KEY", "test_key")
    seeds = [make_seed(f"poem_{i:04d}") for i in range(10)]
    sampler = SeedSampler(sampling_size=10, pass_threshold=0.5)
    mock = _mock_verdicts({f"poem_{i:04d}": i < 6 for i in range(10)})
    with patch("src.knowledge_base.sampler.MinimaxClient.complete", return_value=mock):
        ok, ratio = sampler.acceptable(seeds)
    assert ok is True
    assert ratio == 0.6


def test_acceptable_fail_below_threshold(monkeypatch):
    monkeypatch.setenv("MINIMAX_API_KEY", "test_key")
    seeds = [make_seed(f"poem_{i:04d}") for i in range(10)]
    sampler = SeedSampler(sampling_size=10, pass_threshold=0.9)
    mock = _mock_verdicts({f"poem_{i:04d}": i < 6 for i in range(10)})
    with patch("src.knowledge_base.sampler.MinimaxClient.complete", return_value=mock):
        ok, ratio = sampler.acceptable(seeds)
    assert ok is False
    assert ratio == 0.6


# --- verdict schema 验证 ---

def test_validate_verdicts_rejects_non_bool():
    ok, err, _ = _validate_verdicts(
        [{"id": "x1", "verified": "true"}],  # 字符串而不是 bool
        {"x1"},
    )
    assert ok is False
    assert "bool" in err


def test_validate_verdicts_rejects_count_mismatch():
    ok, err, _ = _validate_verdicts(
        [{"id": "x1", "verified": True}],  # 只 1 条
        {"x1", "x2"},
    )
    assert ok is False
    assert "count" in err


def test_validate_verdicts_rejects_duplicate_id():
    # 数量匹配但同一 id 重复出现（而不是只验证一个 seed 时返回 2 条）
    ok, err, _ = _validate_verdicts(
        [{"id": "x1", "verified": True}, {"id": "x1", "verified": False}],
        {"x1", "x2"},
    )
    assert ok is False
    assert "duplicate" in err


def test_validate_verdicts_rejects_unknown_id():
    ok, err, _ = _validate_verdicts(
        [{"id": "x_ghost", "verified": True}],
        {"x1"},
    )
    assert ok is False
    assert "unknown" in err


def test_verify_batch_keeps_prior_value_on_malformed_response(monkeypatch):
    """verdict 校验失败时，verified 字段保留原值（保守策略）。"""
    monkeypatch.setenv("MINIMAX_API_KEY", "test_key")
    seeds = [make_seed("poem_0000", verified=True)]  # 原值 True
    sampler = SeedSampler()
    bad = MagicMock(text=json.dumps([{"id": "poem_0000", "verified": "yes"}]),
                    usage=MagicMock(input_tokens=1, output_tokens=1))
    with patch("src.knowledge_base.sampler.MinimaxClient.complete", return_value=bad):
        verified = sampler.verify_batch(seeds)
    assert verified[0].verified is True  # 保留原值


# --- 配置验证 ---

def test_invalid_sampling_size_raises(monkeypatch):
    monkeypatch.setenv("MINIMAX_API_KEY", "test_key")
    with pytest.raises(ValueError, match="sampling_size"):
        SeedSampler(sampling_size=0)


def test_negative_sampling_size_raises(monkeypatch):
    monkeypatch.setenv("MINIMAX_API_KEY", "test_key")
    with pytest.raises(ValueError):
        SeedSampler(sampling_size=-1)


def test_invalid_threshold_raises(monkeypatch):
    monkeypatch.setenv("MINIMAX_API_KEY", "test_key")
    with pytest.raises(ValueError, match="pass_threshold"):
        SeedSampler(pass_threshold=1.5)


def test_negative_threshold_raises(monkeypatch):
    monkeypatch.setenv("MINIMAX_API_KEY", "test_key")
    with pytest.raises(ValueError):
        SeedSampler(pass_threshold=-0.1)