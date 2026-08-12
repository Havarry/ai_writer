"""retry_one_image.py — 单独补一张图（用 MiniMax image-01 base64 模式）

用法：
  python scripts/retry_one_image.py <platform> [prompt] [aspect_ratio]

例：
  python scripts/retry_one_image.py wechat
  python scripts/retry_one_image.py wechat "刘邦佩剑图" 16:9
"""
import base64
import os
import re
import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]
os.chdir(PROJECT_ROOT)
sys.path.insert(0, str(PROJECT_ROOT))

# 激活 venv
venv_python = PROJECT_ROOT / ".venv" / "bin" / "python"
if venv_python.exists() and Path(sys.executable).resolve() != venv_python.resolve():
    os.execv(str(venv_python), [str(venv_python), __file__])


def main():
    if len(sys.argv) < 2:
        print("用法: python scripts/retry_one_image.py <platform> [prompt] [aspect_ratio]")
        print("  platform: wechat/xiaohongshu/toutiao/zhihu/douyin")
        print("  aspect_ratio: 16:9 (wechat) / 3:4 (xiaohongshu) / 3:2 (toutiao, zhihu) / 9:16 (douyin)")
        sys.exit(1)

    platform = sys.argv[1]
    default_aspects = {
        "wechat": "16:9", "xiaohongshu": "3:4",
        "toutiao": "3:2", "zhihu": "3:2", "douyin": "9:16",
    }
    prompt = sys.argv[2] if len(sys.argv) > 2 else "古风意境"
    aspect = sys.argv[3] if len(sys.argv) > 3 else default_aspects.get(platform, "1:1")

    import requests
    from src.utils.config import get
    key = get("MINIMAX_API_KEY", required=False)
    if not key:
        print("ERROR: MINIMAX_API_KEY not set")
        sys.exit(1)

    print(f"platform: {platform}")
    print(f"aspect_ratio: {aspect}")
    print(f"prompt: {prompt[:80]}...")

    # 从 markdown 提取该平台的 prompt（如果没指定）
    import re
    md_path = PROJECT_ROOT / "output" / "2026-08-11" / f"{platform}.md"
    if md_path.exists() and prompt == "古风意境":
        text = md_path.read_text(encoding="utf-8")
        m = re.search(r"!\[题图\]\((.+?)\)", text)
        if m:
            prompt = m.group(1)
            print(f"从 markdown 提取 prompt: {prompt[:80]}...")

    r = requests.post(
        "https://api.minimaxi.com/v1/image_generation",
        headers={"Authorization": f"Bearer {key}", "Content-Type": "application/json"},
        json={
            "model": "image-01",
            "prompt": prompt,
            "aspect_ratio": aspect,
            "response_format": "base64",
        },
        timeout=60,
    )
    if r.status_code != 200:
        print(f"FAILED: status={r.status_code}, body={r.text[:200]}")
        sys.exit(1)

    d = r.json()
    img_b64 = d["data"]["image_base64"][0]
    img = base64.b64decode(img_b64)
    img_path = PROJECT_ROOT / "output" / "2026-08-11" / "images" / f"{platform}_1.png"
    img_path.parent.mkdir(parents=True, exist_ok=True)
    img_path.write_bytes(img)
    print(f"OK: saved {len(img)} bytes to {img_path.relative_to(PROJECT_ROOT)}")


if __name__ == "__main__":
    main()
