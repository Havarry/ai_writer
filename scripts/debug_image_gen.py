"""debug_image_gen.py — 调试 MiniMax 图片 API

直接测试 _call_api + _extract_url，告诉你为什么图片失败/成功。
"""
import os
import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]
os.chdir(PROJECT_ROOT)
sys.path.insert(0, str(PROJECT_ROOT))

# 激活 venv
venv_python = PROJECT_ROOT / ".venv" / "bin" / "python"
if venv_python.exists() and Path(sys.executable).resolve() != venv_python.resolve():
    os.execv(str(venv_python), [str(venv_python), __file__])

import requests
from src.utils.config import get
from src.image_gen.generator import ImageGenerator


def main():
    print("=== 1. 直接调图片 API（绕过 SDK）===")
    key = get("MINIMAX_API_KEY", required=False)
    if not key:
        print("ERROR: MINIMAX_API_KEY 未设置")
        return
    print(f"  key 前缀: {key[:20]}...")

    url = "https://api.minimaxi.com/image_generation"
    payload = {"model": "image-01", "prompt": "a white cat", "size": "1024x1024"}
    r = requests.post(
        url,
        headers={"Authorization": f"Bearer {key}", "Content-Type": "application/json"},
        json=payload,
        timeout=30,
    )
    print(f"  status: {r.status_code}")
    print(f"  body 前 600 字符: {r.text[:600]}")

    print("\n=== 2. 用 ImageGenerator 测（带 _extract_url）===")
    import tempfile
    with tempfile.TemporaryDirectory() as tmpdir:
        gen = ImageGenerator(output_dir=Path(tmpdir))
        try:
            result = gen.generate("a white cat", "test.png", "1024x1024")
            print(f"  OK: {result.path} ({result.path.stat().st_size} bytes)")
        except Exception as e:
            print(f"  ERR: {type(e).__name__}: {e}")

    print("\n=== 3. 测 generate_with_fallback（看 fallback 路径）===")
    with tempfile.TemporaryDirectory() as tmpdir:
        gen = ImageGenerator(output_dir=Path(tmpdir))
        result = gen.generate_with_fallback("a white cat", "test2.png", "1024x1024")
        print(f"  used_fallback: {result.used_fallback}")
        print(f"  path 大小: {result.path.stat().st_size} bytes")
        print(f"  path 内容前 100 字符: {result.path.read_text()[:100]}")


if __name__ == "__main__":
    main()
