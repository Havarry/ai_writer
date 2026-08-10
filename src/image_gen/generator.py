"""MiniMax 图片生成器。"""
import requests
from dataclasses import dataclass
from pathlib import Path
from typing import Optional
from src.utils.config import get, project_root


DEFAULT_FALLBACK_STYLE = (
    "古风水墨画，留白多，淡雅，"
    "适合文化类内容，无具体人物"
)


def _save_to_disk(url: str, path: Path) -> Path:
    """下载图片到本地（生产路径），测试里被 mock 掉。"""
    resp = requests.get(url, timeout=30)
    resp.raise_for_status()
    path.write_bytes(resp.content)
    return path


@dataclass
class ImageResult:
    path: Path
    url: str
    used_fallback: bool = False


class ImageGenerator:
    def __init__(
        self,
        api_key: Optional[str] = None,
        base_url: Optional[str] = None,
        model: Optional[str] = None,
        output_dir: Optional[Path] = None,
    ):
        self.api_key = api_key or get("MINIMAX_API_KEY", required=True)
        self.base_url = base_url or get("MINIMAX_BASE_URL", "https://api.minimaxi.com/v1")
        self.model = model or get("MINIMAX_IMAGE_MODEL", "image-01")
        self.output_dir = output_dir or (project_root() / "output" / "images")
        self.output_dir.mkdir(parents=True, exist_ok=True)

    def _call_api(self, prompt: str, size: str) -> dict:
        """调 MiniMax 图片生成 API。"""
        # 实际 URL 与 payload 需根据 MiniMax 文档调整
        url = f"{self.base_url}/image_generation"
        resp = requests.post(
            url,
            headers={
                "Authorization": f"Bearer {self.api_key}",
                "Content-Type": "application/json",
            },
            json={
                "model": self.model,
                "prompt": prompt,
                "size": size,
            },
            timeout=60,
        )
        resp.raise_for_status()
        return resp.json()

    def generate(
        self, prompt: str, filename: str, size: str = "1024x1024"
    ) -> ImageResult:
        path = self.output_dir / filename
        data = self._call_api(prompt, size)
        url = data["data"][0]["url"]
        _save_to_disk(url, path)
        return ImageResult(path=path, url=url, used_fallback=False)

    def generate_with_fallback(
        self, prompt: str, filename: str, size: str = "1024x1024"
    ) -> ImageResult:
        try:
            return self.generate(prompt, filename, size)
        except Exception:
            path = self.output_dir / filename
            path.write_bytes(b"")  # 占位
            return ImageResult(
                path=path, url="", used_fallback=True,
            )
