"""xcz.im (西窗烛) LeanCloud API 采集器。

数据源：avoscloud.com LeanCloud 后端，调用 getWorksByCollection
- 公共 xcz app id (9pq709je4y36ubi10xphdpovula77enqrz27idozgry7x644)
- 签名由用户提供（短期有效，可复用）

返回字段（每首 work）：
- authorName: 作者
- dynasty: 朝代（唐/宋/元/清/周/...）
- layout: 排版（center 等）
- content: 原文（含 \\r\\n 换行）
- workId: 数字 ID（自增）
- title: 诗题
- objectId: LeanCloud objectId（24 字符）
- createdAt / updatedAt: ISO 时间戳
- ACL: 权限对象
- __type / className: LeanCloud 元数据

注意：
1. content 字段里换行是裸 \\r\\n，Python json.load 用 strict=False 解析
2. 没有 译文/赏析/创作背景 — 这些只有 list view，没有详情接口可用
3. LeanCloud API 是无登录公开的，符合采集要求
4. **所有字段都要保留**（用户明确要求"把接口字段内容全部采集回来"）
"""
import json
import re
import time
from pathlib import Path
from typing import List, Dict, Optional
from urllib.request import urlopen, Request

# 用户提供的固定 headers（来自浏览器 devtools）
LC_ID = "9pq709je4y36ubi10xphdpovula77enqrz27idozgry7x644"
LC_SIGN = "f30ef9bc6cd987a6a0c1f4e2caad8819,1787017142544"
USER_AGENT = "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/151.0.0.0 Safari/537.36"

API_URL = "https://avoscloud.com/1.1/call/getWorksByCollection"


# 选本清单（来自 m.xichuangzhu.com/library 页面）
COLLECTIONS = [
    {"id": "57ea81d38ac247005be5621c", "name": "唐诗三百首"},
    {"id": "57ea81d30bd1d0005b1a8fb2", "name": "宋词三百首"},
    {"id": "57ea81d3bf22ec00588688db", "name": "给孩子的诗"},
    {"id": "57ea81d4da2f600060e88946", "name": "诗经全集"},
    {"id": "57ea81d5a34131006252a4e5", "name": "古诗十九首"},
    {"id": "57ea81e4c4c971005f84e1aa", "name": "乐府诗集"},
    {"id": "57ea81e5a0bb9f00585c94d3", "name": "楚辞全集"},
    {"id": "5a2a00bc9f54547de0eb6d92", "name": "千家诗"},
    {"id": "5aa8c33d9f5454006a20a32c", "name": "白香词谱"},
    {"id": "5aa9dee0a22b9d0045a6bbab", "name": "元曲三百首"},
    {"id": "5aa9e25c9f545448cf1ce43d", "name": "元曲精选"},
    {"id": "5aae71f22f301e003670ea0d", "name": "声律启蒙"},
    {"id": "5ab3057bee920a396f178b12", "name": "幼学琼林"},
    # 主题/分类集合（按需）
    # {"id": "57ea81d70e3dd90058377b80", "name": "战争"},
    # {"id": "57ea81dbbf22ec005886892f", "name": "怀古"},
    # {"id": "57ea81db0bd1d0005b1a9003", "name": "离别"},
    # {"id": "57ea81dc816dfa005eff4c7b", "name": "孤独"},
    # {"id": "57ea81dc8ac247005be5626e", "name": "壮志"},
    # {"id": "57ea81dcc4c971005f84e136", "name": "田园"},
    # {"id": "57ea81ddd2030900695e3f26", "name": "边塞"},
    # {"id": "57ea81dd0e3dd90058377ba8", "name": "茶"},
    # {"id": "5836c5a6c4c9710054ac1e59", "name": "友情"},
    # {"id": "5836c5a667f3560065f530da", "name": "羁旅"},
    # {"id": "5836c5a7ac502e006c0691ad", "name": "哲理"},
    # {"id": "5836c5a7c59e0d0057795476", "name": "酒"},
]


def fetch_page(collection_id: str, page: int = 1, per_page: int = 100, timeout: int = 30) -> List[Dict]:
    """单页采集 LeanCloud API。

    返回 List[Dict]，每 dict 是完整 work 对象（含 ACL/createdAt 等所有字段）。
    """
    req = Request(
        API_URL,
        data=json.dumps({"collectionId": collection_id, "page": page, "perPage": per_page}).encode("utf-8"),
        headers={
            "User-Agent": USER_AGENT,
            "Accept": "*/*",
            "Content-Type": "application/json;charset=UTF-8",
            "Origin": "http://m.xichuangzhu.com",
            "Referer": "http://m.xichuangzhu.com/",
            "x-lc-id": LC_ID,
            "x-lc-prod": "1",
            "x-lc-sign": LC_SIGN,
            "x-lc-ua": "LeanCloud-JS-SDK/3.15.0 (Browser)",
        },
        method="POST",
    )
    with urlopen(req, timeout=timeout) as resp:
        raw = resp.read().decode("utf-8", errors="replace")
    # strict=False 接受 content 里裸 \r\n
    data = json.loads(raw, strict=False)
    return data.get("result", [])


def fetch_all(collection_id: str, per_page: int = 100, rate_limit: float = 0.3,
              max_pages: int = 100) -> List[Dict]:
    """翻页采集所有 works，直到 result 为空。"""
    all_works = []
    for page in range(1, max_pages + 1):
        works = fetch_page(collection_id, page=page, per_page=per_page)
        if not works:
            break
        all_works.extend(works)
        if len(works) < per_page:
            break  # last page
        time.sleep(rate_limit)
    return all_works


def slugify_chinese(text: str) -> str:
    """保留中文，去掉文件系统非法字符。"""
    text = re.sub(r'[\\/:*?"<>|]', '', text)
    text = re.sub(r'\s+', '-', text.strip())
    return text or "untitled"


def infer_form(poem: Dict) -> str:
    """根据选本名（外部传入）和朝代推断体裁。

    实际调用时由 collect_one_collection 传入 collection_name，避免单纯用 content 长度误判。
    """
    # 默认：保留外部决定（collection_name 决定）
    return poem.get("_form", "诗")


def poem_output_dir(poem: Dict, vault: Path) -> Path:
    """按体裁和朝代把诗作分发到 vault 对应目录。

    优先看 _form / _collection（外部注入）；其次看朝代。
    """
    form = poem.get("_form", "诗")
    if form == "词":
        return vault / "02 Resources" / "词" / "宋词"
    if form == "曲":
        return vault / "02 Resources" / "曲"
    if form == "赋":
        return vault / "02 Resources" / "赋"
    if form == "文":
        return vault / "02 Resources" / "文"

    # 默认诗：按朝代分
    dynasty = poem.get("dynasty", "")
    if dynasty == "唐":
        folder = "唐诗"
    elif dynasty == "宋":
        folder = "宋诗"
    elif dynasty in ("元", "金", "金朝"):
        folder = "元诗"
    else:
        folder = "历代诗"
    return vault / "02 Resources" / "诗" / folder


def make_markdown(poem: Dict, collection_name: str = "") -> str:
    """生成 vault 用 markdown，**保留所有接口字段**为 frontmatter。

    设计：
    - frontmatter 含结构化字段（直接对应 LeanCloud API）
    - body 显示原文 + 数据来源备注
    """
    title = poem.get("title", "") or "无名"
    author = poem.get("authorName", "") or "佚名"
    dynasty = poem.get("dynasty", "") or "未知"
    content = poem.get("content", "") or ""
    # 清理裸 \r（API 返回的换行）
    content = content.replace("\r\n", "\n").replace("\r", "\n").strip()
    layout = poem.get("layout", "")
    work_id = poem.get("workId", "")
    object_id = poem.get("objectId", "")
    created_at = poem.get("createdAt", "")
    updated_at = poem.get("updatedAt", "")
    acl = poem.get("ACL", {})

    # 朝代标准化
    DYNASTY_NORM = {
        "先秦": "先秦", "汉": "汉", "两汉": "汉", "魏晋": "魏晋",
        "南北朝": "南北朝", "隋": "隋", "唐": "唐", "五代": "五代",
        "五代十国": "五代", "宋": "宋", "金": "金", "金朝": "金",
        "元": "元", "明": "明", "清": "清", "周": "周", "东周": "周",
    }.get(dynasty, dynasty)

    # ID（用 objectId 唯一标识）
    poem_id = f"xcz-{object_id or work_id}"

    # 来源信息
    sources_yaml = [
        "  - xcz.im (西窗烛)",
        "  - https://m.xichuangzhu.com",
    ]
    if collection_name:
        sources_yaml.append(f"  - 选本: {collection_name}")
    sources_yaml.append(f"  - workId: {work_id}")
    sources_yaml.append(f"  - objectId: {object_id}")

    # frontmatter 包含 LeanCloud API 全部字段（用户要求"全部采集回来"）
    acl_yaml = json.dumps(acl, ensure_ascii=False) if acl else ""

    fm = [
        "---",
        "type: 诗",
        f"id: {poem_id}",
        f"title: {title}",
        f'author: "[[{author}]]"',
        f"dynasty: {DYNASTY_NORM}",
        "form: 诗",  # 由 collection 决定更准；保留默认
        "themes: []",
        "imagery: []",
        "allusions: []",
        "tags: []",
        "status: 未读",
        "difficulty: 进阶",
        "created: 2026-08-17",
        "updated: 2026-08-17",
        "",
        "# --- xcz LeanCloud 原始字段 ---",
        f"xcz_work_id: {work_id}",
        f"xcz_object_id: \"{object_id}\"",
        f"xcz_layout: \"{layout}\"",
        f"xcz_created_at: \"{created_at}\"",
        f"xcz_updated_at: \"{updated_at}\"",
        f"xcz_acl: '{acl_yaml}'",
        f"xcz_collection: \"{collection_name}\"",
        "",
        "sources:",
        *sources_yaml,
        "---",
    ]

    body = [f"# {title}", ""]
    body.append(f"**作者**：{author}  ")
    body.append(f"**朝代**：{dynasty}  ")
    if collection_name:
        body.append(f"**选本**：{collection_name}  ")
    body.append(f"**workId**：{work_id}  ")
    body.append(f"**objectId**：`{object_id}`  ")
    body.append("")
    body.append("> [!quote] 原文")
    for line in content.split("\n"):
        body.append(f"> {line}" if line.strip() else ">")
    body.append("")

    body.append("## 元数据")
    body.append(f"- layout: `{layout}`")
    body.append(f"- createdAt: `{created_at}`")
    body.append(f"- updatedAt: `{updated_at}`")
    body.append("")
    body.append("## 数据来源")
    body.append("- 选自 **西窗烛**（xcz.im）" + (f" / 选本《{collection_name}》" if collection_name else ""))
    body.append("- 通过 LeanCloud BaaS API（avoscloud.com）公开采集")
    body.append(f"- workId: `{work_id}` | objectId: `{object_id}`")
    body.append("")

    return "\n".join(fm) + "\n\n" + "\n".join(body)


def collect_one_collection(collection: Dict, vault: Path, per_page: int = 100,
                            rate_limit: float = 0.3) -> int:
    """采集单个选集到 vault，返回写入文件数。"""
    collection_id = collection["id"]
    collection_name = collection["name"]

    print(f"  拉取选本《{collection_name}》({collection_id})...")
    try:
        works = fetch_all(collection_id, per_page=per_page, rate_limit=rate_limit)
    except Exception as e:
        print(f"  ❌ 拉取失败: {e}")
        return 0
    print(f"  → API 返回 {len(works)} 首")

    # 判断选本体裁
    form = "诗"
    if "词" in collection_name:
        form = "词"
    elif "曲" in collection_name:
        form = "曲"
    elif "赋" in collection_name:
        form = "赋"
    elif "文" in collection_name or "观止" in collection_name:
        form = "文"

    out_dir = vault / "02 Resources" / (
        "词/宋词" if form == "词" else
        "曲" if form == "曲" else
        "赋" if form == "赋" else
        "文" if form == "文" else
        f"诗/{_dynasty_folder_for_collection(collection_name, works)}"
    )
    out_dir.mkdir(parents=True, exist_ok=True)

    written = 0
    for w in works:
        # 注入 form + collection（让 poem_output_dir / make_markdown 知道上下文）
        w_with_ctx = dict(w)
        w_with_ctx["_form"] = form
        w_with_ctx["_collection"] = collection_name

        md = make_markdown(w_with_ctx, collection_name=collection_name)
        poem_id = f"xcz-{w.get('objectId') or w.get('workId')}"
        out_path = out_dir / f"{poem_id}.md"
        if out_path.exists():
            continue  # 断点续传
        out_path.write_text(md, encoding="utf-8")
        written += 1

    print(f"  → 新写入 {written} 个文件到 {out_dir.relative_to(vault)}")
    return written


def _dynasty_folder_for_collection(collection_name: str, works: List[Dict]) -> str:
    """根据选本名 + 实际朝代推断目录。

    默认策略：唐诗三百首 → 唐诗；宋词三百首 → 词/宋词（已在 form 判断里走）；
    诗经/楚辞 → 历代诗（先秦）；其他 → 历代诗。
    """
    if "唐诗" in collection_name:
        return "唐诗"
    if "宋诗" in collection_name:
        return "宋诗"
    if "元诗" in collection_name:
        return "元诗"
    if "词" in collection_name:
        return "词"
    if "曲" in collection_name:
        return "曲"
    if "诗经" in collection_name or "楚辞" in collection_name or "乐府" in collection_name:
        return "历代诗"
    if "千家" in collection_name or "启蒙" in collection_name or "幼学" in collection_name:
        return "蒙学"  # 蒙学专属目录
    if "白香词" in collection_name:
        return "词"  # 白香词谱是词
    if "观止" in collection_name:
        return "文"
    # 兜底：从 works 里看朝代分布
    dynasties = {w.get("dynasty", "") for w in works if w.get("dynasty")}
    if dynasties == {"唐"}:
        return "唐诗"
    if dynasties == {"宋"}:
        return "宋诗"
    return "历代诗"


def collect_all(vault: Path, per_page: int = 100, rate_limit: float = 0.3,
                collections_filter: Optional[List[str]] = None) -> Dict[str, int]:
    """采集所有选集到 vault。

    collections_filter: 选本名列表，只采集这些；None 采集全部。
    """
    results = {}
    targets = COLLECTIONS
    if collections_filter:
        targets = [c for c in COLLECTIONS if c["name"] in collections_filter]
    print(f"=== 采集 {len(targets)} 个选集 ===")
    for c in targets:
        print(f"\n[{c['name']}]")
        try:
            n = collect_one_collection(c, vault, per_page=per_page, rate_limit=rate_limit)
            results[c["name"]] = n
        except Exception as e:
            print(f"  ❌ 异常: {e}")
            results[c["name"]] = 0
    return results


if __name__ == "__main__":
    import argparse
    parser = argparse.ArgumentParser()
    parser.add_argument("--vault", required=True)
    parser.add_argument("--per-page", type=int, default=100)
    parser.add_argument("--rate-limit", type=float, default=0.3)
    parser.add_argument("--collections", help="逗号分隔的选本名（默认全部）")
    parser.add_argument("--one", help="只采一个选本（用 name）")
    args = parser.parse_args()
    vault = Path(args.vault)

    if args.one:
        target = next((c for c in COLLECTIONS if c["name"] == args.one), None)
        if not target:
            print(f"❌ 选本 {args.one} 不在清单里")
            print(f"  可用：{', '.join(c['name'] for c in COLLECTIONS)}")
            exit(1)
        collect_one_collection(target, vault, args.per_page, args.rate_limit)
    elif args.collections:
        names = [n.strip() for n in args.collections.split(",")]
        collect_all(vault, args.per_page, args.rate_limit, names)
    else:
        collect_all(vault, args.per_page, args.rate_limit)
