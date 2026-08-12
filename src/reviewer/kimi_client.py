"""Kimi CLI subprocess 封装。

所有错误（超时、二进制不存在、非零退出、JSON 解析失败）都包装为 KimiError。
Task 10 的 Reviewer 会在外层 Retry 装饰器里决定如何处理。

Kimi CLI 不直接输出 JSON，只能 `text` / `stream-json`。所以：
1. prompt 里强制要求 "严格返回 JSON"
2. 在 stdout 文本里找 ```json ... ``` 或首个 {...} 块
3. json.loads 解析
"""
import json
import re
import subprocess
import shutil
from typing import Any, Optional


class KimiError(Exception):
    """Kimi CLI 调用错误。"""
    pass


_FENCE_RE = re.compile(r"```(?:json|JSON)?\s*(.*?)```", re.IGNORECASE | re.DOTALL)
_BRACE_RE = re.compile(r"\{.*\}", re.DOTALL)


class KimiClient:
    def __init__(self, binary_path: Optional[str] = None, timeout: int = 180):
        self.binary_path = binary_path or shutil.which("kimi") or "kimi"
        self.timeout = timeout

    def check(self, prompt: str) -> dict[str, Any]:
        """调 kimi CLI 跑预审，返回解析后的 dict。

        prompt 必须是已经 format 好的完整字符串（不在这里做占位符替换），
        且必须明确要求 "严格返回 JSON"。
        """
        cmd = [
            self.binary_path,
            "--prompt", prompt,
            "--output-format", "text",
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

        text = proc.stdout.strip()
        # 策略 1: 找 ```json ... ``` 块
        m = _FENCE_RE.search(text)
        if m:
            candidate = m.group(1).strip()
        else:
            # 策略 2: 找首个 { 到末个 } 之间的内容
            brace = _BRACE_RE.search(text)
            candidate = brace.group(0) if brace else text

        try:
            return json.loads(candidate)
        except json.JSONDecodeError as e:
            raise KimiError(f"kimi returned invalid json: {text[:200]}") from e
