"""MiniMax 图片生成器。

`generate_with_fallback` 是 pipeline 的主要入口：API 任何失败（限流、超时、
4xx/5xx、空 data、缺 url、非 JSON 响应）都降级到占位空文件，不让 pipeline 中断。
"""
from dataclasses import dataclass
from pathlib import Path
from typing import Optional
import requests
from src.utils.config import get, project_root


class ImageGenError(ValueError):
    """图片生成 API 返回内容无法解析（区别于限流/网络错误）。"""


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

    @staticmethod
    def _extract_url(data: dict) -> str:
        """从 API 响应里抽 url。失败抛 ImageGenError。"""
        items = data.get("data")
        if not isinstance(items, list) or not items:
            raise ImageGenError(f"API response missing 'data' list: {data!r}")
        first = items[0]
        if not isinstance(first, dict):
            raise ImageGenError(f"API response data[0] not a dict: {first!r}")
        url = first.get("url")
        if not isinstance(url, str) or not url:
            raise ImageGenError(f"API response data[0] missing 'url': {first!r}")
        return url

    def generate(
        self, prompt: str, filename: str, size: str = "1024x1024"
    ) -> ImageResult:
        # 防 path traversal：只取 basename
        safe_name = Path(filename).name
        path = self.output_dir / safe_name
        data = self._call_api(prompt, size)
        url = self._extract_url(data)
        _save_to_disk(url, path)
        return ImageResult(path=path, url=url, used_fallback=False)

    def generate_with_fallback(
        self, prompt: str, filename: str, size: str = "1024x1024"
    ) -> ImageResult:
        try:
            return self.generate(prompt, filename, size)
        except (
            requests.RequestException,
            ImageGenError,
            KeyError,
            IndexError,
            ValueError,
        ) as e:
            safe_name = Path(filename).name
            path = self.output_dir / safe_name
            path.write_bytes(b"")
            return ImageResult(
                path=path, url="", used_fallback=True,
            )