"""测试图片生成器。"""
import pytest
from unittest.mock import patch, MagicMock
from pathlib import Path
from src.image_gen.generator import ImageGenerator, ImageResult


def test_generator_uses_default_model(monkeypatch):
    monkeypatch.setenv("MINIMAX_API_KEY", "test_key")
    gen = ImageGenerator()
    assert gen.model is not None
    assert "image" in gen.model.lower() or len(gen.model) > 0


def test_generate_image_returns_path(tmp_path, monkeypatch):
    monkeypatch.setenv("MINIMAX_API_KEY", "test_key")
    monkeypatch.setattr(
        "src.image_gen.generator._save_to_disk",
        lambda url, path: Path(path).write_bytes(b"fake") or path,
    )
    gen = ImageGenerator(output_dir=tmp_path)
    fake_response = {"data": [{"url": "http://test.com/img.png"}]}
    with patch.object(gen, "_call_api", return_value=fake_response):
        result = gen.generate(prompt="古风", filename="test.png", size="1024x1024")
    assert result.path.exists()
    assert result.url == "http://test.com/img.png"


def test_generate_uses_fallback_on_error(tmp_path, monkeypatch):
    monkeypatch.setenv("MINIMAX_API_KEY", "test_key")
    monkeypatch.setattr(
        "src.image_gen.generator._save_to_disk",
        lambda url, path: Path(path).write_bytes(b"fallback") or path,
    )
    gen = ImageGenerator(output_dir=tmp_path)
    with patch.object(gen, "_call_api", side_effect=Exception("API 挂了")):
        result = gen.generate_with_fallback(
            prompt="古风", filename="x.png", size="1024x1024",
        )
    assert result.used_fallback is True
