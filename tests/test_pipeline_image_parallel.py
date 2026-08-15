"""Tests for parallel image generation in pipeline."""
import subprocess
import threading
import time
from pathlib import Path
from unittest.mock import patch, MagicMock
import pytest
from src.image_gen.generator import ImageResult


def _completed(stdout="", returncode=0, stderr=""):
    p = MagicMock(spec=subprocess.CompletedProcess)
    p.returncode = returncode
    p.stdout = stdout
    p.stderr = stderr
    return p


def test_generate_all_images_uses_thread_pool(tmp_path):
    """2 images × 0.05s each; parallel with 2 workers should be fast."""
    from src.pipeline import _generate_all_images

    contents = {
        "wechat": MagicMock(image_prompts=["p1"]),
        "toutiao": MagicMock(image_prompts=["p1"]),
    }

    concurrent_max = 0
    current = 0
    lock = threading.Lock()

    def slow_gen(*args, **kwargs):
        nonlocal current, concurrent_max
        with lock:
            current += 1
            concurrent_max = max(concurrent_max, current)
        time.sleep(0.05)
        with lock:
            current -= 1
        return ImageResult(
            path=tmp_path / "images" / Path(args[1]).name,
            url="", used_fallback=False, image_b64="x",
        )

    with patch("src.pipeline.ImageGenerator") as MockGen:
        instance = MagicMock()
        instance.generate_with_fallback.side_effect = slow_gen
        MockGen.return_value = instance

        start = time.time()
        result = _generate_all_images(contents, out_dir=tmp_path / "images")
        elapsed = time.time() - start

    # 2 images × 0.05s each
    # Serial: 0.1s; parallel 2 workers: ~0.05s
    assert elapsed < 0.2, f"too slow: {elapsed:.2f}s (should be ~0.05s with 2 workers)"
    assert concurrent_max >= 2, f"no parallelism observed: max concurrent = {concurrent_max}"
    total = sum(len(v) for v in result.values())
    assert total == 2


def test_generate_all_images_handles_failure(tmp_path):
    """Failed generation should be logged + a fallback result appended."""
    from src.pipeline import _generate_all_images
    from src.minimax_cli.errors import MmxError

    contents = {"wechat": MagicMock(image_prompts=["p1", "p2"])}

    def flaky_gen(*args, **kwargs):
        if "1.png" in args[1]:
            raise MmxError("simulated failure")
        return ImageResult(
            path=tmp_path / "images" / Path(args[1]).name,
            url="", used_fallback=False, image_b64="x",
        )

    with patch("src.pipeline.ImageGenerator") as MockGen:
        instance = MagicMock()
        instance.generate_with_fallback.side_effect = flaky_gen
        MockGen.return_value = instance

        result = _generate_all_images(contents, out_dir=tmp_path / "images")

    assert len(result["wechat"]) == 2
    assert result["wechat"][0].used_fallback is False
    assert result["wechat"][1].used_fallback is True


def test_generate_all_images_uses_correct_aspect_ratios(tmp_path):
    """Each platform gets its expected aspect_ratio."""
    from src.pipeline import _generate_all_images

    captured_aspects = []
    contents = {
        "wechat": MagicMock(image_prompts=["w1"]),
        "toutiao": MagicMock(image_prompts=["t1"]),
    }

    def gen(*args, **kwargs):
        captured_aspects.append(kwargs.get("aspect_ratio"))
        return ImageResult(
            path=tmp_path / "images" / Path(args[1]).name,
            url="", used_fallback=False, image_b64="x",
        )

    with patch("src.pipeline.ImageGenerator") as MockGen:
        instance = MagicMock()
        instance.generate_with_fallback.side_effect = gen
        MockGen.return_value = instance

        _generate_all_images(contents, out_dir=tmp_path / "images")

    assert "16:9" in captured_aspects  # wechat
    assert "3:2" in captured_aspects  # toutiao


def test_generate_all_images_empty_contents(tmp_path):
    """Empty contents returns empty dict."""
    from src.pipeline import _generate_all_images
    result = _generate_all_images({}, out_dir=tmp_path / "images")
    assert result == {}
