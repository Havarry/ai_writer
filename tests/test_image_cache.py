"""Tests for opt-in image generation cache."""
import hashlib
import subprocess
from pathlib import Path
from unittest.mock import patch, MagicMock
import pytest
from src.image_gen.generator import ImageGenerator


def _completed(stdout="", returncode=0, stderr=""):
    p = MagicMock(spec=subprocess.CompletedProcess)
    p.returncode = returncode
    p.stdout = stdout
    p.stderr = stderr
    return p


def _fake_mmx_writer(fake_bytes=b"GENERATED_JPG"):
    def fake_run(cmd, **kwargs):
        out_idx = cmd.index("--out")
        path = Path(cmd[out_idx + 1])
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(fake_bytes)
        return _completed()
    return fake_run


def _setup_cached_file(cache_dir, prompt, aspect, content=b"CACHED"):
    key = hashlib.sha256(f"{prompt}{aspect}".encode()).hexdigest()[:16]
    cache_file = cache_dir / f"{key}.jpg"
    cache_file.parent.mkdir(parents=True, exist_ok=True)
    cache_file.write_bytes(content)
    return cache_file


# ---- disabled by default ----

def test_cache_disabled_by_default_skips_mmx(tmp_path, monkeypatch):
    """When MINIMAX_IMAGE_CACHE=0 (default), mmx is called even if cache file exists."""
    monkeypatch.setenv("MINIMAX_IMAGE_CACHE", "0")
    monkeypatch.setenv("MINIMAX_API_KEY", "test")

    gen = ImageGenerator(output_dir=tmp_path)
    # Pre-populate cache
    cache_dir = Path("/tmp")  # dummy, since cache is disabled
    _setup_cached_file(cache_dir, "test prompt", "1:1")

    with patch("src.minimax_cli.runner.subprocess.run", side_effect=_fake_mmx_writer()) as mock_run:
        gen.generate("test prompt", "test.jpg", aspect_ratio="1:1")
    assert mock_run.called  # mmx was invoked


# ---- enabled: hit and miss ----

def test_cache_enabled_returns_cached_no_mmx(tmp_path, monkeypatch):
    """MINIMAX_IMAGE_CACHE=1 + cache hit = mmx NOT called."""
    monkeypatch.setenv("MINIMAX_IMAGE_CACHE", "1")
    monkeypatch.setenv("MINIMAX_API_KEY", "test")

    gen = ImageGenerator(output_dir=tmp_path)
    # Pre-populate cache under the generator's cache_dir (which defaults to project_root/data/image_cache)
    cache_dir = Path("/Users/wz/Documents/iFun/github/ai_writer/data/image_cache")
    cache_file = _setup_cached_file(cache_dir, "cached prompt", "1:1", b"CACHED_JPG")

    try:
        with patch("src.minimax_cli.runner.subprocess.run") as mock_run:
            result = gen.generate("cached prompt", "test.jpg", aspect_ratio="1:1")
        assert mock_run.call_count == 0
        assert result.path.read_bytes() == b"CACHED_JPG"
    finally:
        cache_file.unlink(missing_ok=True)


def test_cache_writes_on_success(tmp_path, monkeypatch):
    """Successful generation writes to cache."""
    monkeypatch.setenv("MINIMAX_IMAGE_CACHE", "1")
    monkeypatch.setenv("MINIMAX_API_KEY", "test")

    gen = ImageGenerator(output_dir=tmp_path)
    with patch("src.minimax_cli.runner.subprocess.run", side_effect=_fake_mmx_writer(b"GENERATED_JPG")):
        gen.generate("cache me", "test.jpg", aspect_ratio="1:1")

    key = hashlib.sha256(b"cache me1:1").hexdigest()[:16]
    cache_file = Path("/Users/wz/Documents/iFun/github/ai_writer/data/image_cache") / f"{key}.jpg"
    try:
        assert cache_file.exists()
        assert cache_file.read_bytes() == b"GENERATED_JPG"
    finally:
        cache_file.unlink(missing_ok=True)


def test_cache_different_aspect_ratio_different_key(tmp_path, monkeypatch):
    """Same prompt, different aspect ratio = different cache key."""
    monkeypatch.setenv("MINIMAX_IMAGE_CACHE", "1")
    monkeypatch.setenv("MINIMAX_API_KEY", "test")

    gen = ImageGenerator(output_dir=tmp_path)
    with patch("src.minimax_cli.runner.subprocess.run", side_effect=_fake_mmx_writer()):
        gen.generate("same", "a.jpg", aspect_ratio="1:1")
        gen.generate("same", "b.jpg", aspect_ratio="16:9")

    cache_dir = Path("/Users/wz/Documents/iFun/github/ai_writer/data/image_cache")
    key_1_1 = hashlib.sha256(b"same1:1").hexdigest()[:16]
    key_16_9 = hashlib.sha256(b"same16:9").hexdigest()[:16]
    try:
        assert (cache_dir / f"{key_1_1}.jpg").exists()
        assert (cache_dir / f"{key_16_9}.jpg").exists()
        assert key_1_1 != key_16_9
    finally:
        (cache_dir / f"{key_1_1}.jpg").unlink(missing_ok=True)
        (cache_dir / f"{key_16_9}.jpg").unlink(missing_ok=True)
