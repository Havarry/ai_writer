"""测试去 AI 味。"""
import pytest
from unittest.mock import MagicMock
from src.writer.de_ai_polish import (
    AI_FLAVOR_PHRASES, detect_ai_phrases, polish_text, polish_all,
    DeAIPolishResult, _check_fuzzy, _simple_strip,
)
from src.writer.platforms.base import PlatformContent, Tone
from src.knowledge_base.models import Seed


# ---- 短语列表 ----

def test_phrases_list_non_empty():
    assert len(AI_FLAVOR_PHRASES) >= 10
    assert "值得注意的是" in AI_FLAVOR_PHRASES
    assert "综上所述" in AI_FLAVOR_PHRASES


# ---- 精确短语检测 ----

def test_detect_finds_phrase():
    text = "李白很牛。值得注意的是，他的家世显赫。"
    detections = detect_ai_phrases(text)
    assert any(d.phrase == "值得注意的是" for d in detections)
    assert detections[0].position > 0


def test_detect_finds_multiple():
    text = "值得注意的是，李白很牛。综上所述，他有钱。"
    detections = detect_ai_phrases(text)
    assert len(detections) == 2


def test_detect_finds_repeated_phrase():
    """同一短语出现多次应被报告多次（不 dedupe）。"""
    text = "值得注意的是，李白很牛。值得注意的是，杜甫也牛。"
    detections = detect_ai_phrases(text)
    matches = [d for d in detections if d.phrase == "值得注意的是"]
    assert len(matches) == 2


def test_detect_no_false_positive():
    text = "李白是富二代，没正经上过班。"
    assert detect_ai_phrases(text) == []


# ---- 模糊模式检测 ----

def test_check_fuzzy_first_last():
    assert _check_fuzzy("首先他做了 X，其次他做了 Y，最后他做了 Z") != []


def test_check_fuzzy_only_part():
    """只含部分 token 不算命中。"""
    assert _check_fuzzy("首先他做了 X") == []


def test_detect_finds_fuzzy_phrase():
    """detect_ai_phrases 应同时捕获模糊模式。"""
    text = "首先他做了 X，其次他做了 Y，最后他做了 Z。"
    detections = detect_ai_phrases(text)
    assert any("首先" in d.phrase for d in detections)


# ---- polish_text happy path ----

def test_polish_text_happy_path():
    """Blacklist matched → strip via _simple_strip, skip M3 (saves quota).

    行为变更（Task 3）：以前会调 M3 改写并设 used_fallback=False；
    现在黑名单命中直接 _simple_strip，used_fallback=True 且不调 M3。
    """
    class FakeClient:
        def __init__(self):
            self.called = False
        def complete(self, *a, **kw):
            self.called = True
            raise RuntimeError("不应该被调用：黑名单命中应跳过 M3")

    text = "值得注意的是，李白很牛。"
    client = FakeClient()
    result = polish_text(text=text, platform="wechat", tone="学术", client=client)
    assert "值得注意的是" not in result.text
    assert result.used_fallback is True
    assert client.called is False  # 关键：M3 完全没被调用


def test_polish_text_no_ai_phrases():
    """无 AI 短语时直接返回原文本（不调 M3）。"""
    class FakeClient:
        def __init__(self):
            self.called = False
        def complete(self, *a, **kw):
            self.called = True
            raise RuntimeError("不应该被调用")

    text = "李白是富二代。"
    result = polish_text(text=text, platform="wechat", tone="学术", client=FakeClient())
    assert result.text == text
    assert result.used_fallback is False


def test_polish_text_empty_input():
    result = polish_text(text="", platform="wechat", tone="学术")
    assert result.text == ""
    assert result.used_fallback is False


# ---- polish_text 降级路径 ----

def test_polish_text_uses_rewrite_fallback_on_error():
    """M3 抛异常时，用 _simple_strip 兜底。"""
    class FakeClient:
        def complete(self, system, user, max_tokens, temperature):
            raise RuntimeError("API 失败")

    text = "值得注意的是，李白很牛。"
    result = polish_text(text=text, platform="wechat", tone="学术", client=FakeClient())
    assert "值得注意的是" not in result.text
    assert result.used_fallback is True


def test_polish_text_falls_back_when_m3_returns_empty():
    """M3 返回空字符串时降级。"""
    class FakeClient:
        def complete(self, system, user, max_tokens, temperature):
            r = MagicMock()
            r.text = ""
            r.usage = MagicMock()
            return r

    text = "值得注意的是，李白很牛。"
    result = polish_text(text=text, platform="wechat", tone="学术", client=FakeClient())
    assert "值得注意的是" not in result.text
    assert result.used_fallback is True


def test_polish_text_falls_back_when_m3_still_has_ai_phrase():
    """M3 改写后仍含黑名单词时降级。"""
    class FakeClient:
        def complete(self, system, user, max_tokens, temperature):
            r = MagicMock()
            r.text = "值得注意的是，李白确实很牛。"  # M3 没去干净
            r.usage = MagicMock()
            return r

    text = "值得注意的是，李白很牛。"
    result = polish_text(text=text, platform="wechat", tone="学术", client=FakeClient())
    assert "值得注意的是" not in result.text
    assert result.used_fallback is True


def test_polish_text_handles_missing_api_key(monkeypatch):
    """没 MINIMAX_API_KEY 时直接兜底，不抛异常。"""
    monkeypatch.delenv("MINIMAX_API_KEY", raising=False)
    text = "值得注意的是，李白很牛。"
    result = polish_text(text=text, platform="wechat", tone="学术")
    assert "值得注意的是" not in result.text
    assert result.used_fallback is True


# ---- polish_all 整体行为 ----

def make_content(platform: str, body: str, tone: str = "学术") -> PlatformContent:
    seed = Seed(id="x", poem_title="t", poem_author="a", poem_dynasty="d",
                poem_content="c", cold_fact_brief="b", cold_fact_detail="d")
    return PlatformContent(
        platform=platform, title="标题", body=body, tags=[], image_prompts=["x"],
        meta={"seed_id": seed.id, "tone": tone,
              "poem_title": seed.poem_title, "poem_author": seed.poem_author},
    )


def test_polish_all_returns_same_dict_and_mutates():
    """polish_all 原地修改，返回同一引用。"""
    contents = {
        "wechat": make_content("wechat", "综上所述，李白是诗人。"),
    }
    result = polish_all(contents)
    assert result is contents
    assert "综上所述" not in contents["wechat"].body
    assert contents["wechat"].meta["de_ai_polish"]["used_fallback"] is True