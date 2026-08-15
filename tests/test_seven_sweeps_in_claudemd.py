"""Tests that CLAUDE.md contains the Seven Sweeps checklist."""
from pathlib import Path


CLAUDE_MD = Path("/Users/wz/Documents/iFun/github/ai_writer/CLAUDE.md")


def test_seven_sweeps_present():
    content = CLAUDE_MD.read_text(encoding="utf-8")
    required_sweeps = [
        "Clarity",
        "Voice",
        "So What",
        "Prove It",
        "Specific",
        "Emotion",
        "Zero Risk",
    ]
    for sweep in required_sweeps:
        assert sweep in content, f"Missing Seven Sweep: {sweep}"
