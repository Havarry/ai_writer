"""测试 config 加载器。"""
import os
from pathlib import Path
from src.utils.config import get, project_root, data_dir, output_dir


def test_project_root_exists():
    root = project_root()
    assert root.exists()
    assert (root / "config").exists()


def test_data_dir_creates_if_missing():
    d = data_dir()
    assert d.exists()
    assert d.is_dir()


def test_output_dir_with_date():
    d = output_dir("2026-08-10")
    assert d.exists()
    assert d.name == "2026-08-10"
    assert (d / "images").exists()


def test_get_returns_default():
    val = get("NON_EXISTENT_KEY", "default_value")
    assert val == "default_value"


def test_get_raises_when_required_missing():
    try:
        get("MISSING_KEY", required=True)
        assert False, "Should have raised"
    except RuntimeError as e:
        assert "MISSING_KEY" in str(e)