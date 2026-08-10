"""测试主 pipeline（所有外部 API 都被 mock，测试不联网）。"""
import json
import sqlite3

import pytest

from src.knowledge_base.models import Seed
from src.pipeline import ADAPTERS, _ensure_seeds, _init_db, run_pipeline
from src.reviewer.reviewer import ReviewReport
from src.writer.platforms.base import PlatformContent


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
    monkeypatch.setattr(
        "src.pipeline.ImageGenerator.generate_with_fallback",
        lambda self, prompt, filename, size: images.append(filename),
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
