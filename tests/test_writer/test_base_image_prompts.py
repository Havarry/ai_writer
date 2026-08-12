"""测试 base.py 的图片提示词共享工具。"""
from src.writer.platforms.base import (
    GUOFENG_FALLBACK_STYLE, _guofeng_fallback, _resolve_image_prompts,
)


def test_guofeng_fallback_contains_style_and_negative():
    p = _guofeng_fallback("月光下的唐代胡床")
    assert p.startswith("现代国风插画，工笔画线条与扁平色块融合：月光下的唐代胡床")
    assert "无现代元素" in p
    assert "无落款印章" in p
    # 不含像素尺寸
    for token in ("x500", "x720", "x800", "x1660", "x1920"):
        assert token not in p


def test_resolve_prefers_m3_prompts():
    data = {"image_prompts": ["M3 写的完整提示词"]}
    out = _resolve_image_prompts(data, 1, ["兜底"])
    assert out == ["M3 写的完整提示词"]


def test_resolve_normalizes_str_to_list():
    data = {"image_prompts": "单条字符串"}
    out = _resolve_image_prompts(data, 1, ["兜底"])
    assert out == ["单条字符串"]


def test_resolve_fills_missing_with_fallback():
    data = {"image_prompts": ["A", "  ", ""]}
    out = _resolve_image_prompts(data, 3, ["兜底1", "兜底2"])
    assert out == ["A", "兜底1", "兜底2"]


def test_resolve_truncates_excess():
    data = {"image_prompts": ["A", "B", "C"]}
    out = _resolve_image_prompts(data, 1, ["兜底"])
    assert out == ["A"]


def test_resolve_all_fallback_when_field_missing():
    out = _resolve_image_prompts({}, 2, ["兜底"])
    assert out == ["兜底", "兜底"]


def test_resolve_all_fallback_when_all_blank():
    data = {"image_prompts": ["", "   "]}
    out = _resolve_image_prompts(data, 2, ["兜底"])
    assert out == ["兜底", "兜底"]


def test_resolve_pads_with_fallbacks_repeated():
    """fallbacks 列表 < count 时按循环补齐到 count。"""
    out = _resolve_image_prompts({}, 4, ["A", "B"])
    assert out == ["A", "B", "A", "B"]


def test_resolve_handles_negative_count_safely():
    """count 为负数时返回空列表，不进入死循环。"""
    out = _resolve_image_prompts({"image_prompts": ["X", "Y"]}, -1, ["A"])
    assert out == []
