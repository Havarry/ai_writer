"""Tests for curator integration with mmx search."""
import json
import subprocess
from unittest.mock import patch, MagicMock
import pytest
from src.knowledge_base.curator import Curator
from src.minimax_cli.errors import MmxError


def _completed(stdout="", returncode=0, stderr=""):
    p = MagicMock(spec=subprocess.CompletedProcess)
    p.returncode = returncode
    p.stdout = stdout
    p.stderr = stderr
    return p


def _fake_mmx_search_ok(organic_count=3):
    results = [
        {"title": f"标题{i}", "link": f"https://example.com/{i}", "snippet": f"片段{i}内容", "date": "2026-08-12"}
        for i in range(organic_count)
    ]
    def fake_run(cmd, **kwargs):
        return _completed(stdout=json.dumps({"organic": results}))
    return fake_run


def test_get_today_hot_returns_top3_concatenated():
    with patch("src.minimax_cli.runner.subprocess.run", side_effect=_fake_mmx_search_ok(3)):
        today_hot = Curator._get_today_hot_via_search(query="test")
    assert "标题0" in today_hot
    assert "片段1内容" in today_hot
    assert today_hot.count("\n") >= 2


def test_get_today_hot_falls_back_on_mmx_error():
    def fake_run(cmd, **kwargs):
        raise MmxError("mmx CLI timed out")
    with patch("src.minimax_cli.runner.subprocess.run", side_effect=fake_run):
        today_hot = Curator._get_today_hot_via_search(query="test")
    assert today_hot == "无"


def test_get_today_hot_falls_back_on_empty_results():
    def fake_run(cmd, **kwargs):
        return _completed(stdout=json.dumps({"organic": []}))
    with patch("src.minimax_cli.runner.subprocess.run", side_effect=fake_run):
        today_hot = Curator._get_today_hot_via_search(query="test")
    assert today_hot == "无"


def test_get_today_hot_uses_default_query_when_unspecified():
    captured = {}
    def fake_run(cmd, **kwargs):
        captured["cmd"] = cmd
        return _completed(stdout=json.dumps({"organic": []}))
    with patch("src.minimax_cli.runner.subprocess.run", side_effect=fake_run):
        Curator._get_today_hot_via_search()
    q_idx = captured["cmd"].index("--q")
    assert captured["cmd"][q_idx + 1]  # some default query string
