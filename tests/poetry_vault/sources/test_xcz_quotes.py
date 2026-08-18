"""xcz_quotes.py 单元测试。"""
import pytest
from scripts.poetry_vault.sources.xcz_quotes import (
    clean,
    make_markdown,
    poem_output_dir,
)


SAMPLE_QUOTE = {
    "authorName": "纳兰性德",
    "viewsCount": 3864,
    "randomNumber": 0.573,
    "dynasty": "清",
    "quoteTr": "被酒莫驚春睡重，賭書消得潑茶香，當時只道是尋常。",
    "work": {
        "authorName": "纳兰性德",
        "kindCN": "词",
        "hasAI": False,
        "baiduWiki": "http://baike.baidu.com/view/1142981.htm",
        "translationTr": "秋風吹冷，孤獨的情懷有誰惦念？",
        "introTr": "這是一首悼亡之作。",
        "authorId": 10020,
        "appreciation": "这是一首悼亡词。\r\n上阕写丧妻后的孤单凄凉。",
        "ACL": {"*": {"read": True}},
        "viewsCount": 5000,
        "dynasty": "清",
        "hideAI": False,
        "layout": "center",
        "content": "谁念西风独自凉，萧萧黄叶闭疏窗，沉思往事立残阳。\r\n被酒莫惊春睡重，赌书消得泼茶香，当时只道是寻常。",
        "highlightedAt": "2026-01-01",
        "appreciationTr": "",
        "masterComment": "王国维《人间词话》：纳兰性德词，自然真切。",
        "appreciations": 10,
        "dynastyTr": "清代",
        "highlighted": True,
        "workId": 1234,
        "title": "浣溪沙·谁念西风独自凉",
        "collectionsCount": 5,
        "authorDescTr": "",
        "postsCount": 3,
        "author": {"__type": "Pointer", "className": "Author", "objectId": "abc"},
        "likesCount": 200,
        "listsCount": 2,
        "contentTr": "",
        "titleTr": "浣溪沙·誰念西風獨自涼",
        "kind": "ci",
        "translation": "秋风渐起，谁会想到为我添衣？黄叶纷飞，我关上疏窗；独立斜阳，思念往事。",
        "masterCommentTr": "",
        "quotesCount": 3,
        "intro": "这首词是纳兰性德悼念亡妻卢氏之作。",
        "foreword": "",
        "appreciationsTr": "",
        "authorDesc": "纳兰性德（1655-1685），满族，字容若，号饮水词人。",
        "kindCNTr": "詞",
        "annotationTr": "",
        "authorNameTr": "納蘭性德",
        "annotation": "赌书：用赌书决定饮茶的典故，出自李清照、赵明诚夫妇。",
        "forewordTr": "",
        "objectId": "57afece2a633bd0057fe5fe3",
        "createdAt": "2016-08-16",
        "updatedAt": "2026-08-17",
        "__type": "Object",
        "className": "Work",
    },
    "quoteId": 5678,
    "author": {"__type": "Pointer", "className": "Author", "objectId": "abc"},
    "likesCount": 50,
    "quote": "被酒莫惊春睡重，赌书消得泼茶香，当时只道是寻常。",
    "kind": "ci",
    "objectId": "5aa1234567890abcdef12345",
    "createdAt": "2016-08-16",
    "updatedAt": "2026-08-17",
    "__type": "Object",
    "className": "Quote",
}


def test_clean_normalizes_crlf():
    assert clean("a\r\nb") == "a\nb"
    assert clean("a\rb") == "a\nb"
    assert clean("  x  ") == "x"
    assert clean("") == ""
    assert clean(None) == ""


def test_make_markdown_returns_none_for_empty_work():
    assert make_markdown({"work": {}}) is None
    assert make_markdown({"work": {"title": ""}}) is None
    assert make_markdown({}) is None


def test_make_markdown_includes_core_fields():
    md = make_markdown(SAMPLE_QUOTE)
    assert "title: 浣溪沙·谁念西风独自凉" in md
    assert 'author: "[[纳兰性德]]"' in md
    assert "dynasty: 清" in md
    assert "form: 词" in md


def test_make_markdown_includes_quote_highlight():
    md = make_markdown(SAMPLE_QUOTE)
    assert "被酒莫惊春睡重" in md
    assert "xcz_quote_object_id" in md
    assert "xcz_quote_id: 5678" in md


def test_make_markdown_includes_work_full_fields():
    md = make_markdown(SAMPLE_QUOTE)
    # 关键字段必须保留
    assert "xcz_work_id: 1234" in md
    assert 'xcz_work_object_id: "57afece2a633bd0057fe5fe3"' in md
    assert "xcz_kind: \"ci\"" in md
    assert "xcz_has_ai: False" in md
    assert 'xcz_dynasty_tr: "清代"' in md
    assert "xcz_work_likes: 200" in md
    assert "xcz_work_views: 5000" in md
    assert "xcz_collections_count: 5" in md
    assert "xcz_quotes_count: 3" in md


def test_make_markdown_includes_content_translation_annotation():
    md = make_markdown(SAMPLE_QUOTE)
    assert "## 原文" in md
    assert "## 译文" in md
    assert "## 注释" in md
    assert "秋风渐起" in md  # translation
    assert "赌书：用赌书决定饮茶" in md  # annotation
    assert "李清照" in md  # annotation 里有这个


def test_make_markdown_includes_appreciation_intro_author_desc():
    md = make_markdown(SAMPLE_QUOTE)
    assert "## 赏析" in md
    assert "## 创作背景" in md
    assert "## 作者简介" in md
    assert "悼亡词" in md  # appreciation
    assert "悼念亡妻卢氏" in md  # intro
    assert "饮水词人" in md  # author_desc


def test_make_markdown_includes_master_comment():
    md = make_markdown(SAMPLE_QUOTE)
    assert "## 大家点评" in md
    assert "王国维" in md


def test_make_markdown_handles_minimal_work():
    """最少字段的 work（无 translation/annotation/appreciation 等）应不报错。"""
    minimal = {
        "work": {
            "title": "静夜思",
            "authorName": "李白",
            "dynasty": "唐",
            "kind": "shi",
            "content": "床前明月光\r\n疑是地上霜",
            "workId": 1,
            "objectId": "x1",
        },
        "quote": "床前明月光",
        "quoteId": 100,
        "objectId": "q1",
    }
    md = make_markdown(minimal)
    assert "title: 静夜思" in md
    # 不应有 None
    assert "None" not in md


def test_poem_output_dir_ci():
    work = {"kind": "ci", "dynasty": "宋"}
    from pathlib import Path
    dir_ = poem_output_dir(work, Path("/tmp"))
    assert str(dir_).endswith("词/宋词")


def test_poem_output_dir_qu():
    work = {"kind": "qu"}
    from pathlib import Path
    dir_ = poem_output_dir(work, Path("/tmp"))
    assert str(dir_).endswith("曲")


def test_poem_output_dir_tang_shi():
    work = {"kind": "shi", "dynasty": "唐"}
    from pathlib import Path
    dir_ = poem_output_dir(work, Path("/tmp"))
    assert str(dir_).endswith("诗/唐诗")


def test_poem_output_dir_other_dynasty():
    work = {"kind": "shi", "dynasty": "魏晋"}
    from pathlib import Path
    dir_ = poem_output_dir(work, Path("/tmp"))
    assert str(dir_).endswith("诗/历代诗")
