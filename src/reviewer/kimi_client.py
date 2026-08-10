"""Kimi CLI subprocess 封装。

所有错误（超时、二进制不存在、非零退出、JSON 解析失败）都包装为 KimiError。
Task 10 的 Reviewer 会在外层 Retry 装饰器里决定如何处理。
"""
import json
import subprocess
import shutil
from typing import Any, Optional


class KimiError(Exception):
    """Kimi CLI 调用错误。"""
    pass


class KimiClient:
    def __init__(self, binary_path: Optional[str] = None, timeout: int = 60):
        self.binary_path = binary_path or shutil.which("kimi") or "kimi"
        self.timeout = timeout

    def check(self, prompt: str) -> dict[str, Any]:
        """调 kimi CLI 跑预审，返回解析后的 dict。

        prompt 必须是已经 format 好的完整字符串（不在这里做占位符替换，
        因为不同任务需要不同占位符——由调用方负责预渲染）。
        """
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
