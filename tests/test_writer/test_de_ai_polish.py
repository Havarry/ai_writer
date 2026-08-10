"""测试去 AI 味。"""
import pytest
from unittest.mock import MagicMock
from src.writer.de_ai_polish import (
    AI_FLAVOR_PHRASES, detect_ai_phrases, polish_text, DeAIPolishResult,
)


def test_phrases_list_non_empty():
    assert len(AI_FLAVOR_PHRASES) >= 10
    assert "值得注意的是" in AI_FLAVOR_PHRASES
    assert "综上所述" in AI_FLAVOR_PHRASES


def test_detect_finds_phrase():
    text = "李白很牛。值得注意的是，他的家世显赫。"
    detections = detect_ai_phrases(text)
    assert any(d.phrase == "值得注意的是" for d in detections)
    assert detections[0].position > 0


def test_detect_finds_multiple():
    text = "值得注意的是，李白很牛。综上所述，他有钱。"
    detections = detect_ai_phrases(text)
    assert len(detections) == 2


def test_detect_no_false_positive():
    text = "李白是富二代，没正经上过班。"
    assert detect_ai_phrases(text) == []


def test_polish_text_uses_rewrite_fallback():
    """当改写 mock 失败时，使用纯删除兜底。"""
    class FakeClient:
        def complete(self, system, user, max_tokens, temperature):
            raise RuntimeError("API 失败")

    text = "值得注意的是，李白很牛。"
    result = polish_text(
        text=text,
        platform="wechat",
        tone="学术",
        client=FakeClient(),
    )
    assert isinstance(result, DeAIPolishResult)
    assert "值得注意的是" not in result.text
    assert result.used_fallback is True


def test_polish_text_happy_path():
    class FakeClient:
        def complete(self, system, user, max_tokens, temperature):
            r = MagicMock()
            r.text = "李白很牛，家世显赫。"  # 改写后
            r.usage = MagicMock(input_tokens=10, output_tokens=20)
            return r

    text = "值得注意的是，李白很牛。"
    result = polish_text(
        text=text, platform="wechat", tone="学术", client=FakeClient(),
    )
    assert "值得注意的是" not in result.text
    assert result.used_fallback is False