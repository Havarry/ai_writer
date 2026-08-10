"""测试 writer 模块的共享 fixture。"""
import pytest


@pytest.fixture(autouse=True)
def _minimax_api_key(monkeypatch):
    """所有 writer 测试都需要 MINIMAX_API_KEY（adapter 构造时读）。"""
    monkeypatch.setenv("MINIMAX_API_KEY", "test_key")
