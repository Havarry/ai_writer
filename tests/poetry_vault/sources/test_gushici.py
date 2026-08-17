"""gushici.py 单元测试。"""
import pytest
from scripts.poetry_vault.sources.gushici import (
    parse_detail,
    parse_list_page,
    slugify_chinese,
    make_markdown,
    list_page_urls,
)


DETAIL_HTML = """<!DOCTYPE html>
<html><head><title>寒食原文、翻译及赏析_韩翃_古诗词网</title></head>
<body>
<div class="gushici">
<div class="gushici-box">
<p class="tit"><a href="/shici/51/10719.html"><b>寒食</b></a></p>
<p class="source"><a href="/t/1/174/">唐代</a><span>：</span><a href="/t/4/4678/">韩翃</a></p>
<div class="gushici-box-text">
春城无处不飞花，寒食东风御柳斜。<br />
日暮汉宫传蜡烛，轻烟散入五侯家。
</div>
</div>
<div class="tag">
<a href="/t/1/68/" title="唐诗三百首">唐诗三百首</a>
<a href="/t/1/52/" title="寒食节">寒食节</a>
<a href="/t/4/4817/" title="小学生必背古诗80首">小学生必背古诗80首</a>
</div>
</div>

<h2><span>译文及注释</span></h2>
<p>暮春长安城处处柳絮飞舞、落红无数。</p>

<h2><span>创作背景</span></h2>
<p>德宗时制诰缺乏人才。</p>

<h2><span>赏析</span></h2>
<p>这是一首讽刺诗。</p>

<h2><span>赏析二</span></h2>
<p>诗人的笔法巧妙含蓄。</p>

<div class="detail">footer</div>
</body></html>"""


LIST_HTML = """<html>
<body>
<div class="gushici"><a href="/shici/51/10719.html">寒食</a></div>
<div class="gushici"><a href="/shici/52/41814.html">八声甘州</a></div>
<div class="gushici"><a href="/shici/51/10719.html">寒食 重复</a></div>
</body>
</html>"""


def test_parse_detail_extracts_title():
    p = parse_detail(DETAIL_HTML)
    assert p["title"] == "寒食"


def test_parse_detail_extracts_author_and_dynasty():
    p = parse_detail(DETAIL_HTML)
    assert p["author"] == "韩翃"
    assert "唐" in p["dynasty"]  # 实测是 "唐代"


def test_parse_detail_extracts_content():
    p = parse_detail(DETAIL_HTML)
    assert "春城无处不飞花" in p["content"]
    assert "日暮汉宫传蜡烛" in p["content"]
    assert "<br" not in p["content"]


def test_parse_detail_extracts_tags():
    p = parse_detail(DETAIL_HTML)
    assert "唐诗三百首" in p["tags"]
    assert "寒食节" in p["tags"]


def test_parse_detail_extracts_yiwen_beijing_shangxi():
    p = parse_detail(DETAIL_HTML)
    assert "暮春长安城" in p["yiwen"]
    assert "德宗" in p["beijing"]
    assert "讽刺诗" in p["shangxi"]
    # 赏析二合并到 shangxi
    assert "笔法巧妙" in p["shangxi"]


def test_parse_list_page_returns_urls_dedup():
    urls = parse_list_page(LIST_HTML)
    assert len(urls) == 2  # 寒食重复被去重
    assert "/shici/51/10719.html" in urls
    assert "/shici/52/41814.html" in urls


def test_slugify_chinese_basic():
    assert slugify_chinese("寒食") == "寒食"
    assert slugify_chinese("李白·静夜思") == "李白·静夜思"
    assert slugify_chinese("") == "untitled"


def test_slugify_chinese_removes_invalid():
    # 移除文件系统非法字符
    assert "/" not in slugify_chinese("a/b")
    assert ":" not in slugify_chinese("a:b")


def test_make_markdown_includes_frontmatter():
    p = parse_detail(DETAIL_HTML)
    md = make_markdown(p)
    assert "---" in md
    assert "title: 寒食" in md
    assert 'author: "[[韩翃]]"' in md
    assert "dynasty: 唐" in md
    assert "唐诗三百首" in md  # 在标签区


def test_make_markdown_includes_yiwen_beijing_shangxi():
    p = parse_detail(DETAIL_HTML)
    md = make_markdown(p)
    assert "## 译文" in md
    assert "## 创作背景" in md
    assert "## 赏析" in md


def test_list_page_urls_returns_correct_pattern():
    urls = list_page_urls("/t/4/4817", max_pages=3)
    assert urls[0].endswith("/t/4/4817/index.html")
    assert urls[1].endswith("/t/4/4817/index_2.html")
    assert urls[2].endswith("/t/4/4817/index_3.html")


def test_make_markdown_id_is_stable():
    p = parse_detail(DETAIL_HTML)
    md1 = make_markdown(p)
    md2 = make_markdown(p)
    # 提取 ID 行
    import re
    id1 = re.search(r"^id: (.+)$", md1, re.MULTILINE).group(1)
    id2 = re.search(r"^id: (.+)$", md2, re.MULTILINE).group(1)
    assert id1 == id2
    assert "韩翃" in id1
    assert "寒食" in id1


def test_make_markdown_handles_dynasty_normalization():
    html = DETAIL_HTML.replace('">唐代<', '">先秦<')
    p = parse_detail(html)
    assert p["dynasty"] == "先秦"
    md = make_markdown(p)
    assert "dynasty: 先秦" in md
