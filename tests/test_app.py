"""测试仪表盘 API。"""
import datetime

from fastapi.testclient import TestClient

from src.app import app
from src.utils.config import output_dir

client = TestClient(app)


def test_root_returns_html_or_json():
    resp = client.get("/")
    assert resp.status_code == 200


def test_health():
    resp = client.get("/health")
    assert resp.status_code == 200
    assert resp.json()["status"] == "healthy"


def test_api_today_returns_structure(tmp_path, monkeypatch):
    monkeypatch.setattr("src.app.data_dir", lambda: tmp_path)
    (tmp_path / "output").mkdir()
    resp = client.get("/api/today")
    assert resp.status_code == 200
    data = resp.json()
    assert "date" in data
    assert "platforms" in data


def test_api_run_now_endpoint_exists():
    resp = client.post("/api/run-now")
    assert resp.status_code in (200, 202, 503)


def test_api_history_returns_list():
    resp = client.get("/api/history")
    assert resp.status_code == 200
    items = resp.json()
    assert isinstance(items, list)
    # 只返回 ISO 日期目录，不含 output/images 之类
    for item in items:
        datetime.date.fromisoformat(item["date"])


def test_api_file_rejects_path_outside_output():
    resp = client.get("/api/file", params={"path": "/etc/passwd"})
    assert resp.status_code == 403


def test_api_file_reads_markdown_in_output():
    md = output_dir() / "wechat.md"
    md.write_text("hello 内容", encoding="utf-8")
    try:
        resp = client.get("/api/file", params={"path": str(md)})
        assert resp.status_code == 200
        assert resp.text == "hello 内容"
    finally:
        md.unlink()
