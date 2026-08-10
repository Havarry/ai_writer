"""Kimi CLI subprocess 封装。"""
import json
import subprocess
import shutil
from typing import Optional


class KimiError(Exception):
    """Kimi CLI 调用错误。"""
    pass


class KimiClient:
    def __init__(self, binary_path: Optional[str] = None, timeout: int = 60):
        self.binary_path = binary_path or shutil.which("kimi") or "kimi"
        self.timeout = timeout

    def check(self, prompt_template: str, content: str) -> dict:
        """调 kimi CLI 跑预审，返回解析后的 dict。

        prompt_template 用 {content} 占位接收正文。
        """
        prompt = prompt_template.format(content=content)
        cmd = [
            self.binary_path,
            "--print",
            "--output", "json",
            "--prompt", prompt,
        ]
        try:
            proc = subprocess.run(
                cmd,
                capture_output=True,
                text=True,
                timeout=self.timeout,
            )
        except subprocess.TimeoutExpired as e:
            raise KimiError(f"kimi timeout after {self.timeout}s") from e
        except FileNotFoundError as e:
            raise KimiError(f"kimi binary not found: {self.binary_path}") from e

        if proc.returncode != 0:
            raise KimiError(f"kimi exit {proc.returncode}: {proc.stderr.strip()}")

        try:
            return json.loads(proc.stdout)
        except json.JSONDecodeError as e:
            raise KimiError(f"kimi returned invalid json: {proc.stdout[:200]}") from e
