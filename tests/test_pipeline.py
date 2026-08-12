"""测试主 pipeline（所有外部 API 都被 mock，测试不联网）。"""
import json
import sqlite3
from unittest.mock import MagicMock

import pytest

from src.knowledge_base.models import Seed
from src.pipeline import (
    ADAPTERS,
    _ensure_seeds,
    _init_db,
    _save_article_record,
    run_pipeline,
)
from src.reviewer.reviewer import PlatformReview, ReviewReport
from src.writer.platforms.base import PlatformContent


def make_platform_review(platform: str, passed: bool) -> PlatformReview:
    check = {"pass": passed}
    return PlatformReview(
        platform=platform,
        sensitivity=dict(check),
        ai_flavor=dict(check),
        fact_check=dict(check),
        format_check=dict(check),
    )


def make_seed(idx: int = 1) -> Seed:
    return Seed(
        id=f"poem_{idx:04d}", poem_title="静夜思", poem_author="李白", poem_dynasty="唐",
        poem_content="床前明月光", cold_fact_brief="床是胡床", cold_fact_detail="胡床由西域传入",
        verified=True, tags=["李白"],
    )


def make_content(platform: str, body_len: int, image_count: int = 1) -> PlatformContent:
    return PlatformContent(
        platform=platform,
        title="t" * 16,
        body="b" * body_len,
        tags=["古诗"],
        image_prompts=[f"{platform} 配图 {i}" for i in range(image_count)],
        meta={"tone": "学术"},
    )


# 各平台 render 的替身：正文长度按各平台约束给，配图数按 image_count（合计 13 张）
_FAKE_CONTENTS = {
    "wechat": (2000, 1),
    "xiaohongshu": (300, 9),
    "toutiao": (400, 1),
    "zhihu": (1000, 1),
    "douyin": (80, 1),
}


@pytest.fixture
def isolated_dirs(tmp_path, monkeypatch):
    """把 pipeline 用到的所有落盘路径重定向到 tmp_path，避免污染仓库 data/output。"""
    monkeypatch.setenv("MINIMAX_API_KEY", "test_key")  # adapter / ImageGenerator 构造时读
    monkeypatch.setattr("src.pipeline.data_dir", lambda: tmp_path)
    monkeypatch.setattr("src.utils.incident_log.data_dir", lambda: tmp_path)
    monkeypatch.setattr("src.knowledge_base.curator.data_dir", lambda: tmp_path)

    def fake_output_dir(date_str):
        p = tmp_path / date_str
        p.mkdir(parents=True, exist_ok=True)
        return p

    monkeypatch.setattr("src.pipeline.output_dir", fake_output_dir)
    return tmp_path


def read_incidents(tmp_path) -> list:
    path = tmp_path / "incidents.log"
    if not path.exists():
        return []
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines()]


def test_init_db_creates_table(isolated_dirs):
    tmp_path = isolated_dirs
    _init_db()
    assert (tmp_path / "articles.db").exists()
    with sqlite3.connect(str(tmp_path / "articles.db")) as conn:
        tables = conn.execute(
            "SELECT name FROM sqlite_master WHERE type='table'"
        ).fetchall()
    assert ("articles",) in tables


def test_ensure_seeds_survives_harvest_failure(isolated_dirs, monkeypatch):
    """采集失败时不抛异常，返回已有 seeds，并记一条 incident。"""
    tmp_path = isolated_dirs
    existing = [make_seed(1)]
    monkeypatch.setattr("src.pipeline.load_seeds", lambda p: existing)

    def boom(*args, **kwargs):
        raise RuntimeError("harvest 挂了")

    monkeypatch.setattr("src.pipeline.SeedHarvester", boom)

    seeds = _ensure_seeds(min_count=10)  # 只有 1 条 verified，会触发采集

    assert [s.id for s in seeds] == ["poem_0001"]
    incidents = read_incidents(tmp_path)
    assert [i["module"] for i in incidents] == ["harvester"]
    assert "harvest 挂了" in incidents[0]["error"]


def test_run_pipeline_end_to_end(isolated_dirs, monkeypatch):
    tmp_path = isolated_dirs
    # 10 条 verified seeds → _ensure_seeds 不触发采集（不联网）
    seeds = [make_seed(i) for i in range(1, 11)]
    monkeypatch.setattr("src.pipeline.load_seeds", lambda p: seeds)

    for platform, (body_len, image_count) in _FAKE_CONTENTS.items():
        monkeypatch.setattr(
            ADAPTERS[platform],
            "render",
            lambda self, seed, tone, today_hot="", _p=platform: make_content(
                _p, *_FAKE_CONTENTS[_p]
            ),
        )

    monkeypatch.setattr(
        "src.pipeline.Reviewer.review",
        lambda self, contents, seed, date_str=None: ReviewReport(
            date=date_str, seed_id=seed.id
        ),
    )
    images = []

    def _fake_gen(self, prompt, filename, aspect_ratio):
        images.append(filename)
        return MagicMock(used_fallback=False)

    monkeypatch.setattr(
        "src.pipeline.ImageGenerator.generate_with_fallback", _fake_gen
    )

    result = run_pipeline(date_str="2026-08-10")

    assert result["date"] == "2026-08-10"
    assert sorted(result["platforms"]) == sorted(ADAPTERS)
    assert result["seed"]["id"] in {s.id for s in seeds}
    assert result["review"]["seed_id"] == result["seed"]["id"]

    # 5 个平台的 markdown 都落盘了
    for platform in ADAPTERS:
        md = tmp_path / "2026-08-10" / f"{platform}.md"
        assert md.exists(), f"{platform}.md 未生成"
        assert md.read_text(encoding="utf-8").strip()

    # 配图共 13 张（公众号 1 + 小红书 9 + 头条 1 + 知乎 1 + 抖音 1）
    assert len(images) == 13

    # SQLite 应该有 5 条记录
    with sqlite3.connect(str(tmp_path / "articles.db")) as conn:
        rows = conn.execute(
            "SELECT platform, title, status FROM articles ORDER BY platform"
        ).fetchall()
    assert len(rows) == 5
    assert {r[0] for r in rows} == set(ADAPTERS)
    assert all(r[2] == "ready" for r in rows)

    # 全链路无异常 → 没有 incident
    assert read_incidents(tmp_path) == []


def test_run_pipeline_no_seed_returns_error(isolated_dirs, monkeypatch):
    """没有可用主题时优雅返回错误，不抛异常。"""
    tmp_path = isolated_dirs
    monkeypatch.setattr("src.pipeline.load_seeds", lambda p: [])
    monkeypatch.setattr("src.pipeline.SeedHarvester", lambda *a, **k: None)

    result = run_pipeline(date_str="2026-08-10")

    assert result["error"] == "无可用主题"
    assert "curator" in {i["module"] for i in read_incidents(tmp_path)}


def test_pipeline_handles_load_seeds_failure(isolated_dirs, monkeypatch):
    """seeds.json 损坏时不崩，记 incident 并返回 error dict。"""
    tmp_path = isolated_dirs

    def boom(path):
        raise ValueError("malformed JSON")

    monkeypatch.setattr("src.pipeline.load_seeds", boom)
    # 采集也走不通（不联网）
    monkeypatch.setattr("src.pipeline.SeedHarvester", lambda *a, **k: None)

    result = run_pipeline(date_str="2026-08-10")

    assert "error" in result
    modules = {i["module"] for i in read_incidents(tmp_path)}
    assert "load_seeds" in modules


def test_pipeline_handles_all_platforms_failing(isolated_dirs, monkeypatch):
    """5 平台 render 全挂时，platforms 为空、pipeline 不崩，5 条 incident 都在。"""
    tmp_path = isolated_dirs
    seeds = [make_seed(i) for i in range(1, 11)]
    monkeypatch.setattr("src.pipeline.load_seeds", lambda p: seeds)

    def boom(self, seed, tone, today_hot=""):
        raise RuntimeError("M3 down")

    for platform in ADAPTERS:
        monkeypatch.setattr(ADAPTERS[platform], "render", boom)

    monkeypatch.setattr(
        "src.pipeline.Reviewer.review",
        lambda self, contents, seed, date_str=None: ReviewReport(
            date=date_str, seed_id=seed.id
        ),
    )
    monkeypatch.setattr(
        "src.pipeline.ImageGenerator.generate_with_fallback",
        lambda self, prompt, filename, size: None,
    )

    result = run_pipeline(date_str="2026-08-10")

    assert result["platforms"] == []
    modules = {i["module"] for i in read_incidents(tmp_path)}
    for platform in ADAPTERS:
        assert f"platform_{platform}" in modules

    # DB 里 0 行，但表还在（没崩）
    with sqlite3.connect(str(tmp_path / "articles.db")) as conn:
        assert conn.execute("SELECT COUNT(*) FROM articles").fetchone()[0] == 0


def test_pipeline_handles_save_article_failure(isolated_dirs, monkeypatch):
    """SQLite 写失败时返回 warning 而不是抛异常，markdown 仍然保留。"""
    tmp_path = isolated_dirs
    seeds = [make_seed(i) for i in range(1, 11)]
    monkeypatch.setattr("src.pipeline.load_seeds", lambda p: seeds)

    for platform in ADAPTERS:
        monkeypatch.setattr(
            ADAPTERS[platform],
            "render",
            lambda self, seed, tone, today_hot="", _p=platform: make_content(
                _p, *_FAKE_CONTENTS[_p]
            ),
        )
    monkeypatch.setattr(
        "src.pipeline.Reviewer.review",
        lambda self, contents, seed, date_str=None: ReviewReport(
            date=date_str, seed_id=seed.id
        ),
    )
    monkeypatch.setattr(
        "src.pipeline.ImageGenerator.generate_with_fallback",
        lambda self, prompt, filename, size: None,
    )

    def boom(*args, **kwargs):
        raise sqlite3.OperationalError("database is locked")

    monkeypatch.setattr("src.pipeline._save_article_record", boom)

    result = run_pipeline(date_str="2026-08-10")

    assert "database is locked" in result["warning"]
    assert sorted(result["platforms"]) == sorted(ADAPTERS)
    assert "save_article" in {i["module"] for i in read_incidents(tmp_path)}
    # markdown 已经落盘了，不因为 DB 挂掉丢内容
    assert (tmp_path / "2026-08-10" / "wechat.md").exists()


def test_pipeline_handles_output_dir_failure(isolated_dirs, monkeypatch):
    """output_dir 建目录失败（如磁盘只读）时返回 error dict，不崩。"""
    tmp_path = isolated_dirs
    seeds = [make_seed(i) for i in range(1, 11)]
    monkeypatch.setattr("src.pipeline.load_seeds", lambda p: seeds)

    def boom(date_str):
        raise OSError("read-only file system")

    monkeypatch.setattr("src.pipeline.output_dir", boom)

    result = run_pipeline(date_str="2026-08-10")

    assert "output_dir failed" in result["error"]
    assert "output_dir" in {i["module"] for i in read_incidents(tmp_path)}


def test_save_article_record_status_per_platform(isolated_dirs, monkeypatch):
    """status 按平台分别算：ready / review_failed / markdown_failed。"""
    tmp_path = isolated_dirs
    _init_db()
    out_dir = tmp_path / "2026-08-10"
    out_dir.mkdir(parents=True, exist_ok=True)
    contents = {
        "wechat": make_content("wechat", 2000),
        "zhihu": make_content("zhihu", 1000),
        "douyin": make_content("douyin", 80),
    }
    # wechat / zhihu 落了盘，douyin 没有 → markdown_failed
    (out_dir / "wechat.md").write_text("x", encoding="utf-8")
    (out_dir / "zhihu.md").write_text("x", encoding="utf-8")

    review = ReviewReport(date="2026-08-10", seed_id="poem_0001")
    review.platforms = {
        "wechat": make_platform_review("wechat", True),
        "zhihu": make_platform_review("zhihu", False),
        "douyin": make_platform_review("douyin", True),
    }

    _save_article_record(
        "2026-08-10", make_seed(1), contents, review=review, out_dir=out_dir
    )

    with sqlite3.connect(str(tmp_path / "articles.db")) as conn:
        rows = dict(
            conn.execute("SELECT platform, status FROM articles").fetchall()
        )
    assert rows["wechat"] == "ready"
    assert rows["zhihu"] == "review_failed"
    assert rows["douyin"] == "markdown_failed"


def test_init_db_creates_date_index(isolated_dirs):
    tmp_path = isolated_dirs
    _init_db()
    with sqlite3.connect(str(tmp_path / "articles.db")) as conn:
        indexes = conn.execute(
            "SELECT name FROM sqlite_master WHERE type='index'"
        ).fetchall()
    assert ("idx_articles_date",) in indexes
