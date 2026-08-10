"""测试 Kimi 预审器（mock Kimi 客户端）。"""
import json
import pytest
from unittest.mock import MagicMock, patch
from src.reviewer.reviewer import Reviewer, PlatformReview
from src.writer.platforms.base import PlatformContent
from src.knowledge_base.models import Seed


def make_content(platform: str, body: str = "内容") -> PlatformContent:
    return PlatformContent(
        platform=platform, title="标题", body=body, tags=[], image_prompts=["x"],
        meta={"seed_id": "poem_0001", "tone": "学术"},
    )


def make_seed() -> Seed:
    return Seed(
        id="poem_0001", poem_title="静夜思", poem_author="李白", poem_dynasty="唐",
        poem_content="床前明月光", cold_fact_brief="床是胡床", cold_fact_detail="胡床由西域传入",
    )


def test_reviewer_runs_all_4_checks():
    reviewer = Reviewer()
    contents = {
        "wechat": make_content("wechat", "x" * 2000),
        "xiaohongshu": make_content("xiaohongshu", "x" * 300),
    }
    fake_result = {"pass": True, "issues": [], "score": 0.05}
    with patch.object(reviewer.kimi, "check", return_value=fake_result):
        result = reviewer.review(contents, seed=make_seed())
    assert "wechat" in result.platforms
    assert "xiaohongshu" in result.platforms
    assert result.platforms["wechat"].sensitivity["pass"] is True
    assert result.platforms["wechat"].ai_flavor["score"] == 0.05


def test_reviewer_handles_kimi_failure_gracefully():
    reviewer = Reviewer()
    contents = {"wechat": make_content("wechat")}
    with patch.object(reviewer.kimi, "check", side_effect=Exception("kimi down")):
        result = reviewer.review(contents, seed=make_seed())
    # 失败不抛异常，sensitivity 应有"未审"理由
    assert "未审" in str(result.platforms["wechat"].sensitivity.get("reason", "")) or \
           result.platforms["wechat"].sensitivity.get("pass") is True


def test_reviewer_saves_report(tmp_path, monkeypatch):
    monkeypatch.setattr("src.reviewer.reviewer.data_dir", lambda: tmp_path)
    reviewer = Reviewer()
    contents = {"wechat": make_content("wechat", "x" * 2000)}
    fake_result = {"pass": True, "issues": []}
    with patch.object(reviewer.kimi, "check", return_value=fake_result):
        result = reviewer.review(contents, seed=make_seed(), date_str="2026-08-10")
    report_path = tmp_path / "review_reports" / "2026-08-10.json"
    assert report_path.exists()
