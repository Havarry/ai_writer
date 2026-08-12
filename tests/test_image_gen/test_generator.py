"""测试图片生成器（mmx CLI subprocess wrapper）。

mmx 1.0.19 真实行为：--out <path> 让 mmx 直接写 JPEG 到指定路径，
stdout 是 {"saved": [...]} 元数据。测试 fake_run 模拟 mmx 写文件。
"""
import subprocess
import pytest
from unittest.mock import patch, MagicMock
from pathlib import Path

from src.image_gen.generator import ImageGenerator, ImageResult
from src.minimax_cli.errors import MmxError


@pytest.fixture
def gen(tmp_path, monkeypatch):
    monkeypatch.setenv("MINIMAX_API_KEY", "test_key")
    return ImageGenerator(output_dir=tmp_path)


def _completed(stdout: str = '{"saved": ["x.png"]}', returncode: int = 0, stderr: str = "") -> MagicMock:
    p = MagicMock(spec=subprocess.CompletedProcess)
    p.returncode = returncode
    p.stdout = stdout
    p.stderr = stderr
    return p


def _fake_jpeg_bytes() -> bytes:
    """Minimal JPEG header so the file is non-zero."""
    return b"\xff\xd8\xff\xe0FAKE_JPEG_BYTES_HERE" + b"\x00" * 100


def _fake_mmx_writer(fake_bytes=_fake_jpeg_bytes()):
    """Return a fake_run function that mimics mmx CLI: writes fake_bytes to --out path."""
    def fake_run(cmd, **kwargs):
        # Find --out flag
        out_idx = cmd.index("--out")
        out_path = Path(cmd[out_idx + 1])
        out_path.parent.mkdir(parents=True, exist_ok=True)
        out_path.write_bytes(fake_bytes)
        return _completed(stdout=f'{{"saved": ["{out_path.name}"]}}')
    return fake_run


# ---- happy path ----

def test_generate_image_returns_path_with_real_jpeg(gen):
    """mmx writes JPEG to --out path; generator should report that path."""
    def fake_run(cmd, **kwargs):
        out_idx = cmd.index("--out")
        out_path = Path(cmd[out_idx + 1])
        out_path.write_bytes(_fake_jpeg_bytes())
        return _completed(stdout=f'{{"saved": ["{out_path.name}"]}}')

    with patch("src.minimax_cli.runner.subprocess.run", side_effect=fake_run):
        result = gen.generate(prompt="x", filename="test.png", aspect_ratio="1:1")
    assert result.path.exists()
    assert result.path.stat().st_size > 0
    assert result.used_fallback is False


# ---- 异常路径（关键合约） ----

def test_generate_falls_back_on_missing_file(gen):
    """mmx returns 0 but doesn't write file: should fall back, not raise."""
    def fake_run(cmd, **kwargs):
        # don't write anything
        return _completed(stdout='{"saved": []}')
    with patch("src.minimax_cli.runner.subprocess.run", side_effect=fake_run):
        result = gen.generate_with_fallback(prompt="x", filename="x.png")
    assert result.used_fallback is True
    assert result.path.exists()
    content = result.path.read_text()
    assert "图片未生成" in content


def test_generate_falls_back_on_empty_file(gen):
    """mmx writes zero-byte file: should fall back."""
    def fake_run(cmd, **kwargs):
        out_idx = cmd.index("--out")
        out_path = Path(cmd[out_idx + 1])
        out_path.write_bytes(b"")
        return _completed()
    with patch("src.minimax_cli.runner.subprocess.run", side_effect=fake_run):
        result = gen.generate_with_fallback(prompt="x", filename="x.png")
    assert result.used_fallback is True


def test_generate_falls_back_on_mmx_error(gen):
    """mmx CLI raises MmxError, should fall back."""
    def fake_run(cmd, **kwargs):
        raise MmxError("mmx CLI auth failure: invalid api key")
    with patch("src.minimax_cli.runner.subprocess.run", side_effect=fake_run):
        result = gen.generate_with_fallback(prompt="x", filename="x.png")
    assert result.used_fallback is True
    content = result.path.read_text()
    assert "图片未生成" in content
    assert "auth failure" in content


def test_generate_falls_back_on_nonzero_exit(gen):
    """mmx returns non-zero exit: classifier raises, generator falls back."""
    def fake_run(cmd, **kwargs):
        return _completed(returncode=1, stderr="boom")
    with patch("src.minimax_cli.runner.subprocess.run", side_effect=fake_run):
        result = gen.generate_with_fallback(prompt="x", filename="x.png")
    assert result.used_fallback is True


# ---- _call_api 命令行参数 ----

def test_call_api_uses_mmx_image_generate(gen):
    captured = {}
    def fake_run(cmd, **kwargs):
        captured["cmd"] = cmd
        out_idx = cmd.index("--out")
        Path(cmd[out_idx + 1]).write_bytes(_fake_jpeg_bytes())
        return _completed()
    with patch("src.minimax_cli.runner.subprocess.run", side_effect=fake_run):
        gen.generate("x", "x.png", aspect_ratio="1:1")
    cmd = captured["cmd"]
    assert cmd[0] == "mmx"
    assert cmd[1] == "image"
    assert cmd[2] == "generate"


def test_call_api_sends_correct_args(gen):
    """Must pass --prompt, --aspect-ratio, --out <absolute path>."""
    captured = {}
    def fake_run(cmd, **kwargs):
        captured["cmd"] = cmd
        out_idx = cmd.index("--out")
        Path(cmd[out_idx + 1]).write_bytes(_fake_jpeg_bytes())
        return _completed()

    with patch("src.minimax_cli.runner.subprocess.run", side_effect=fake_run):
        gen.generate("cat on sofa", "x.png", aspect_ratio="3:4")

    cmd = captured["cmd"]
    def _arg(flag):
        i = cmd.index(flag)
        return cmd[i + 1]

    assert _arg("--prompt") == "cat on sofa"
    assert _arg("--aspect-ratio") == "3:4"
    assert Path(_arg("--out")).is_absolute()  # mmx requires absolute paths
    assert _arg("--out").endswith("x.png")


# ---- path traversal 防御 ----

def test_generate_strips_path_traversal(gen):
    """filename 含 ../ 会被剥到 basename。"""
    def fake_run(cmd, **kwargs):
        out_idx = cmd.index("--out")
        out_path = Path(cmd[out_idx + 1])
        out_path.write_bytes(_fake_jpeg_bytes())
        return _completed()

    with patch("src.minimax_cli.runner.subprocess.run", side_effect=fake_run):
        result = gen.generate(prompt="x", filename="../../etc/passwd")
    assert result.path.parent == gen.output_dir
    assert "etc" not in str(result.path)
    assert result.path.name == "passwd"
