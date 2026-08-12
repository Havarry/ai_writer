"""测试图片生成器（base64 模式）。"""
import base64
import json
import pytest
import requests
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


def test_generate_image_returns_path_base64(gen):
    """API 返回 base64 格式，应正确解码保存。"""
    fake_b64 = base64.b64encode(b"\x89PNG_FAKE_BYTES").decode()
    fake_response = {"data": {"image_base64": [fake_b64]}}
    with patch.object(gen, "_call_api", return_value=fake_response):
        result = gen.generate(prompt="古风", filename="test.png", aspect_ratio="1:1")
    assert result.path.exists()
    assert result.path.stat().st_size == len(b"\x89PNG_FAKE_BYTES")
    assert result.used_fallback is False


# ---- _extract_b64 各种格式 ----

def test_extract_b64_from_dict_with_image_base64():
    """官方格式：{"data": {"image_base64": [...]}}"""
    b64 = base64.b64encode(b"x").decode()
    out = ImageGenerator._extract_b64({"data": {"image_base64": [b64]}})
    assert out == b64


def test_extract_b64_from_list_with_b64_json():
    """兼容格式：{"data": [{"b64_json": "..."}]}"""
    b64 = base64.b64encode(b"x").decode()
    out = ImageGenerator._extract_b64({"data": [{"b64_json": b64}]})
    assert out == b64


def test_extract_b64_missing_raises():
    with pytest.raises(ImageGenError, match="image_base64"):
        ImageGenerator._extract_b64({"data": {}})


def test_extract_b64_empty_list_raises():
    with pytest.raises(ImageGenError):
        ImageGenerator._extract_b64({"data": {"image_base64": []}})


def test_extract_b64_missing_data_raises():
    with pytest.raises(ImageGenError, match="missing 'data'"):
        ImageGenerator._extract_b64({})


# ---- 异常路径（关键合约） ----

def test_generate_falls_back_on_empty_data(gen):
    """API 返回 200 + 空 data，应降级而非抛异常。"""
    with patch.object(gen, "_call_api", return_value={"data": {}}):
        result = gen.generate_with_fallback(prompt="x", filename="x.png")
    assert result.used_fallback is True
    assert result.path.exists()
    # 占位 SVG 内容
    content = result.path.read_text()
    assert "图片未生成" in content


def test_generate_falls_back_on_network_error(gen):
    """网络/超时/4xx 抛 requests.RequestException，应降级。"""
    with patch.object(gen, "_call_api", side_effect=requests.ConnectionError("timeout")):
        result = gen.generate_with_fallback(prompt="x", filename="x.png")
    assert result.used_fallback is True
    content = result.path.read_text()
    assert "图片未生成" in content
    assert "timeout" in content  # 错误信息透出


def test_generate_falls_back_on_http_500(gen):
    """API 返回 500 错误时降级。"""
    with patch.object(
        gen, "_call_api",
        side_effect=ImageGenError("HTTP 500: internal server error")
    ):
        result = gen.generate_with_fallback(prompt="x", filename="x.png")
    assert result.used_fallback is True


# ---- _call_api 端点 ----

def test_call_api_uses_correct_url(gen, monkeypatch):
    """端点必须是 {base_url}/image_generation（按官方 demo）。"""
    captured = {}

    def fake_post(url, **kwargs):
        captured["url"] = url
        r = MagicMock = type("R", (), {})()
        r.status_code = 200
        r.text = '{"data": {"image_base64": ["aGVsbG8="]}}'
        r.json = lambda: {"data": {"image_base64": ["aGVsbG8="]}}
        return r

    with patch("src.image_gen.generator.requests.post", side_effect=fake_post):
        gen.generate("x", "x.png", aspect_ratio="1:1")
    assert captured["url"] == "https://api.minimaxi.com/v1/image_generation"


def test_call_api_sends_correct_payload(gen, monkeypatch):
    """payload 必须含 model, prompt, aspect_ratio, response_format='base64'。"""
    captured = {}

    def fake_post(url, **kwargs):
        captured["json"] = kwargs.get("json")
        r = type("R", (), {})()
        r.status_code = 200
        r.text = '{"data": {"image_base64": ["aGVsbG8="]}}'
        r.json = lambda: {"data": {"image_base64": ["aGVsbG8="]}}
        return r

    with patch("src.image_gen.generator.requests.post", side_effect=fake_post):
        gen.generate("cat on sofa", "x.png", aspect_ratio="3:4")
    assert captured["json"]["model"] == "image-01"
    assert captured["json"]["prompt"] == "cat on sofa"
    assert captured["json"]["aspect_ratio"] == "3:4"
    assert captured["json"]["response_format"] == "base64"


# ---- path traversal 防御 ----

def test_generate_strips_path_traversal(gen, monkeypatch):
    """filename 含 ../ 会被剥到 basename。"""
    fake_b64 = base64.b64encode(b"x").decode()
    with patch.object(gen, "_call_api", return_value={"data": {"image_base64": [fake_b64]}}):
        result = gen.generate(prompt="x", filename="../../etc/passwd")
    assert result.path.parent == gen.output_dir
    assert "etc" not in str(result.path)
