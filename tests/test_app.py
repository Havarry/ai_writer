"""测试仪表盘 API。"""
import datetime

from fastapi.testclient import TestClient
from src.app import app

client = TestClient(app)


def test_root_returns_html():
    resp = client.get("/")
    assert resp.status_code == 200
    assert "<html" in resp.text.lower()


def test_health():
    resp = client.get("/health")
    assert resp.status_code == 200
    assert resp.json()["status"] == "healthy"


def test_api_today_returns_structure(tmp_path, monkeypatch):
    monkeypatch.setattr("src.app.OUTPUT_ROOT", tmp_path)
    today = datetime.date.today().isoformat()
    (tmp_path / today).mkdir()  # 显式创建
    md = tmp_path / today / "wechat.md"
    md.write_text("# 测试\n内容", encoding="utf-8")
    resp = client.get("/api/today")
    assert resp.status_code == 200
    data = resp.json()
    assert "date" in data
    assert "platforms" in data
    assert data["platforms"]["wechat"]["status"] == "ready"
    assert data["platforms"]["xiaohongshu"]["status"] == "not_generated"


def test_api_today_does_not_create_dirs(monkeypatch, tmp_path):
    """GET /api/today 不应创建 output 目录。"""
    import os
    clean = tmp_path / "clean"
    monkeypatch.setattr("src.app.OUTPUT_ROOT", clean)
    assert not clean.exists()
    client.get("/api/today")
    assert not clean.exists()  # GET 没有副作用


def test_api_run_now_triggers_pipeline_in_background(monkeypatch):
    """POST 立刻返回 triggered，pipeline 在后台任务里跑（不阻塞请求）。"""
    calls = []
    # api_run_now 里是函数内 import，patch 模块属性即可生效
    monkeypatch.setattr("src.pipeline.run_pipeline", lambda date_str: calls.append(date_str))

    resp = client.post("/api/run-now")

    assert resp.status_code == 200
    body = resp.json()
    assert body["status"] == "triggered"
    assert body["date"] == datetime.date.today().isoformat()
    # TestClient 会在响应返回后执行 background task
    assert calls == [datetime.date.today().isoformat()]


def test_api_history_returns_iso_date_list(tmp_path, monkeypatch):
    monkeypatch.setattr("src.app.OUTPUT_ROOT", tmp_path)
    (tmp_path / "2026-08-10").mkdir()
    (tmp_path / "2026-08-09").mkdir()
    (tmp_path / "images").mkdir()  # 应该被过滤
    (tmp_path / "not-a-date").mkdir()  # 应该被过滤
    resp = client.get("/api/history")
    assert resp.status_code == 200
    dates = [d["date"] for d in resp.json()]
    assert "2026-08-10" in dates
    assert "2026-08-09" in dates
    assert "images" not in dates
    assert "not-a-date" not in dates


def test_api_file_blocks_path_traversal(monkeypatch, tmp_path):
    """非 .md 后缀应被 403。"""
    monkeypatch.setattr("src.app.OUTPUT_ROOT", tmp_path)
    resp = client.get("/api/file", params={"path": "/etc/passwd"})
    assert resp.status_code == 403


def test_api_file_blocks_path_outside_output(monkeypatch, tmp_path):
    """OUTPUT_ROOT 外的 .md 应被 403。"""
    monkeypatch.setattr("src.app.OUTPUT_ROOT", tmp_path)
    outside = tmp_path.parent / "evil.md"
    outside.write_text("evil", encoding="utf-8")
    resp = client.get("/api/file", params={"path": str(outside)})
    assert resp.status_code == 403


def test_api_file_reads_markdown_in_output(monkeypatch, tmp_path):
    """OUTPUT_ROOT 内的 .md 应可读。"""
    monkeypatch.setattr("src.app.OUTPUT_ROOT", tmp_path)
    day = tmp_path / "2026-08-10"
    day.mkdir()
    md = day / "wechat.md"
    md.write_text("# 内容", encoding="utf-8")
    resp = client.get("/api/file", params={"path": str(md)})
    assert resp.status_code == 200
    assert resp.text == "# 内容"


def test_api_today_handles_corrupted_review_json(monkeypatch, tmp_path):
    """data/review_reports/<today>.json 损坏时，/api/today 不崩。"""
    from src.utils.config import data_dir
    monkeypatch.setattr("src.app.OUTPUT_ROOT", tmp_path)
    reports = data_dir() / "review_reports"
    reports.mkdir(parents=True, exist_ok=True)
    today_file = reports / f"{__import__('datetime').date.today().isoformat()}.json"
    today_file.write_text("not json {{{", encoding="utf-8")
    resp = client.get("/api/today")
    assert resp.status_code == 200
    assert resp.json()["review"] == {}
