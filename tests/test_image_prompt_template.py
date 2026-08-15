"""Tests that the image prompt template in CLAUDE.md has 5 required elements."""
import re
from pathlib import Path


CLAUDE_MD = Path("/Users/wz/Documents/iFun/github/ai_writer/CLAUDE.md")


def test_image_prompt_template_exists():
    content = CLAUDE_MD.read_text(encoding="utf-8")
    assert "Image Prompt Template" in content
    assert "国风水墨长卷" in content


def test_template_has_all_5_elements():
    """Template should include: style / main / composition / texture / negative."""
    content = CLAUDE_MD.read_text(encoding="utf-8")
    match = re.search(r"国风水墨长卷.*?无现代元素", content, re.DOTALL)
    assert match, "Image prompt template not found in CLAUDE.md"
    template = match.group(0)
    # Style
    assert "国风水墨" in template
    # Composition
    assert "留白" in template
    # Texture
    assert "宣纸" in template or "绢本" in template
    # Negative constraints
    assert "无人物面部特写" in template
    assert "无文字" in template
    assert "无水印" in template
