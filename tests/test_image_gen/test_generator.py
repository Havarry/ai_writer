"""测试图片生成器（mmx CLI subprocess wrapper）。"""
import base64
import subprocess
import pytest
from unittest.mock import patch, MagicMock
from pathlib import Path

from src.image_gen.generator import ImageGenerator, ImageResult
from src.minimax_cli.errors import (
    MmxError,
    MmXUnexpectedError,
    MmXParseError,
)


@pytest.fixture
def gen(tmp_path, monkeypatch):
    monkeypatch.setenv("MINIMAX_API_KEY", "test_key")
    return ImageGenerator(output_dir=tmp_path)


def _completed(stdout: str = "aGVsbG8=", returncode: int = 0, stderr: str = "") -> MagicMock:
    """Helper: build a fake subprocess.CompletedProcess."""
    p = MagicMock(spec=subprocess.CompletedProcess)
    p.returncode = returncode
    p.stdout = stdout
    p.stderr = stderr
    return p


# ---- happy path ----

def test_generate_image_returns_path_base64(gen):
    """mmx 返回 raw base64 stdout，generator 应正确解码保存。"""
    fake_bytes = b"\x89PNG_FAKE_BYTES"
    fake_b64 = base64.b64encode(fake_bytes).decode()

    def fake_run(cmd, **kwargs):
        return _completed(stdout=fake_b64)

    with patch("src.minimax_cli.runner.subprocess.run", side_effect=fake_run):
        result = gen.generate(prompt="古风", filename="test.png", aspect_ratio="1:1")
    assert result.path.exists()
    assert result.path.stat().st_size == len(fake_bytes)
    assert result.used_fallback is False


# ---- 异常路径（关键合约） ----

def test_generate_falls_back_on_empty_stdout(gen):
    """mmx 返回 200 + 空 stdout，应降级而非抛异常。"""
    def fake_run(cmd, **kwargs):
        return _completed(stdout="")
    with patch("src.minimax_cli.runner.subprocess.run", side_effect=fake_run):
        result = gen.generate_with_fallback(prompt="x", filename="x.png")
    assert result.used_fallback is True
    assert result.path.exists()
    # 占位 SVG 内容
    content = result.path.read_text()
    assert "图片未生成" in content


def test_generate_falls_back_on_mmx_error(gen):
    """mmx CLI 抛 MmxError（auth/quota/timeout/parse/...），应降级。"""
    def fake_run(cmd, **kwargs):
        raise MmxError("mmx CLI auth failure: invalid api key")
    with patch("src.minimax_cli.runner.subprocess.run", side_effect=fake_run):
        result = gen.generate_with_fallback(prompt="x", filename="x.png")
    assert result.used_fallback is True
    content = result.path.read_text()
    assert "图片未生成" in content
    assert "auth failure" in content  # 错误信息透出


def test_generate_falls_back_on_nonzero_exit(gen):
    """mmx exit 非 0（已被 classify_proc 转 MmXUnexpectedError），应降级。"""
    def fake_run(cmd, **kwargs):
        # 让 runner 正常返回，但 classify_proc 会把它转成 MmXUnexpectedError
        return _completed(returncode=1, stderr="boom")
    with patch("src.minimax_cli.runner.subprocess.run", side_effect=fake_run):
        result = gen.generate_with_fallback(prompt="x", filename="x.png")
    assert result.used_fallback is True


# ---- _call_api 命令行参数 ----

def test_call_api_uses_mmx_image_generate(gen):
    """必须使用 mmx image generate 子命令。"""
    captured = {}

    def fake_run(cmd, **kwargs):
        captured["cmd"] = cmd
        return _completed(stdout="aGVsbG8=")

    with patch("src.minimax_cli.runner.subprocess.run", side_effect=fake_run):
        gen.generate("x", "x.png", aspect_ratio="1:1")
    cmd = captured["cmd"]
    assert cmd[0] == "mmx"
    assert cmd[1] == "image"
    assert cmd[2] == "generate"


def test_call_api_sends_correct_args(gen):
    """必须传入 --prompt, --aspect-ratio, --output-format base64。"""
    captured = {}

    def fake_run(cmd, **kwargs):
        captured["cmd"] = cmd
        return _completed(stdout="aGVsbG8=")

    with patch("src.minimax_cli.runner.subprocess.run", side_effect=fake_run):
        gen.generate("cat on sofa", "x.png", aspect_ratio="3:4")
    cmd = captured["cmd"]

    def _arg(flag):
        i = cmd.index(flag)
        return cmd[i + 1]

    assert _arg("--prompt") == "cat on sofa"
    assert _arg("--aspect-ratio") == "3:4"
    assert _arg("--output-format") == "base64"


# ---- path traversal 防御 ----

def test_generate_strips_path_traversal(gen):
    """filename 含 ../ 会被剥到 basename。"""
    fake_b64 = base64.b64encode(b"x").decode()

    def fake_run(cmd, **kwargs):
        return _completed(stdout=fake_b64)

    with patch("src.minimax_cli.runner.subprocess.run", side_effect=fake_run):
        result = gen.generate(prompt="x", filename="../../etc/passwd")
    assert result.path.parent == gen.output_dir
    assert "etc" not in str(result.path)
