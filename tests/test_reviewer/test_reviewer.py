"""测试 Kimi 预审器（mock Kimi 客户端）。"""
import datetime
from unittest.mock import patch

from src.knowledge_base.models import Seed
from src.reviewer.kimi_client import KimiError
from src.reviewer.reviewer import PlatformReview, Reviewer
from src.writer.platforms.base import PlatformContent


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
    wechat_body = "x" * 2000
    contents = {
        "wechat": make_content("wechat", wechat_body),
        "xiaohongshu": make_content("xiaohongshu", "x" * 300),
    }
    fake_result = {"pass": True, "issues": [], "score": 0.05}
    with patch.object(reviewer.kimi, "check", return_value=fake_result) as mock_check:
        result = reviewer.review(contents, seed=make_seed())
    assert "wechat" in result.platforms
    assert "xiaohongshu" in result.platforms
    assert result.platforms["wechat"].sensitivity["pass"] is True
    assert result.platforms["wechat"].ai_flavor["score"] == 0.05

    format_prompts = [
        call.kwargs["prompt"]
        for call in mock_check.call_args_list
        if "正文长度：2000 字" in call.kwargs["prompt"]
    ]
    assert len(format_prompts) == 1
    assert f"正文内容：\n{wechat_body}" in format_prompts[0]


def test_reviewer_handles_kimi_failure_gracefully():
    """Kimi 抛异常时，_safe_check 返回带 reason='未审：...' 的兜底。"""
    reviewer = Reviewer()
    contents = {"wechat": make_content("wechat")}
    with patch.object(reviewer.kimi, "check", side_effect=Exception("kimi down")):
        result = reviewer.review(contents, seed=make_seed())
    reason = str(result.platforms["wechat"].sensitivity.get("reason", ""))
    assert "未审" in reason


def test_reviewer_handles_kimi_error_specifically():
    """KimiError 也要走兜底。"""
    reviewer = Reviewer()
    contents = {"wechat": make_content("wechat")}
    with patch.object(
        reviewer.kimi,
        "check",
        side_effect=KimiError("kimi bin missing"),
    ):
        result = reviewer.review(contents, seed=make_seed())
    assert "未审" in str(result.platforms["wechat"].sensitivity.get("reason", ""))


def test_reviewer_saves_report(tmp_path, monkeypatch):
    monkeypatch.setattr("src.reviewer.reviewer.data_dir", lambda: tmp_path)
    reviewer = Reviewer()
    contents = {"wechat": make_content("wechat", "x" * 2000)}
    fake_result = {"pass": True, "issues": []}
    with patch.object(reviewer.kimi, "check", return_value=fake_result):
        reviewer.review(contents, seed=make_seed(), date_str="2026-08-10")
    report_path = tmp_path / "review_reports" / "2026-08-10.json"
    assert report_path.exists()


def test_reviewer_date_str_defaults_to_today(monkeypatch, tmp_path):
    """不传 date_str 时报告日期应为今天。"""
    monkeypatch.setattr("src.reviewer.reviewer.data_dir", lambda: tmp_path)
    reviewer = Reviewer()
    contents = {"wechat": make_content("wechat", "x" * 2000)}
    fake_result = {"pass": True, "issues": []}
    with patch.object(reviewer.kimi, "check", return_value=fake_result):
        result = reviewer.review(contents, seed=make_seed())
    today = datetime.date.today().isoformat()
    assert result.date == today
    assert (tmp_path / "review_reports" / f"{today}.json").exists()


def test_reviewer_empty_contents_saves_empty_report(monkeypatch, tmp_path):
    """空 contents 时不崩，写空 report。"""
    monkeypatch.setattr("src.reviewer.reviewer.data_dir", lambda: tmp_path)
    reviewer = Reviewer()
    with patch.object(reviewer.kimi, "check") as mock_check:
        result = reviewer.review({}, seed=make_seed(), date_str="2026-08-10")
    assert result.platforms == {}
    mock_check.assert_not_called()
    assert (tmp_path / "review_reports" / "2026-08-10.json").exists()


def test_reviewer_partial_failure_saves_partial_report(monkeypatch, tmp_path):
    """一个平台 Kimi 失败，其他成功 — 报告仍写出。"""
    monkeypatch.setattr("src.reviewer.reviewer.data_dir", lambda: tmp_path)
    reviewer = Reviewer()
    wechat_body = "w" * 2000
    contents = {
        "wechat": make_content("wechat", wechat_body),
        "xiaohongshu": make_content("xiaohongshu", "x" * 300),
    }

    def maybe_fail(*args, **kwargs):
        if wechat_body in kwargs["prompt"]:
            raise Exception("kimi transient")
        return {"pass": True, "issues": [], "score": 0.05}

    with patch.object(reviewer.kimi, "check", side_effect=maybe_fail):
        result = reviewer.review(contents, seed=make_seed(), date_str="2026-08-10")
    assert "wechat" in result.platforms
    assert "xiaohongshu" in result.platforms
    assert "未审" in str(result.platforms["wechat"].sensitivity.get("reason", ""))
    assert result.platforms["xiaohongshu"].sensitivity["pass"] is True
    assert (tmp_path / "review_reports" / "2026-08-10.json").exists()


def test_all_pass_property():
    """all_pass 仅在 4 项都显式 pass=True 时为 True。"""
    full_pass = PlatformReview(
        platform="wechat",
        sensitivity={"pass": True}, ai_flavor={"pass": True, "score": 0.05},
        fact_check={"pass": True}, format_check={"pass": True},
    )
    assert full_pass.all_pass is True

    failed = PlatformReview(
        platform="wechat",
        sensitivity={"pass": True}, ai_flavor={"pass": False, "score": 0.8},
        fact_check={"pass": True}, format_check={"pass": True},
    )
    assert failed.all_pass is False

    missing_pass = PlatformReview(
        platform="wechat",
        sensitivity={}, ai_flavor={"pass": True, "score": 0.05},
        fact_check={"pass": True}, format_check={"pass": True},
    )
    assert missing_pass.all_pass is False
