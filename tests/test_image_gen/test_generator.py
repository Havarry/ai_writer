"""测试图片生成器。"""
import pytest
from unittest.mock import patch
from pathlib import Path
from src.image_gen.generator import ImageGenerator, ImageResult, ImageGenError


@pytest.fixture
def gen(tmp_path, monkeypatch):
    monkeypatch.setenv("MINIMAX_API_KEY", "test_key")
    return ImageGenerator(output_dir=tmp_path)


# ---- happy path ----

def test_generator_uses_default_model(monkeypatch):
    monkeypatch.setenv("MINIMAX_API_KEY", "test_key")
    g = ImageGenerator()
    assert g.model is not None
    assert "image" in g.model.lower() or len(g.model) > 0


def test_generate_image_returns_path(gen, monkeypatch):
    monkeypatch.setattr(
        "src.image_gen.generator._save_to_disk",
        lambda url, path: Path(path).write_bytes(b"fake") or path,
    )
    fake_response = {"data": [{"url": "http://test.com/img.png"}]}
    with patch.object(gen, "_call_api", return_value=fake_response):
        result = gen.generate(prompt="古风", filename="test.png", size="1024x1024")
    assert result.path.exists()
    assert result.url == "http://test.com/img.png"
    assert result.used_fallback is False


# ---- 异常路径（关键合约） ----

def test_generate_falls_back_on_empty_data(gen):
    """API 返回 200 + 空 data，应降级而非抛异常。"""
    with patch.object(gen, "_call_api", return_value={"data": []}):
        result = gen.generate_with_fallback(prompt="x", filename="x.png")
    assert result.used_fallback is True
    assert result.path.exists()
    assert result.url == ""


def test_generate_falls_back_on_missing_url(gen):
    """API 返回 200 + data[0] 无 url，应降级。"""
    with patch.object(gen, "_call_api", return_value={"data": [{}]}):
        result = gen.generate_with_fallback(prompt="x", filename="x.png")
    assert result.used_fallback is True


def test_generate_falls_back_on_data_not_list(gen):
    """API 返回 data 不是 list，应降级。"""
    with patch.object(gen, "_call_api", return_value={"data": "not a list"}):
        result = gen.generate_with_fallback(prompt="x", filename="x.png")
    assert result.used_fallback is True


def test_generate_falls_back_on_network_error(gen):
    """网络/超时/4xx 抛 requests.RequestException，应降级。"""
    import requests
    with patch.object(gen, "_call_api", side_effect=requests.ConnectionError("timeout")):
        result = gen.generate_with_fallback(prompt="x", filename="x.png")
    assert result.used_fallback is True


# ---- path traversal 防御 ----

def test_generate_strips_path_traversal(gen, monkeypatch):
    """filename 含 ../ 会被剥到 basename。"""
    monkeypatch.setattr(
        "src.image_gen.generator._save_to_disk",
        lambda url, path: Path(path).write_bytes(b"x") or path,
    )
    with patch.object(gen, "_call_api", return_value={"data": [{"url": "http://x/1"}]}):
        result = gen.generate(prompt="x", filename="../../etc/passwd")
    # 结果路径应在 output_dir 下，不是 /etc/passwd
    assert result.path.parent == gen.output_dir
    assert "etc" not in str(result.path)  # 不会写到 /etc