"""测试剩下 4 个平台适配器（mock M3）。"""
import json
import pytest
from unittest.mock import MagicMock, patch
from src.writer.platforms.xiaohongshu import XiaohongshuAdapter
from src.writer.platforms.toutiao import ToutiaoAdapter
from src.writer.platforms.zhihu import ZhihuAdapter
from src.writer.platforms.douyin import DouyinAdapter
from src.writer.platforms.base import PlatformContent
from src.knowledge_base.models import Seed


def make_seed() -> Seed:
    return Seed(
        id="poem_0001", poem_title="静夜思", poem_author="李白",
        poem_dynasty="唐", poem_content="床前明月光",
        cold_fact_brief="床是胡床", cold_fact_detail="胡床由西域传入",
    )


# ---- 小红书 ----
def test_xiaohongshu_renders_9_images():
    sample = {
        "title": "李白藏了 1300 年的秘密 😱",  # 15 chars（含 emoji 不计数；< 20）
        "body": "床前明月光…… 这床不是床！\n\n是胡床。\n\n#李白 #唐诗 #冷知识",
        "tags": ["李白", "唐诗"],
        "image_cards": [{"text": f"卡片 {i}", "visual": f"画面 {i}"} for i in range(9)],
    }
    mock_resp = MagicMock(text=json.dumps(sample, ensure_ascii=False),
                          usage=MagicMock(input_tokens=10, output_tokens=20))
    adapter = XiaohongshuAdapter()
    with patch.object(adapter.client, "complete", return_value=mock_resp):
        content = adapter.render(make_seed(), tone="脑洞")
    assert len(content.image_prompts) == 9
    assert len(content.title) <= 20


def test_xiaohongshu_validate_pass():
    # 200 字符合规 body
    content = PlatformContent(
        platform="xiaohongshu",
        title="短标题😱",
        body="短" * 200,  # 200 chars = BODY_MIN
        tags=["x"], image_prompts=["p"] * 9,
    )
    result = XiaohongshuAdapter().validate(content)
    assert result.ok, result.errors


def test_xiaohongshu_validate_fails_short_body():
    # body 100 < 200
    content = PlatformContent(
        platform="xiaohongshu",
        title="短标题😱",
        body="短" * 100,
        tags=["x"], image_prompts=["p"] * 9,
    )
    result = XiaohongshuAdapter().validate(content)
    assert not result.ok
    assert any("正文" in e for e in result.errors)


def test_xiaohongshu_visual_used_verbatim_no_template_suffix():
    """visual 已是完整提示词，adapter 不得再拼 '3:4 竖版 1242x1660' 等模板后缀。"""
    sample = {
        "title": "李白藏了 1300 年的秘密 😱",
        "body": "床前明月光…… 这床不是床！\n\n是胡床。\n\n#李白 #唐诗 #冷知识",
        "tags": ["李白"],
        "image_cards": [
            {"text": f"卡片 {i}", "visual": f"现代国风插画：完整画面提示词 {i}"}
            for i in range(9)
        ],
    }
    mock_resp = MagicMock(text=json.dumps(sample, ensure_ascii=False),
                          usage=MagicMock(input_tokens=10, output_tokens=20))
    adapter = XiaohongshuAdapter()
    with patch.object(adapter.client, "complete", return_value=mock_resp):
        content = adapter.render(make_seed(), tone="脑洞")
    assert content.image_prompts[0] == "现代国风插画：完整画面提示词 0"
    for p in content.image_prompts:
        assert "1242x1660" not in p
        assert "卡片风格" not in p


def test_xiaohongshu_missing_cards_filled_with_guofeng():
    """M3 只返回 5 张卡时，后 4 张用国风兜底补齐。"""
    sample = {
        "title": "李白藏了 1300 年的秘密 😱",
        "body": "床前明月光…… 这床不是床！\n\n是胡床。\n\n#李白 #唐诗 #冷知识",
        "tags": ["李白"],
        "image_cards": [
            {"text": f"卡片 {i}", "visual": f"现代国风插画：完整画面提示词 {i}"}
            for i in range(5)
        ],
    }
    mock_resp = MagicMock(text=json.dumps(sample, ensure_ascii=False),
                          usage=MagicMock(input_tokens=10, output_tokens=20))
    adapter = XiaohongshuAdapter()
    with patch.object(adapter.client, "complete", return_value=mock_resp):
        content = adapter.render(make_seed(), tone="脑洞")
    assert len(content.image_prompts) == 9
    assert content.image_prompts[4] == "现代国风插画：完整画面提示词 4"
    for p in content.image_prompts[5:]:
        assert "现代国风插画" in p
        assert "无现代元素" in p


def test_xiaohongshu_handles_null_image_cards():
    """image_cards=null 时，adapter 必须兜底到 9 张国风插画，不得 TypeError。"""
    sample = {
        "title": "李白藏了 1300 年的秘密 😱",
        "body": "床前明月光…… 这床不是床！\n\n是胡床。\n\n#李白 #唐诗 #冷知识",
        "tags": ["李白"],
        "image_cards": None,
    }
    mock_resp = MagicMock(text=json.dumps(sample, ensure_ascii=False),
                          usage=MagicMock(input_tokens=10, output_tokens=20))
    adapter = XiaohongshuAdapter()
    with patch.object(adapter.client, "complete", return_value=mock_resp):
        content = adapter.render(make_seed(), tone="脑洞")
    assert len(content.image_prompts) == 9
    for p in content.image_prompts:
        assert "现代国风插画" in p
        assert "无现代元素" in p


def test_xiaohongshu_handles_non_dict_card_item():
    """M3 偶尔把单张卡返回为字符串而不是 dict 元素，adapter 必须 filter 掉并兜底。"""
    sample = {
        "title": "李白藏了 1300 年的秘密 😱",
        "body": "床前明月光…… 这床不是床！\n\n是胡床。\n\n#李白 #唐诗 #冷知识",
        "tags": ["李白"],
        "image_cards": ["stray string", {"text": "卡 1", "visual": "现代国风插画：完整画面提示词"}],
    }
    mock_resp = MagicMock(text=json.dumps(sample, ensure_ascii=False),
                          usage=MagicMock(input_tokens=10, output_tokens=20))
    adapter = XiaohongshuAdapter()
    with patch.object(adapter.client, "complete", return_value=mock_resp):
        content = adapter.render(make_seed(), tone="脑洞")
    assert len(content.image_prompts) == 9
    assert content.image_prompts[0] == "现代国风插画：完整画面提示词"
    for p in content.image_prompts[1:]:
        assert "现代国风插画" in p  # 后续为兜底


# ---- 头条 ----
def test_toutiao_render():
    sample = {
        "title": "李白《静夜思》藏了 1300 年的秘密",  # 17 chars
        "body": "床前明月光……\n\n这床不是床。\n\n你猜是什么？\n" * 16,  # ~ 336 chars
        "tags": ["李白"],
    }
    mock_resp = MagicMock(text=json.dumps(sample, ensure_ascii=False),
                          usage=MagicMock(input_tokens=10, output_tokens=20))
    adapter = ToutiaoAdapter()
    with patch.object(adapter.client, "complete", return_value=mock_resp):
        content = adapter.render(make_seed(), tone="脑洞")
    assert len(content.title) <= 30
    assert 300 <= len(content.body) <= 500
    assert len(content.image_prompts) == 1  # 新增：图片数


def test_toutiao_validate_short_body_fails():
    content = PlatformContent(
        platform="toutiao", title="标题", body="太短", tags=[], image_prompts=["x"],
    )
    result = ToutiaoAdapter().validate(content)
    assert not result.ok


def test_toutiao_uses_m3_image_prompts_when_present():
    sample = {
        "title": "李白《静夜思》藏了 1300 年的秘密",
        "body": "床前明月光……\n\n这床不是床。\n\n你猜是什么？\n" * 16,
        "tags": ["李白"],
        "image_prompts": ["现代国风插画：M3 写的完整封面提示词"],
    }
    mock_resp = MagicMock(text=json.dumps(sample, ensure_ascii=False),
                          usage=MagicMock(input_tokens=10, output_tokens=20))
    adapter = ToutiaoAdapter()
    with patch.object(adapter.client, "complete", return_value=mock_resp):
        content = adapter.render(make_seed(), tone="脑洞")
    assert content.image_prompts == ["现代国风插画：M3 写的完整封面提示词"]


def test_toutiao_falls_back_to_guofeng_prompt():
    sample = {
        "title": "李白《静夜思》藏了 1300 年的秘密",
        "body": "床前明月光……\n\n这床不是床。\n\n你猜是什么？\n" * 16,
        "tags": ["李白"],
    }
    mock_resp = MagicMock(text=json.dumps(sample, ensure_ascii=False),
                          usage=MagicMock(input_tokens=10, output_tokens=20))
    adapter = ToutiaoAdapter()
    with patch.object(adapter.client, "complete", return_value=mock_resp):
        content = adapter.render(make_seed(), tone="脑洞")
    assert len(content.image_prompts) == 1
    p = content.image_prompts[0]
    assert "现代国风插画" in p
    assert "无现代元素" in p
    assert "1080x720" not in p  # 旧模板像素尺寸必须消失


# ---- 知乎 ----
def test_zhihu_render():
    sample = {
        "title": "李白《静夜思》中的'床'究竟是什么？",  # 19 chars（偏短）
        "body": "正文" * 400,  # 800 chars
        "tags": ["李白"],
    }
    mock_resp = MagicMock(text=json.dumps(sample, ensure_ascii=False),
                          usage=MagicMock(input_tokens=10, output_tokens=20))
    adapter = ZhihuAdapter()
    with patch.object(adapter.client, "complete", return_value=mock_resp):
        content = adapter.render(make_seed(), tone="学术")
    # 19 chars 不在 [30,50], validate 应失败
    result = ZhihuAdapter().validate(content)
    assert not result.ok


def test_zhihu_validate_pass_when_in_range():
    # 30 字符合规标题（≥30, ≤50）
    title = "李白《静夜思》中的'床'到底是个什么东西？学术考据与历史探源"
    assert 30 <= len(title) <= 50
    content = PlatformContent(
        platform="zhihu",
        title=title,
        body="内容" * 400,  # 800 chars
        tags=[], image_prompts=["x"],
    )
    result = ZhihuAdapter().validate(content)
    assert result.ok, result.errors


def test_zhihu_uses_m3_image_prompts_when_present():
    sample = {
        "title": "李白《静夜思》中的'床'到底是个什么东西？学术考据与历史探源",
        "body": "正文" * 400,
        "tags": ["李白"],
        "image_prompts": ["现代国风插画：M3 写的完整插图提示词"],
    }
    mock_resp = MagicMock(text=json.dumps(sample, ensure_ascii=False),
                          usage=MagicMock(input_tokens=10, output_tokens=20))
    adapter = ZhihuAdapter()
    with patch.object(adapter.client, "complete", return_value=mock_resp):
        content = adapter.render(make_seed(), tone="学术")
    assert content.image_prompts == ["现代国风插画：M3 写的完整插图提示词"]


def test_zhihu_falls_back_to_guofeng_prompt():
    sample = {
        "title": "李白《静夜思》中的'床'到底是个什么东西？学术考据与历史探源",
        "body": "正文" * 400,
        "tags": ["李白"],
    }
    mock_resp = MagicMock(text=json.dumps(sample, ensure_ascii=False),
                          usage=MagicMock(input_tokens=10, output_tokens=20))
    adapter = ZhihuAdapter()
    with patch.object(adapter.client, "complete", return_value=mock_resp):
        content = adapter.render(make_seed(), tone="学术")
    assert len(content.image_prompts) == 1
    p = content.image_prompts[0]
    assert "现代国风插画" in p
    assert "无现代元素" in p
    assert "1200x800" not in p  # 旧模板像素尺寸必须消失


# ---- 抖音 ----
def test_douyin_render():
    sample = {
        "title": "李白这首诗藏秘密",  # 8 chars
        "body": "床不是床，是胡床！\n\n评论区猜猜？",  # ~ 17 chars（< 50）
        "first_image_visual": "月光下胡床",
        "tags": ["李白"],
    }
    mock_resp = MagicMock(text=json.dumps(sample, ensure_ascii=False),
                          usage=MagicMock(input_tokens=10, output_tokens=20))
    adapter = DouyinAdapter()
    with patch.object(adapter.client, "complete", return_value=mock_resp):
        content = adapter.render(make_seed(), tone="脑洞")
    assert len(content.title) <= 15
    assert len(content.image_prompts) == 1  # 新增：图片数
    assert "1080x1920" not in content.image_prompts[0]  # 像素尺寸已禁止
    assert "现代国风插画" in content.image_prompts[0]   # 无 image_prompts 字段 → 国风兜底


def test_douyin_validate_pass_when_in_range():
    # 合规 50 字符 body
    content = PlatformContent(
        platform="douyin",
        title="抖音爆款标题",  # 6 chars
        body="这是 50 字符的合规抖音正文，能通过长度校验。" + "补" * 30,  # ~ 50 chars
        tags=[], image_prompts=["x"],
    )
    # 实际数一下
    assert 50 <= len(content.body) <= 100
    result = DouyinAdapter().validate(content)
    assert result.ok, result.errors


def test_douyin_uses_m3_image_prompts_when_present():
    sample = {
        "title": "李白这首诗藏秘密",
        "body": "这是 50 字符的合规抖音正文，能通过长度校验。" + "补" * 30,
        "first_image_visual": "月光下胡床",
        "tags": ["李白"],
        "image_prompts": ["现代国风插画：M3 写的完整首图提示词"],
    }
    mock_resp = MagicMock(text=json.dumps(sample, ensure_ascii=False),
                          usage=MagicMock(input_tokens=10, output_tokens=20))
    adapter = DouyinAdapter()
    with patch.object(adapter.client, "complete", return_value=mock_resp):
        content = adapter.render(make_seed(), tone="脑洞")
    assert content.image_prompts == ["现代国风插画：M3 写的完整首图提示词"]


def test_douyin_fallback_uses_first_image_visual():
    sample = {
        "title": "李白这首诗藏秘密",
        "body": "这是 50 字符的合规抖音正文，能通过长度校验。" + "补" * 30,
        "first_image_visual": "月光下胡床",
        "tags": ["李白"],
    }
    mock_resp = MagicMock(text=json.dumps(sample, ensure_ascii=False),
                          usage=MagicMock(input_tokens=10, output_tokens=20))
    adapter = DouyinAdapter()
    with patch.object(adapter.client, "complete", return_value=mock_resp):
        content = adapter.render(make_seed(), tone="脑洞")
    p = content.image_prompts[0]
    assert "现代国风插画" in p
    assert "月光下胡床" in p  # 兜底采用 first_image_visual
    assert "无现代元素" in p
