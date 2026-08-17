"""gushici.net 采集器。

站点结构（实测）：
- 详情页: https://www.gushici.net/shici/{cat}/{id}.html
  - 含：原文、译文、注释、创作背景、赏析、赏析二
  - 诗题在 <h1> 或 <b> 标签
  - 朝代/作者在 `.source` div
  - 标签在 `.tag` div（主题、选本、词牌）
- 列表页: https://www.gushici.net/t/{type}/{id}/index[_N].html
  - type=1 朝代/作者/主题/词牌, type=4 选本
  - 分页：index.html / index_2.html / index_3.html ...
  - 每页 10-15 首
- 反爬：Cloudflare CDN，但 UA 足够即可

策略（不全量）：
1. 蒙学：小学生必背 80 首（9 页 ~80 首）
2. 选本：唐诗三百首、宋词三百首、诗经、楚辞、千家诗等
3. 主题：春节、中秋、七夕、重阳、寒食、清明、端午、元宵、母亲、思乡、送别、边塞、月
4. 核心 30 位作者：抓前 3-5 页作品
"""
import re
import time
from pathlib import Path
from typing import List, Dict, Optional
from urllib.request import urlopen, Request
from urllib.parse import urljoin

USER_AGENT = "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36"
BASE_URL = "https://www.gushici.net"


def fetch(url: str, timeout: int = 15) -> str:
    """简单 HTTP GET，带完整浏览器 headers。"""
    req = Request(
        url,
        headers={
            "User-Agent": USER_AGENT,
            "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
            "Accept-Language": "zh-CN,zh;q=0.9,en;q=0.8",
            "Accept-Charset": "utf-8",
            "Accept-Encoding": "identity",
            "Connection": "keep-alive",
        },
    )
    with urlopen(req, timeout=timeout) as resp:
        return resp.read().decode("utf-8", errors="replace")


def parse_detail(html: str) -> Dict:
    """解析诗作详情页。

    返回字段：
    - title: 诗题
    - author: 作者
    - dynasty: 朝代（先秦/汉/魏晋/南北朝/唐/宋/元/明/清/近代/现代）
    - content: 原文（去掉 <br> 标签，多行合并为单段）
    - yiwen: 译文
    - zhushi: 注释
    - beijing: 创作背景
    - shangxi: 赏析（含赏析一/二合并）
    - tags: 标签列表
    """
    # 标题
    # 优先：<h1>寒食</h1>
    # 备选：<p class="tit"><a><b>寒食</b></a></p>
    title_match = re.search(r'<h1[^>]*>([^<]+)</h1>', html)
    if not title_match:
        title_match = re.search(r'<p class="tit">.*?<b>([^<]+)</b>', html, re.DOTALL)
    title = title_match.group(1).strip() if title_match else ""

    # 作者和朝代：从 .source 区域提取
    source_match = re.search(
        r'<p class="source">.*?href="[^"]*"[^>]*>([^<]+)</a>\s*<span>：</span>\s*<a[^>]*>([^<]+)</a>',
        html,
        re.DOTALL,
    )
    dynasty, author = "", ""
    if source_match:
        dynasty = source_match.group(1).strip()
        author = source_match.group(2).strip()

    # 原文：在 .gushici-box-text div 里，去掉 <br>
    text_match = re.search(r'<div class="gushici-box-text">(.*?)</div>', html, re.DOTALL)
    content = ""
    if text_match:
        raw = text_match.group(1)
        # 替换 <br> 为换行
        raw = re.sub(r'<br\s*/?>', '\n', raw, flags=re.IGNORECASE)
        # 去掉其他 HTML 标签
        raw = re.sub(r'<[^>]+>', '', raw)
        # 去掉 HTML 实体
        raw = raw.replace('&nbsp;', ' ').replace('&amp;', '&')
        content = raw.strip()

    # 标签：在 .tag div 里
    tags = []
    tag_match = re.search(r'<div class="tag">(.*?)</div>', html, re.DOTALL)
    if tag_match:
        for tag_link in re.finditer(r'<a[^>]*title="([^"]+)"', tag_match.group(1)):
            tags.append(tag_link.group(1).strip())

    # 译文、注释、创作背景、赏析：找各 H2 标题后的内容
    def extract_section(html: str, header_text: str) -> str:
        """找到 header 文本后的内容到下一个 ckzl div、detail div 或下一个 H2。

        H2 内部允许有 <span> 等标签。用 lookhead/lookbehind 锚定 header_text。
        """
        # 模式：<h2 ...> ... header_text ... </h2> 之后到下一个终止符
        # 用 lookbehind 不允许 header_text 紧跟 "二"（避免赏析匹配到赏析二）
        # 终止符：下一个 H2、ckzl div、detail div
        # header_text 的末尾可能是 "二"，所以用 \b 边界
        pattern = r'<h2[^>]*>[^<]*(?:<[^>]+>[^<]*)*?' + re.escape(header_text) + r'(?![^<>]*二)[^<]*(?:<[^>]+>[^<]*)*?</h2>(.*?)(?=<h2|<div class="(?:ckzl|detail))'
        m = re.search(pattern, html, re.DOTALL)
        if not m:
            return ""
        raw = m.group(1)
        raw = re.sub(r'<br\s*/?>', '\n', raw, flags=re.IGNORECASE)
        raw = re.sub(r'<[^>]+>', '', raw)
        raw = raw.replace('&nbsp;', ' ').replace('&amp;', '&')
        return raw.strip()

    yiwen = extract_section(html, "译文及注释") or extract_section(html, "译文")
    zhushi = ""  # 译文及注释 包含 译文+注释；分离较复杂，存到 yiwen 字段
    beijing = extract_section(html, "创作背景")
    shangxi = extract_section(html, "赏析")
    shangxi_er = extract_section(html, "赏析二")
    if shangxi_er:
        shangxi = (shangxi + "\n\n" + shangxi_er).strip()

    return {
        "title": title,
        "author": author,
        "dynasty": dynasty,
        "content": content,
        "yiwen": yiwen,
        "beijing": beijing,
        "shangxi": shangxi,
        "tags": tags,
        "source": "gushici.net",
    }


def parse_list_page(html: str) -> List[str]:
    """解析列表页，返回诗作详情页 URL 列表。"""
    urls = []
    for m in re.finditer(r'href="(/shici/\d+/\d+\.html)"', html):
        urls.append(m.group(1))
    # 去重保持顺序
    seen = set()
    unique = []
    for u in urls:
        if u not in seen:
            seen.add(u)
            unique.append(u)
    return unique


def list_page_urls(tag_path: str, max_pages: int = 20) -> List[str]:
    """返回 tag 路径下所有分页的列表页 URL。

    tag_path: e.g. '/t/4/4817'（去掉末尾 / 和 /index.html）
    """
    urls = [urljoin(BASE_URL, tag_path + "/index.html")]
    for i in range(2, max_pages + 1):
        urls.append(urljoin(BASE_URL, f"{tag_path}/index_{i}.html"))
    return urls


def slugify_chinese(text: str) -> str:
    """简单 slugify：保留中文 + 转拼音首字母 fallback。

    v1 直接用中文（文件名支持 UTF-8），去掉标点。
    """
    text = re.sub(r'[\\/:*?"<>|]', '', text)
    text = re.sub(r'\s+', '-', text.strip())
    return text or "untitled"


def infer_form(poem: Dict) -> str:
    """根据标签和原文形态判断体裁，返回“诗”或“词”。

    gushici.net 的详情页通常带有“宋词三百首/宋词精选”标签；没有标签
    时，用原文的分片长度判断词的长短句形态，避免把宋诗统一写进词目录。
    """
    tags = set(poem.get("tags", []) or [])
    if tags & {"宋词三百首", "宋词精选"}:
        return "词"

    content = poem.get("content", "") or ""
    lines = [line.strip() for line in content.splitlines() if line.strip()]
    if any(re.search(r"(?:上片|下片|上阕|下阕)", line) for line in lines):
        return "词"
    if len(lines) in (2, 3, 4):
        lengths = [len(re.sub(r"[，。！？；：、（）()【】\[\]]", "", line)) for line in lines]
        # 词通常是少量分片、长短句差异明显；近体诗各行长度较均匀。
        if lengths and max(lengths) >= 30 and max(lengths) - min(lengths) >= 12:
            return "词"
    return "诗"


def dynasty_norm(dynasty: str) -> str:
    """将 gushici.net 的“唐代”等写法统一成 vault frontmatter 写法。"""
    return {
        "先秦": "先秦", "汉": "汉", "两汉": "汉", "魏晋": "魏晋",
        "南北朝": "南北朝", "隋": "隋", "隋代": "隋", "唐": "唐",
        "唐代": "唐", "五代": "五代", "宋": "宋", "宋代": "宋",
        "金": "金", "金朝": "金", "元": "元", "元代": "元",
        "明": "明", "明代": "明", "清": "清", "清代": "清",
        "近代": "近代", "现代": "现代",
    }.get(dynasty, dynasty)


def poem_output_dir(poem: Dict, vault: Path) -> Path:
    """按体裁和朝代把诗作分发到 vault 对应目录。"""
    form = infer_form(poem)
    if form == "词":
        return vault / "02 Resources" / "词" / "宋词"

    dynasty = dynasty_norm(poem.get("dynasty", ""))
    if dynasty == "唐":
        folder = "唐诗"
    elif dynasty == "宋":
        folder = "宋诗"
    else:
        folder = "历代诗"
    return vault / "02 Resources" / "诗" / folder


def make_markdown(poem: Dict) -> str:
    """生成 vault 用 markdown（含 frontmatter + 完整字段）。"""
    tags = poem.get("tags", []) or []
    title = poem["title"] or "无名"
    author = poem["author"] or "佚名"
    dynasty = poem["dynasty"] or "未知"
    content = poem.get("content", "")
    yiwen = poem.get("yiwen", "")
    beijing = poem.get("beijing", "")
    shangxi = poem.get("shangxi", "")
    form = infer_form(poem)

    # 文件 ID
    id_slug = f"gushici-{dynasty}-{slugify_chinese(author)}-{slugify_chinese(title)}"

    # 朝代标准化
    dynasty_norm_value = dynasty_norm(dynasty)

    # 难度
    difficulty = "蒙学-低" if "小学生必背" in tags else "进阶"

    # sources_yaml
    sources_yaml = "  - gushici.net\n  - https://www.gushici.net"

    fm = [
        "---",
        f"type: {form}",
        f"id: {id_slug}",
        f"title: {title}",
        f'author: "[[{author}]]"',
        f"dynasty: {dynasty_norm_value}",
        f"form: {form}",
        "themes: []",
        "imagery: []",
        "allusions: []",
        "tags: []",
        "status: 未读",
        f"difficulty: {difficulty}",
        "created: 2026-08-17",
        "updated: 2026-08-17",
        "sources:",
        sources_yaml,
        "---",
    ]

    body = [f"# {title}", ""]

    body.append("> [!quote] 原文")
    for line in content.split("\n"):
        body.append(f"> {line}" if line.strip() else ">")
    body.append("")

    if yiwen:
        body.append("## 译文")
        body.append("> " + yiwen.replace("\n", "\n> "))
        body.append("")

    if beijing:
        body.append("## 创作背景")
        body.append(beijing)
        body.append("")

    if shangxi:
        body.append("## 赏析")
        body.append(shangxi)
        body.append("")

    body.append("## 标签")
    if tags:
        body.append(", ".join(f"`{t}`" for t in tags))
    else:
        body.append("（无）")
    body.append("")

    return "\n".join(fm) + "\n\n" + "\n".join(body)


# 选本 + 主题 + 作者 列表（v1 采集目标）
COLLECT_TARGETS = [
    # 选本（type=4）
    {"path": "/t/4/4817", "name": "小学生必背古诗80首", "max_pages": 9},
    {"path": "/t/1/68", "name": "唐诗三百首", "max_pages": 30},  # ~300 首
    {"path": "/t/1/76", "name": "宋词三百首", "max_pages": 30},
    {"path": "/t/1/72", "name": "古诗三百首", "max_pages": 30},
    {"path": "/t/1/42", "name": "诗经", "max_pages": 30},
    {"path": "/t/1/77", "name": "楚辞", "max_pages": 5},
    {"path": "/t/1/80", "name": "乐府", "max_pages": 30},
    {"path": "/t/1/68", "name": "唐诗精选", "max_pages": 10},  # 备用
    # 主题（type=1）
    {"path": "/t/1/47", "name": "春节", "max_pages": 3},
    {"path": "/t/1/67", "name": "元宵", "max_pages": 3},
    {"path": "/t/1/70", "name": "寒食", "max_pages": 3},
    {"path": "/t/1/71", "name": "清明", "max_pages": 3},
    {"path": "/t/1/79", "name": "七夕", "max_pages": 3},
    {"path": "/t/1/74", "name": "端午", "max_pages": 3},
    {"path": "/t/1/81", "name": "中秋", "max_pages": 3},
    {"path": "/t/1/83", "name": "重阳", "max_pages": 3},
    {"path": "/t/1/48", "name": "母亲", "max_pages": 3},
    {"path": "/t/1/31", "name": "思乡", "max_pages": 5},
    {"path": "/t/1/28", "name": "送别", "max_pages": 5},
    {"path": "/t/1/13", "name": "边塞", "max_pages": 5},
    {"path": "/t/1/9", "name": "月亮", "max_pages": 10},
]


# 核心 30 位作者（前 N 页；ID 按 gushici.net 作者目录校验）
CORE_AUTHORS = [
    {"id": "86", "name": "李白", "pages": 10},
    {"id": "87", "name": "杜甫", "pages": 10},
    {"id": "89", "name": "苏轼", "pages": 10},
    {"id": "125", "name": "白居易", "pages": 8},
    {"id": "92", "name": "王维", "pages": 5},
    {"id": "134", "name": "李商隐", "pages": 5},
    {"id": "93", "name": "柳永", "pages": 5},
    {"id": "127", "name": "辛弃疾", "pages": 5},
    {"id": "129", "name": "李清照", "pages": 3},
    {"id": "98", "name": "陆游", "pages": 5},
    {"id": "95", "name": "杜牧", "pages": 5},
    {"id": "155", "name": "王昌龄", "pages": 3},
    {"id": "131", "name": "刘禹锡", "pages": 5},
    {"id": "103", "name": "王勃", "pages": 3},
    {"id": "108", "name": "韩愈", "pages": 3},
    {"id": "111", "name": "岑参", "pages": 3},
    {"id": "150", "name": "温庭筠", "pages": 3},
    {"id": "146", "name": "韦应物", "pages": 3},
    {"id": "136", "name": "孟浩然", "pages": 3},
    {"id": "102", "name": "曹植", "pages": 3},
    {"id": "100", "name": "屈原", "pages": 3},
    {"id": "135", "name": "陶渊明", "pages": 3},
    {"id": "139", "name": "王安石", "pages": 3},
    {"id": "143", "name": "欧阳修", "pages": 3},
    {"id": "117", "name": "秦观", "pages": 3},
    {"id": "110", "name": "晏殊", "pages": 3},
    {"id": "113", "name": "岳飞", "pages": 2},
    {"id": "101", "name": "李煜", "pages": 3},
    {"id": "104", "name": "元稹", "pages": 3},
    {"id": "142", "name": "晏几道", "pages": 3},
]


def collect_one_target(target: Dict, vault: Path, rate_limit: float = 0.5) -> int:
    """采集单个 target 的诗作到 vault，返回本次新写入文件数（去重）。"""
    written = 0
    seen_ids = set()
    for page_url in list_page_urls(target["path"], target["max_pages"]):
        try:
            list_html = fetch(page_url)
        except Exception as e:
            print(f"  列表页失败 {page_url}: {e}")
            continue
        urls = parse_list_page(list_html)
        if not urls:
            break  # 已无更多
        for rel_url in urls:
            detail_url = urljoin(BASE_URL, rel_url)
            try:
                detail_html = fetch(detail_url)
                poem = parse_detail(detail_html)
                if not poem["title"]:
                    continue
                # ID 去重：同一首诗可能同时出现在选本、主题和作者列表。
                poem_id = f"gushici-{poem['dynasty']}-{slugify_chinese(poem['author'])}-{slugify_chinese(poem['title'])}"
                if poem_id in seen_ids:
                    continue
                seen_ids.add(poem_id)
                md = make_markdown(poem)
                out_dir = poem_output_dir(poem, vault)
                out_dir.mkdir(parents=True, exist_ok=True)
                out_path = out_dir / f"{poem_id}.md"
                # 支持中断后重跑：已存在的同源文件不覆盖，也不重复计数。
                if out_path.exists():
                    continue
                out_path.write_text(md, encoding="utf-8")
                written += 1
            except Exception as e:
                print(f"  详情页失败 {detail_url}: {e}")
            time.sleep(rate_limit)
        time.sleep(rate_limit)
    return written


def collect_author(author: Dict, vault: Path, rate_limit: float = 0.5) -> int:
    """采集单个作者的作品（前 N 页）。"""
    return collect_one_target(
        {"path": f"/t/1/{author['id']}", "name": author["name"], "max_pages": author["pages"]},
        vault,
        rate_limit,
    )


def collect_all(vault: Path, rate_limit: float = 0.5, max_per_target: int = 500) -> Dict[str, int]:
    """主入口：采集选本 + 主题 + 作者，返回每个 target 的写入数。"""
    results = {}
    print(f"=== 采集选本 + 主题 ({len(COLLECT_TARGETS)} 个) ===")
    for target in COLLECT_TARGETS:
        key = f"[{target['name']}]"
        print(f"  {key} ...")
        n = collect_one_target(target, vault, rate_limit)
        results[key] = n
        print(f"    → {n} 首")

    print(f"\n=== 采集核心作者 ({len(CORE_AUTHORS)} 位) ===")
    for author in CORE_AUTHORS:
        key = f"[{author['name']}]"
        print(f"  {key} ...")
        n = collect_author(author, vault, rate_limit)
        results[key] = n
        print(f"    → {n} 首")

    return results


if __name__ == "__main__":
    import argparse
    parser = argparse.ArgumentParser()
    parser.add_argument("--vault", required=True)
    parser.add_argument("--rate-limit", type=float, default=0.5, help="请求间隔秒")
    parser.add_argument("--targets-only", action="store_true", help="只跑选本+主题")
    parser.add_argument("--authors-only", action="store_true", help="只跑作者")
    args = parser.parse_args()
    vault = Path(args.vault)
    if args.targets_only:
        for t in COLLECT_TARGETS:
            n = collect_one_target(t, vault, args.rate_limit)
            print(f"{t['name']}: {n}")
    elif args.authors_only:
        for a in CORE_AUTHORS:
            n = collect_author(a, vault, args.rate_limit)
            print(f"{a['name']}: {n}")
    else:
        collect_all(vault, args.rate_limit)
