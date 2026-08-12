"""MiniMax image generation (mmx CLI subprocess wrapper).

Public API unchanged: ImageGenerator().generate(prompt, filename, aspect_ratio)
returns an ImageResult; generate_with_fallback() preserves the SVG-placeholder
fallback semantics so pipeline never breaks.
"""
import base64
from dataclasses import dataclass
from pathlib import Path
from typing import Callable, Optional
from src.minimax_cli.runner import _default_runner, classify_proc
from src.minimax_cli.image import _parse_image_response
from src.utils.config import project_root


class ImageGenError(ValueError):
    """Image generation returned unparseable content (distinct from rate/network errors)."""


@dataclass
class ImageResult:
    path: Path
    url: str  # legacy field; base64 mode leaves empty
    used_fallback: bool = False
    image_b64: str = ""  # debug


class ImageGenerator:
    def __init__(
        self,
        runner: Callable = _default_runner,
        output_dir: Optional[Path] = None,
        timeout: int = 60,
    ):
        self.runner = runner
        self.output_dir = output_dir or (project_root() / "output" / "images")
        self.output_dir.mkdir(parents=True, exist_ok=True)
        self.timeout = timeout

    def _call_api(self, prompt: str, aspect_ratio: str = "1:1") -> dict:
        """Call mmx image generate and parse stdout into {'b64': '...'}."""
        cmd = [
            "mmx", "image", "generate",
            "--prompt", prompt,
            "--aspect-ratio", aspect_ratio,
            "--output-format", "base64",
        ]
        proc = self.runner(cmd, timeout=self.timeout)
        classify_proc(proc, cmd=cmd)  # raises MmXError on failure
        return _parse_image_response(proc)

    @staticmethod
    def _save_b64(b64: str, path: Path) -> None:
        path.write_bytes(base64.b64decode(b64))

    def generate(
        self,
        prompt: str,
        filename: str,
        aspect_ratio: str = "1:1",
    ) -> ImageResult:
        """Generate a single image via mmx CLI."""
        safe_name = Path(filename).name
        path = self.output_dir / safe_name
        data = self._call_api(prompt, aspect_ratio=aspect_ratio)
        b64 = data["b64"]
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
        except Exception as e:
            safe_name = Path(filename).name
            path = self.output_dir / safe_name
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
            return ImageResult(path=path, url="", used_fallback=True)
