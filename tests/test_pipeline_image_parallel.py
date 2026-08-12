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
    """12 images × 0.05s each; parallel with 4 workers should be much faster than serial."""
    from src.pipeline import _generate_all_images

    contents = {
        "wechat": MagicMock(image_prompts=["p1", "p2"]),
        "xiaohongshu": MagicMock(image_prompts=[f"p{i}" for i in range(9)]),
        "douyin": MagicMock(image_prompts=["p1"]),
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

    # 12 images × 0.05s each
    # Serial: 0.6s; parallel 4 workers: ~0.15s
    # Use loose threshold (CI machines may be slow)
    assert elapsed < 0.4, f"too slow: {elapsed:.2f}s (should be ~0.15s with 4 workers)"
    # At least 2 concurrent calls observed
    assert concurrent_max >= 2, f"no parallelism observed: max concurrent = {concurrent_max}"
    # All 12 images accounted for
    total = sum(len(v) for v in result.values())
    assert total == 12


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

    # 2 results, one fallback
    assert len(result["wechat"]) == 2
    # Second result is the fallback for the failed one
    assert result["wechat"][0].used_fallback is False
    assert result["wechat"][1].used_fallback is True


def test_generate_all_images_preserves_order(tmp_path):
    """Results should be in same order as tasks list."""
    from src.pipeline import _generate_all_images

    contents = {"xiaohongshu": MagicMock(image_prompts=[f"card {i}" for i in range(9)])}

    def gen(*args, **kwargs):
        return ImageResult(
            path=tmp_path / "images" / Path(args[1]).name,
            url="", used_fallback=False,
            image_b64=args[1].split("_")[1].split(".")[0],  # embed filename index for assertion
        )

    with patch("src.pipeline.ImageGenerator") as MockGen:
        instance = MagicMock()
        instance.generate_with_fallback.side_effect = gen
        MockGen.return_value = instance

        result = _generate_all_images(contents, out_dir=tmp_path / "images")

    # 9 results in order 1..9
    indices = [int(r.image_b64) for r in result["xiaohongshu"]]
    assert indices == [1, 2, 3, 4, 5, 6, 7, 8, 9]


def test_generate_all_images_uses_correct_aspect_ratios(tmp_path):
    """Each platform gets its expected aspect_ratio."""
    from src.pipeline import _generate_all_images

    captured_aspects = []
    contents = {
        "wechat": MagicMock(image_prompts=["w1"]),
        "xiaohongshu": MagicMock(image_prompts=["x1"]),
        "toutiao": MagicMock(image_prompts=["t1"]),
        "zhihu": MagicMock(image_prompts=["z1"]),
        "douyin": MagicMock(image_prompts=["d1"]),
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
    assert "3:4" in captured_aspects  # xiaohongshu
    assert "3:2" in captured_aspects  # toutiao, zhihu
    assert "9:16" in captured_aspects  # douyin


def test_generate_all_images_empty_contents(tmp_path):
    """Empty contents returns empty dict."""
    from src.pipeline import _generate_all_images
    result = _generate_all_images({}, out_dir=tmp_path / "images")
    assert result == {}
