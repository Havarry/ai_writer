"""MiniMax image generation (mmx CLI subprocess wrapper).

Public API unchanged: ImageGenerator().generate(prompt, filename, aspect_ratio)
returns an ImageResult; generate_with_fallback() preserves the SVG-placeholder
fallback semantics so pipeline never breaks.

Real mmx 1.0.19 behavior (verified by probe):
- `mmx image generate --prompt ... --aspect-ratio ... --out <path>` writes the JPEG
  directly to <path>. Stdout is just `{"saved": ["..."]}` metadata — no base64.
- `--response-format base64` is silently ignored in 1.0.19 (CLI defaults to file save).
- The HTTP 404 we got earlier was mmx trying to map --response-format to a server
  param it didn't understand.

Strategy: pass `--out <absolute_path>` so mmx writes the image to our output_dir.
Then verify file exists and has non-zero size.
"""
import hashlib
import json
import os
from dataclasses import dataclass
from pathlib import Path
from typing import Callable, Optional
from src.minimax_cli.runner import _default_runner, classify_proc, retry_mmx
from src.minimax_cli.vision import _parse_vision_response
from src.utils.config import project_root


class ImageGenError(ValueError):
    """Image generation returned unparseable content (distinct from rate/network errors)."""


@dataclass
class ImageResult:
    path: Path
    url: str  # legacy field; unused
    used_fallback: bool = False
    image_b64: str = ""  # debug — first 50 bytes of file (not base64)


def _cache_key(prompt: str, aspect_ratio: str) -> str:
    """sha256(prompt + aspect)[:16]; deterministic, collision-resistant for short inputs."""
    return hashlib.sha256(f"{prompt}{aspect_ratio}".encode()).hexdigest()[:16]


def _cache_path(cache_dir: Path, key: str) -> Path:
    return cache_dir / f"{key}.jpg"


class ImageGenerator:
    def __init__(
        self,
        runner: Callable = _default_runner,
        output_dir: Optional[Path] = None,
        timeout: int = 60,
        cache_dir: Optional[Path] = None,
    ):
        self.runner = runner
        self.output_dir = output_dir or (project_root() / "output" / "images")
        self.output_dir.mkdir(parents=True, exist_ok=True)
        self.timeout = timeout
        # Image cache (opt-in via MINIMAX_IMAGE_CACHE=1)
        self.cache_enabled = os.environ.get("MINIMAX_IMAGE_CACHE", "0") == "1"
        if cache_dir is not None:
            self.cache_dir = Path(cache_dir)
        elif self.cache_enabled:
            self.cache_dir = project_root() / "data" / "image_cache"
        else:
            self.cache_dir = None
        if self.cache_dir:
            self.cache_dir.mkdir(parents=True, exist_ok=True)

    def _call_api(self, prompt: str, aspect_ratio: str = "1:1", out_path: Optional[Path] = None) -> dict:
        """Call mmx image generate; pass --out so mmx writes the JPEG to out_path."""
        cmd = [
            "mmx", "image", "generate",
            "--prompt", prompt,
            "--aspect-ratio", aspect_ratio,
            "--out", str(out_path),
        ]
        proc = self.runner(cmd, timeout=self.timeout)
        classify_proc(proc, cmd=cmd)  # raises MmXError on failure
        # stdout is JSON like {"saved": ["..."]} — not used; verify file instead
        try:
            return json.loads(proc.stdout or "{}")
        except json.JSONDecodeError:
            return {}

    def generate(
        self,
        prompt: str,
        filename: str,
        aspect_ratio: str = "1:1",
    ) -> ImageResult:
        """Generate a single image via mmx CLI. Uses cache when MINIMAX_IMAGE_CACHE=1."""
        safe_name = Path(filename).name
        path = self.output_dir / safe_name

        # Check cache (when enabled)
        if self.cache_enabled and self.cache_dir:
            cache_file = _cache_path(self.cache_dir, _cache_key(prompt, aspect_ratio))
            if cache_file.exists() and cache_file.stat().st_size > 0:
                path.write_bytes(cache_file.read_bytes())
                head = path.read_bytes()[:50]
                return ImageResult(
                    path=path, url="", used_fallback=False,
                    image_b64=head.decode("latin-1"),
                )

        # Generate
        self._call_api(prompt, aspect_ratio=aspect_ratio, out_path=path)
        if not path.exists() or path.stat().st_size == 0:
            raise ImageGenError(f"mmx CLI did not produce image at {path}")

        # Write to cache (when enabled)
        if self.cache_enabled and self.cache_dir:
            cache_file = _cache_path(self.cache_dir, _cache_key(prompt, aspect_ratio))
            cache_file.write_bytes(path.read_bytes())

        head = path.read_bytes()[:50]
        return ImageResult(path=path, url="", used_fallback=False, image_b64=head.decode("latin-1"))

    def generate_with_fallback(
        self,
        prompt: str,
        filename: str,
        aspect_ratio: str = "1:1",
    ) -> ImageResult:
        try:
            return retry_mmx(
                lambda: self.generate(prompt, filename, aspect_ratio=aspect_ratio),
                max_retries=2, initial_delay=2.0,
            )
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

    def describe_image(self, image_path, prompt: str, timeout: int = 30) -> str:
        """Call mmx vision describe on a generated image; return description string or '' on failure.

        Always best-effort: returns empty string on any error (missing file / MmXError / parse).
        """
        if not Path(image_path).exists():
            return ""
        try:
            cmd = [
                "mmx", "vision", "describe",
                "--image", str(image_path),
                "--prompt", f"用中文描述这张图。原 prompt: {prompt}",
                "--output", "json",
            ]
            proc = self.runner(cmd, timeout=timeout)
            classify_proc(proc, cmd=cmd)
            result = _parse_vision_response(proc)
            return result.description
        except Exception:
            return ""
