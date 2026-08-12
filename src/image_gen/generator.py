"""MiniMax 图片生成器（base64 模式，避免 OSS 链接过期）。

按官方文档 (https://platform.minimaxi.com/docs/guides/image-generation)：
- 端点：POST {base_url}/image_generation（base_url 默认含 /v1）
- payload：model, prompt, aspect_ratio（如 "16:9"）, response_format="base64"
- 响应：{"data": {"image_base64": ["base64字符串", ...]}}

`generate_with_fallback` 是 pipeline 的主要入口：API 任何失败（限流、超时、
4xx/5xx、空 data、缺 base64、非 JSON 响应）都降级到占位 SVG，不让 pipeline 中断。
"""
import base64
from dataclasses import dataclass
from pathlib import Path
from typing import Optional
import requests
from src.utils.config import get, project_root


class ImageGenError(ValueError):
    """图片生成 API 返回内容无法解析（区别于限流/网络错误）。"""


@dataclass
class ImageResult:
    path: Path
    url: str  # 留作兼容，但 base64 模式不返回 url
    used_fallback: bool = False
    image_b64: str = ""  # 调试用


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

    def _call_api(self, prompt: str, aspect_ratio: str = "1:1") -> dict:
        """调 MiniMax 图片生成 API（base64 模式）。

        按官方 demo：URL = base_url + "/image_generation"
        payload: model, prompt, aspect_ratio, response_format="base64"
        """
        base = self.base_url.rstrip("/")
        url = base + "/image_generation"
        resp = requests.post(
            url,
            headers={
                "Authorization": f"Bearer {self.api_key}",
                "Content-Type": "application/json",
            },
            json={
                "model": self.model,
                "prompt": prompt,
                "aspect_ratio": aspect_ratio,
                "response_format": "base64",
            },
            timeout=60,
        )
        # 详细错误信息
        if resp.status_code != 200:
            raise ImageGenError(
                f"HTTP {resp.status_code}: {resp.text[:200]}"
            )
        try:
            return resp.json()
        except ValueError as e:
            raise ImageGenError(f"非 JSON 响应: {resp.text[:200]}") from e

    @staticmethod
    def _extract_b64(data: dict) -> str:
        """从 base64 模式响应抽第一张图。

        官方格式：{"data": {"image_base64": ["base64字符串", ...]}}
        也兼容：{"data": [{"b64_json": "..."}]} 或 [{"base64": "..."}]
        """
        items = data.get("data")
        if items is None:
            raise ImageGenError(f"API response missing 'data': {data!r}")
        # 字典格式：{"image_base64": [...]}
        if isinstance(items, dict):
            b64s = items.get("image_base64")
            if isinstance(b64s, list) and b64s:
                first = b64s[0]
                if isinstance(first, str) and first:
                    return first
            raise ImageGenError(f"API response data missing 'image_base64' list: {data!r}")
        # 列表格式（兼容）
        if isinstance(items, list) and items:
            first = items[0]
            if isinstance(first, dict):
                for key in ("b64_json", "base64", "image_base64"):
                    v = first.get(key)
                    if isinstance(v, str) and v:
                        return v
            elif isinstance(first, str) and first:
                return first
            raise ImageGenError(f"API response data[0] missing base64: {first!r}")
        raise ImageGenError(f"API response data not list or dict: {data!r}")

    def _save_b64(self, b64: str, path: Path) -> None:
        path.write_bytes(base64.b64decode(b64))

    def generate(
        self,
        prompt: str,
        filename: str,
        aspect_ratio: str = "1:1",
    ) -> ImageResult:
        """生成单张图（base64 模式，无 url 返回）。"""
        safe_name = Path(filename).name
        path = self.output_dir / safe_name
        data = self._call_api(prompt, aspect_ratio=aspect_ratio)
        b64 = self._extract_b64(data)
        self._save_b64(b64, path)
        return ImageResult(path=path, url="", used_fallback=False, image_b64=b64[:50])

    def generate_with_fallback(
        self,
        prompt: str,
        filename: str,
        aspect_ratio: str = "1:1",
    ) -> ImageResult:
        try:
            return self.generate(prompt, filename, aspect_ratio=aspect_ratio)
        except (
            requests.RequestException,
            ImageGenError,
            KeyError,
            IndexError,
            ValueError,
        ) as e:
            safe_name = Path(filename).name
            path = self.output_dir / safe_name
            # 写 SVG placeholder 让人能看出是 stub（非 0 字节陷阱）
            placeholder = (
                f'<?xml version="1.0"?>\n'
                f'<svg xmlns="http://www.w3.org/2000/svg" width="512" height="512" viewBox="0 0 512 512">\n'
                f'  <rect width="512" height="512" fill="#f5f5f5"/>\n'
                f'  <text x="256" y="240" font-size="20" text-anchor="middle" fill="#999">[图片未生成]</text>\n'
                f'  <text x="256" y="270" font-size="14" text-anchor="middle" fill="#bbb">{safe_name}</text>\n'
                f'  <text x="256" y="300" font-size="11" text-anchor="middle" fill="#ccc">prompt: {prompt[:60]}...</text>\n'
                f'  <text x="256" y="330" font-size="10" text-anchor="middle" fill="#e88">[err: {str(e)[:50]}]</text>\n'
                f'</svg>\n'
            )
            path.write_text(placeholder, encoding="utf-8")
            return ImageResult(
                path=path, url="", used_fallback=True,
            )
