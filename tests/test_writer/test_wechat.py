"""测试公众号适配器（mock M3）。"""
import json
import pytest
from unittest.mock import MagicMock, patch
from src.writer.platforms.wechat import WechatAdapter
from src.writer.platforms.base import (
    PlatformContent, ValidationResult, _parse_json_response, AdapterResponseError,
)
from src.knowledge_base.models import Seed


SAMPLE_BODY = """## 钩子

这是 200 字的钩子段落，要让人想读下去。这里要展开描述诗的背景和这个冷知识的趣味。月光洒在胡床的木板上，李白独坐异乡，抬眼望去，故乡的轮廓在脑海中愈发清晰。这首诗几乎每个中国人都能背诵，但很少有人追问——那个"床前明月光"的"床"，真的是我们今天睡的木床吗？

## 第一个二级标题

这里是正文的第一个章节，要详细展开这个冷知识的具体内容，引用考古发现、文献记载、学者观点。要有数据、有故事、有细节。内容要足够丰富。根据考古发现，汉代以前中国还没有高型家具，人们普遍席地而卧或坐卧于低榻之上。胡床作为游牧民族的产物，原本是一种可以折叠的坐具，类似今天的马扎。它由西域沿着丝绸之路传入中原，最早在宫廷和贵族之间流行。到了唐代，胡床已经成为诗人笔下常见的意象，李白、王维都曾在诗中提到它。这一发现颠覆了我们对这首诗的常规理解——李白很可能并不是躺在床上望月，而是坐在胡床上，倚着井栏，独自赏月。

## 第二个二级标题

继续展开分析，提供多角度的解读。可以对比同类作品、引用其他学者的看法。要有论据、有逻辑、有结论。学者钱钟书在《管锥编》中曾指出，唐诗中的"床"字至少有三层含义：一是指卧具，二是指井栏，三是指胡床。这一观点得到了考古学的佐证。1957 年，河南洛阳出土的唐代墓葬壁画中，就有一幅描绘胡床的图像，画中人物正坐在胡床上仰望夜空。类似的考古证据在陕西西安、甘肃敦煌等地也有发现。这说明在唐代，胡床的使用已经相当普遍，甚至深入到了诗人的日常生活之中。从这个角度看，李白笔下的"床"很可能是胡床而非卧具，这种解读更贴合唐代的实际生活场景，也为这首诗增添了浓郁的生活气息与时代质感。

## 第三个二级标题

更进一步探讨这个冷知识背后的文化含义、时代背景、文学价值。引申到更宏大的语境。胡床传入中原的过程，本身就是一部文化交流史。它见证了丝绸之路的繁荣，也见证了不同文明之间的相互影响。李白选择胡床作为诗歌意象，不仅是因为它的实用价值，更是因为它承载着一种异域风情和游牧文化的浪漫想象。这首诗之所以流传千古，正是因为它将个人的乡愁与文化的交融巧妙地结合在一起。月还是那个月，床却不再是那个床了。从一把胡床的考据切入，我们得以重新审视唐代社会的物质文化图景，也看到了文明互鉴在日常生活中的细微投影。每一个被忽略的细节背后，都可能藏着一段波澜壮阔的历史。

## 结尾

总结全文，给读者留下思考。你觉得这个冷知识有意思吗？欢迎留言讨论。如果你也对古代家具史、文化交流史感兴趣，不妨翻一翻《唐六典》《营造法式》这些典籍，或许会有更多惊喜的发现。一千多年前的李白不会想到，他写下的二十个字，会成为后世无数人讨论的话题——而我们对它的每一次重新理解，都是在与这位诗人跨越时空的对话。事实上，关于这首诗的讨论从未停止。从宋代到清代，从五四到当代，每一个时代的读者都在用自己的经验去诠释这首诗。有人说"床"是井栏，有人说"床"是胡床，还有人说"床"只是泛指卧具——每一种说法背后，都是一个时代的物质文化投影。今天我们重新讨论这个问题，不仅是在做考据，更是在与古人的生活建立联系。当我们读懂了那把胡床，也就读懂了李白写下这二十个字时的心境。月光千年不变，但承载月光的器物在变，赏月的人也在变。唯独那份思乡之情，从盛唐一直流淌到今天，从未断绝。这或许就是经典的力量——它永远在等着我们重新发现，也永远能给我们新的感动。下一次再读到"床前明月光"的时候，不妨想一想——那个"床"到底是什么？这一念之间，你便与一千多年的历史对话了一次。这便是冷知识的乐趣，也是阅读经典的乐趣：每一个看似平常的字，背后都可能藏着一段波澜壮阔的故事，等待我们去发现，去品味，去传承。"""


def make_seed() -> Seed:
    return Seed(
        id="poem_0001", poem_title="静夜思", poem_author="李白",
        poem_dynasty="唐", poem_content="床前明月光",
        cold_fact_brief="床是胡床", cold_fact_detail="胡床由西域传入",
        suggested_visual="月光下胡床",
    )


def test_render_parses_response():
    sample_json = json.dumps({
        "title": "李白《静夜思》的'床'不是床",
        "body": SAMPLE_BODY,
        "tags": ["李白", "唐诗"],
    }, ensure_ascii=False)
    mock_resp = MagicMock()
    mock_resp.text = sample_json
    adapter = WechatAdapter()
    with patch.object(adapter.client, "complete", return_value=mock_resp):
        content = adapter.render(make_seed(), tone="学术")
    assert content.platform == "wechat"
    assert "床" in content.title
    assert len(content.body) >= 1500
    assert len(content.image_prompts) == 1
    # meta 形状契约
    assert content.meta["seed_id"] == "poem_0001"
    assert content.meta["tone"] == "学术"
    assert content.meta["poem_title"] == "静夜思"
    assert content.meta["poem_author"] == "李白"


def test_validate_ok_when_in_range():
    # 17 中文字符（python len 对中文按 codepoint 计数）
    content = PlatformContent(
        platform="wechat",
        title="一二三四五六七八九十一二三四五二〇",
        body=SAMPLE_BODY,
        tags=["x"],
        image_prompts=["img prompt"],
    )
    result = WechatAdapter().validate(content)
    assert result.ok, result.errors


def test_validate_fails_short_title():
    content = PlatformContent(
        platform="wechat", title="短", body=SAMPLE_BODY,
        tags=[], image_prompts=["x"],
    )
    result = WechatAdapter().validate(content)
    assert not result.ok
    assert any("标题" in e for e in result.errors)


def test_validate_fails_short_body():
    # 用合规标题（17 字符）只测 body 失败路径
    content = PlatformContent(
        platform="wechat",
        title="一二三四五六七八九十一二三四五二〇",  # 17 字符（合规）
        body="太短",
        tags=[], image_prompts=["x"],
    )
    result = WechatAdapter().validate(content)
    assert not result.ok
    assert any("正文" in e for e in result.errors)


def test_to_markdown_includes_title_and_image():
    content = PlatformContent(
        platform="wechat",
        title="测试标题", body=SAMPLE_BODY,
        tags=["李白", "唐诗"], image_prompts=["img1"],
    )
    md = WechatAdapter().to_markdown(content)
    assert "# 测试标题" in md
    assert "img1" in md
    assert "#李白" in md


# --- 共享工具测试 ---

def test_parse_json_response_handles_plain():
    assert _parse_json_response('{"a": 1}') == {"a": 1}


def test_parse_json_response_handles_markdown_fence():
    text = '```json\n{"a": 1}\n```'
    assert _parse_json_response(text) == {"a": 1}


def test_parse_json_response_handles_prose_before_fence():
    text = '下面是结果：\n```json\n{"a": 1}\n```'
    assert _parse_json_response(text) == {"a": 1}


def test_parse_json_response_raises_on_invalid():
    with pytest.raises(AdapterResponseError, match="Failed to parse"):
        _parse_json_response("not json at all")


def test_render_raises_adapter_response_error_on_malformed():
    """M3 返回非 JSON 时，render 应抛 AdapterResponseError。"""
    mock_resp = MagicMock()
    mock_resp.text = "i don't know how to JSON"
    adapter = WechatAdapter()
    with patch.object(adapter.client, "complete", return_value=mock_resp):
        with pytest.raises(AdapterResponseError):
            adapter.render(make_seed(), tone="学术")


def test_load_prompts_file_missing_raises_clear_error(tmp_path):
    """YAML 缺失应给清晰错误，不是裸 FileNotFoundError。"""
    from src.writer.platforms import base as base_mod
    missing = tmp_path / "nope.yaml"
    with pytest.raises(FileNotFoundError, match="Prompt template not found"):
        base_mod._load_prompts(missing)


# --- image_prompts 接入（M3 优先 + 国风兜底） ---

def test_render_uses_m3_image_prompts_when_present():
    sample_json = json.dumps({
        "title": "李白《静夜思》的'床'不是床",
        "body": SAMPLE_BODY,
        "tags": ["李白"],
        "image_prompts": ["现代国风插画：M3 写的完整题图提示词"],
    }, ensure_ascii=False)
    mock_resp = MagicMock()
    mock_resp.text = sample_json
    adapter = WechatAdapter()
    with patch.object(adapter.client, "complete", return_value=mock_resp):
        content = adapter.render(make_seed(), tone="学术")
    assert content.image_prompts == ["现代国风插画：M3 写的完整题图提示词"]


def test_render_falls_back_to_guofeng_prompt():
    sample_json = json.dumps({
        "title": "李白《静夜思》的'床'不是床",
        "body": SAMPLE_BODY,
        "tags": ["李白"],
    }, ensure_ascii=False)
    mock_resp = MagicMock()
    mock_resp.text = sample_json
    adapter = WechatAdapter()
    with patch.object(adapter.client, "complete", return_value=mock_resp):
        content = adapter.render(make_seed(), tone="学术")
    assert len(content.image_prompts) == 1
    p = content.image_prompts[0]
    assert "现代国风插画" in p
    assert "月光下胡床" in p  # make_seed().suggested_visual
    assert "无现代元素" in p
    assert "900x500" not in p  # 旧模板的像素尺寸必须消失
