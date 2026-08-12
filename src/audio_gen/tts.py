"""TTSGenerator: mmx speech synthesize subprocess wrapper.

Public API: TTSGenerator(output_dir=...).synthesize(text, filename, voice=None) -> SpeechResult.
Raises MmxError on subprocess failure (caller's try/except handles platform-level fallback).
"""
import json
import os
from pathlib import Path
from typing import Callable, Optional
from src.minimax_cli.runner import _default_runner, classify_proc
from src.minimax_cli.speech import _parse_speech_response, SpeechResult


# mmx CLI limit per docs is 10k chars; truncate with safety margin
MAX_TTS_CHARS = 9900


class TTSGenerator:
    def __init__(
        self,
        runner: Callable = _default_runner,
        output_dir: Optional[Path] = None,
        timeout: int = 60,
        default_voice: Optional[str] = None,
    ):
        from src.utils.config import project_root
        self.runner = runner
        self.output_dir = output_dir or (project_root() / "output" / "audio")
        self.output_dir.mkdir(parents=True, exist_ok=True)
        self.timeout = timeout
        # Voice: explicit param > MINIMAX_VOICE_DEFAULT env > hardcoded default
        self.default_voice = (
            default_voice
            or os.environ.get("MINIMAX_VOICE_DEFAULT")
            or "English_expressive_narrator"
        )

    def synthesize(
        self,
        text: str,
        filename: str,
        voice: Optional[str] = None,
    ) -> SpeechResult:
        """Synthesize text to MP3 via mmx speech synthesize. Returns SpeechResult.

        Truncates text > 9900 chars to fit mmx CLI's 10k limit.
        """
        if len(text) > MAX_TTS_CHARS:
            text = text[:MAX_TTS_CHARS] + "..."
        safe_name = Path(filename).name
        out_path = self.output_dir / safe_name
        cmd = [
            "mmx", "speech", "synthesize",
            "--text", text,
            "--voice", voice or self.default_voice,
            "--out", str(out_path),
        ]
        proc = self.runner(cmd, timeout=self.timeout)
        classify_proc(proc, cmd=cmd)
        result = _parse_speech_response(proc)
        # mmx returns "saved" as the path it wrote to; verify it matches
        if not out_path.exists() or out_path.stat().st_size == 0:
            raise RuntimeError(f"TTS output not found at {out_path}")
        return result