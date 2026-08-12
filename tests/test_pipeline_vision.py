"""Tests for ImageGenerator.describe_image and pipeline vision soft-warn logic."""
import json
import subprocess
from pathlib import Path
from unittest.mock import patch, MagicMock
import pytest


def _completed(stdout="", returncode=0, stderr=""):
    p = MagicMock(spec=subprocess.CompletedProcess)
    p.returncode = returncode
    p.stdout = stdout
    p.stderr = ""
    return p


# ---- ImageGenerator.describe_image ----

def test_describe_image_calls_mmx_vision_describe(tmp_path):
    """describe_image should build cmd with --image + --prompt + --output json."""
    from src.image_gen.generator import ImageGenerator
    gen = ImageGenerator(output_dir=tmp_path)
    image = tmp_path / "test.jpg"
    image.write_bytes(b"x")

    captured = {}
    def fake_run(cmd, **kwargs):
        captured["cmd"] = cmd
        return _completed(stdout=json.dumps({
            "content": "描述",
            "base_resp": {"status_code": 0},
        }))

    with patch("src.minimax_cli.runner.subprocess.run", side_effect=fake_run):
        result = gen.describe_image(image, prompt="test prompt")
    assert result == "描述"
    assert captured["cmd"][0:3] == ["mmx", "vision", "describe"]
    assert captured["cmd"][captured["cmd"].index("--image") + 1].endswith("test.jpg")
    assert captured["cmd"][captured["cmd"].index("--prompt") + 1] == "用中文描述这张图。原 prompt: test prompt"
    assert captured["cmd"][captured["cmd"].index("--output") + 1] == "json"


def test_describe_image_returns_empty_on_failure(tmp_path):
    from src.image_gen.generator import ImageGenerator
    from src.minimax_cli.errors import MmxError
    gen = ImageGenerator(output_dir=tmp_path)
    image = tmp_path / "test.jpg"
    image.write_bytes(b"x")

    with patch("src.minimax_cli.runner.subprocess.run", side_effect=MmxError("timeout")):
        result = gen.describe_image(image, prompt="x")
    assert result == ""


def test_describe_image_handles_missing_file(tmp_path):
    from src.image_gen.generator import ImageGenerator
    gen = ImageGenerator(output_dir=tmp_path)
    result = gen.describe_image(tmp_path / "nonexistent.jpg", prompt="x")
    assert result == ""


# ---- heuristic mismatch detection ----

def test_vision_heuristic_detects_color_mismatch():
    from src.pipeline import _vision_heuristic_match
    assert _vision_heuristic_match(prompt="苹果", description="白色背景的苹果") is False


def test_vision_heuristic_passes_when_colors_align():
    from src.pipeline import _vision_heuristic_match
    assert _vision_heuristic_match(prompt="红色的苹果", description="红色的苹果") is True


def test_vision_heuristic_short_description_passes():
    from src.pipeline import _vision_heuristic_match
    assert _vision_heuristic_match(prompt="anything", description="苹果") is True