"""xcz.im 名句（getQuotes）采集器。

调用 avoscloud.com/1.1/call/getQuotes（同样公共 app id + 签名）。

每个名句结构：
- quote / quoteTr: 名句原文/繁体
- authorName / dynasty / kind: 作者/朝代/体裁
- viewsCount / likesCount: 流量统计
- quoteId / objectId: ID
- work (完整 work): 含 translation/annotation/appreciation/intro/foreword/authorDesc/masterComment
  → 关键：work 字段比 getWorksByCollection 列表视图**多很多字段**，包含译文/注释/赏析/创作背景/序言/作者简介/大家点评

策略：
- 用 work.objectId 作为文件名（避免与已有 xcz-*.md 冲突/重复）
- 每个 work 单独写到对应朝代目录
- work 里所有非空字段保留为 frontmatter
- 名句本身（quote）作为该 work 的"主题关联"附加字段
"""
import http.client
import json
import re
import socket
import ssl
import time
from pathlib import Path
from typing import List, Dict, Optional
from urllib.request import urlopen, Request

# 用户提供的固定 headers（来自浏览器 devtools）
LC_ID = "9pq709je4y36ubi10xphdpovula77enqrz27idozgry7x644"
LC_SIGN = "f30ef9bc6cd987a6a0c1f4e2caad8819,1787017142544"
USER_AGENT = "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/151.0.0.0 Safari/537.36"

API_URL = "https://avoscloud.com/1.1/call/getQuotes"


# 复用单连接（避免 macOS socket 池耗尽）
_KEEP_ALIVE_HOST = "avoscloud.com"
_KEEP_ALIVE_PORT = 443
_ctx = ssl.create_default_context()
_keep_alive_conn: Optional[http.client.HTTPSConnection] = None


def _get_conn() -> http.client.HTTPSConnection:
    global _keep_alive_conn
    if _keep_alive_conn is None or _keep_alive_conn.sock is None:
        _keep_alive_conn = http.client.HTTPSConnection(
            _KEEP_ALIVE_HOST, _KEEP_ALIVE_PORT,
            context=_ctx, timeout=60
        )
    return _keep_alive_conn


def fetch_page(page: int = 1, per_page: int = 50, timeout: int = 60, max_retries: int = 3) -> List[Dict]:
    """单页名句采集（复用 HTTPSConnection 避免 socket 耗尽）。"""
    import socket
    body = json.dumps({"page": page, "perPage": per_page})
    headers = {
        "User-Agent": USER_AGENT,
        "Accept": "*/*",
        "Content-Type": "application/json;charset=UTF-8",
        "Origin": "http://m.xichuangzhu.com",
        "Referer": "http://m.xichuangzhu.com/",
        "x-lc-id": LC_ID,
        "x-lc-prod": "1",
        "x-lc-sign": LC_SIGN,
        "x-lc-ua": "LeanCloud-JS-SDK/3.15.0 (Browser)",
    }
    last_err = None
    for attempt in range(max_retries):
        conn = _get_conn()
        try:
            conn.request("POST", "/1.1/call/getQuotes", body=body, headers=headers)
            resp = conn.getresponse()
            raw = resp.read().decode("utf-8", errors="replace")
            if resp.status != 200:
                raise ConnectionError(f"HTTP {resp.status}")
            return json.loads(raw, strict=False).get("result", [])
        except (http.client.IncompleteRead, socket.timeout, ConnectionError, OSError) as e:
            last_err = e
            # 重连
            global _keep_alive_conn
            try:
                if _keep_alive_conn:
                    _keep_alive_conn.close()
            except Exception:
                pass
            _keep_alive_conn = None
            if attempt < max_retries - 1:
                time.sleep(1.0 * (attempt + 1))
                continue
    print(f"  page {page} 失败 {max_retries} 次: {last_err}")
    return []


def fetch_all(per_page: int = 50, rate_limit: float = 0.2, max_pages: int = 300) -> List[Dict]:
    """翻页采集所有名句（实测约 213 页 = 10636 条）。"""
    all_quotes = []
    for page in range(1, max_pages + 1):
        quotes = fetch_page(page=page, per_page=per_page)
        if not quotes:
            break
        all_quotes.extend(quotes)
        if len(quotes) < per_page:
            break
        if page % 20 == 0:
            print(f"  进度：page {page}，累计 {len(all_quotes)} 条")
        time.sleep(rate_limit)
    return all_quotes


def clean(text: Optional[str]) -> str:
    """清理文本：normalize 换行，去前后空白。"""
    if not text:
        return ""
    return text.replace("\r\n", "\n").replace("\r", "\n").strip()


def poem_output_dir(work: Dict, vault: Path) -> Path:
    """按 work 体裁和朝代分发到 vault 对应目录。"""
    kind = work.get("kind", "shi")  # 'shi' / 'ci' / 'qu' / 'fu' / 'wen'
    if kind == "ci":
        return vault / "02 Resources" / "词" / "宋词"
    if kind == "qu":
        return vault / "02 Resources" / "曲"
    if kind == "fu":
        return vault / "02 Resources" / "赋"
    if kind == "wen":
        return vault / "02 Resources" / "文"

    dynasty = work.get("dynasty", "")
    if dynasty == "唐":
        folder = "唐诗"
    elif dynasty == "宋":
        folder = "宋诗"
    elif dynasty in ("元", "金", "金朝"):
        folder = "元诗"
    else:
        folder = "历代诗"
    return vault / "02 Resources" / "诗" / folder


def make_markdown(quote: Dict) -> Optional[str]:
    """生成 vault 用 markdown，包含所有 work 字段。

    返回 None 如果 work 字段缺失（数据异常）。
    """
    work = quote.get("work", {})
    if not work or not work.get("title"):
        return None

    title = work.get("title", "无名")
    author = work.get("authorName", "佚名")
    dynasty = work.get("dynasty", "未知")
    content = clean(work.get("content", ""))
    translation = clean(work.get("translation", ""))
    annotation = clean(work.get("annotation", ""))
    appreciation = clean(work.get("appreciation", ""))
    intro = clean(work.get("intro", ""))
    foreword = clean(work.get("foreword", ""))
    author_desc = clean(work.get("authorDesc", ""))
    master_comment = clean(work.get("masterComment", ""))

    # 名句本身
    quote_text = clean(quote.get("quote", ""))
    quote_author = quote.get("authorName", author)
    quote_dynasty = quote.get("dynasty", dynasty)

    # 朝代标准化
    DYNASTY_NORM = {
        "先秦": "先秦", "汉": "汉", "两汉": "汉", "魏晋": "魏晋",
        "南北朝": "南北朝", "隋": "隋", "唐": "唐", "五代": "五代",
        "五代十国": "五代", "宋": "宋", "金": "金", "金朝": "金",
        "元": "元", "明": "明", "清": "清", "周": "周", "东周": "周",
    }.get(dynasty, dynasty)

    # 体裁
    kind_cn_map = {"shi": "诗", "ci": "词", "qu": "曲", "fu": "赋", "wen": "文"}
    form = kind_cn_map.get(work.get("kind", "shi"), "诗")

    # ID：work.objectId 唯一
    work_object_id = work.get("objectId", "")
    work_id = work.get("workId", "")
    quote_object_id = quote.get("objectId", "")

    # 用 work.objectId 作文件 ID（与已有 xcz-{objectId} 命名一致）
    poem_id = f"xcz-{work_object_id}"

    # 来源信息
    sources_yaml = [
        "  - xcz.im (西窗烛) / getQuotes",
        "  - https://m.xichuangzhu.com",
        f"  - quote.objectId: {quote_object_id}",
        f"  - quoteId: {quote.get('quoteId', '')}",
    ]

    fm = [
        "---",
        f"type: {form}",
        f"id: {poem_id}",
        f"title: {title}",
        f'author: "[[{author}]]"',
        f"dynasty: {DYNASTY_NORM}",
        f"form: {form}",
        "themes: []",
        "imagery: []",
        "allusions: []",
        "tags: []",
        "status: 未读",
        "difficulty: 进阶",
        "created: 2026-08-17",
        "updated: 2026-08-17",
        "",
        "# --- xcz getQuotes 关联字段 ---",
        f"xcz_quote: \"{quote_text.replace(chr(10), ' ').replace(chr(34), chr(92)+chr(34))[:200]}\"",
        f"xcz_quote_object_id: \"{quote_object_id}\"",
        f"xcz_quote_id: {quote.get('quoteId', '')}",
        f"xcz_quote_views: {quote.get('viewsCount', 0)}",
        f"xcz_quote_likes: {quote.get('likesCount', 0)}",
        f"xcz_work_id: {work_id}",
        f"xcz_work_object_id: \"{work_object_id}\"",
        f"xcz_author_id: {work.get('authorId', '')}",
        f"xcz_kind: \"{work.get('kind', '')}\"",
        f"xcz_layout: \"{work.get('layout', '')}\"",
        f"xcz_has_ai: {work.get('hasAI', False)}",
        f"xcz_dynasty_tr: \"{work.get('dynastyTr', '')}\"",
        f"xcz_created_at: \"{work.get('createdAt', '')}\"",
        f"xcz_updated_at: \"{work.get('updatedAt', '')}\"",
        f"xcz_work_likes: {work.get('likesCount', 0)}",
        f"xcz_work_views: {work.get('viewsCount', 0)}",
        f"xcz_collections_count: {work.get('collectionsCount', 0)}",
        f"xcz_quotes_count: {work.get('quotesCount', 0)}",
        "",
        "sources:",
        *sources_yaml,
        "---",
    ]

    body = [f"# {title}", ""]
    body.append(f"**作者**：{author}  ")
    body.append(f"**朝代**：{dynasty}  ")
    body.append(f"**体裁**：{form}  ")
    body.append(f"**workId**：{work_id}  ")
    body.append(f"**objectId**：`{work_object_id}`  ")
    body.append("")

    # 名句高亮
    body.append("> [!quote] 名句（xcz 名句数据库）")
    body.append(f"> {quote_text}")
    body.append(f">  ")
    body.append(f"> ——{quote_author}（{quote_dynasty}）")
    body.append("")

    # 原文
    if content:
        body.append("## 原文")
        body.append("> " + content.replace("\n", "\n> "))
        body.append("")

    # 译文
    if translation:
        body.append("## 译文")
        body.append(translation)
        body.append("")

    # 注释
    if annotation:
        body.append("## 注释")
        body.append(annotation)
        body.append("")

    # 赏析
    if appreciation:
        body.append("## 赏析")
        body.append(appreciation)
        body.append("")

    # 创作背景（intro）
    if intro:
        body.append("## 创作背景")
        body.append(intro)
        body.append("")

    # 序
    if foreword:
        body.append("## 序")
        body.append(foreword)
        body.append("")

    # 作者简介
    if author_desc:
        body.append("## 作者简介")
        body.append(author_desc)
        body.append("")

    # 大家点评
    if master_comment:
        body.append("## 大家点评")
        body.append(master_comment)
        body.append("")

    # 数据来源
    body.append("---")
    body.append("## 数据来源")
    body.append("- 选自 **西窗烛** 名句数据库（getQuotes API）")
    body.append(f"- quote.objectId: `{quote_object_id}`")
    body.append(f"- quote.viewsCount: {quote.get('viewsCount', 0)}, likesCount: {quote.get('likesCount', 0)}")
    body.append(f"- 关联 work.objectId: `{work_object_id}`")
    body.append("")

    return "\n".join(fm) + "\n\n" + "\n".join(body)


def collect_all(vault: Path, per_page: int = 50, rate_limit: float = 0.2,
                max_pages: int = 300) -> Dict[str, int]:
    """采集所有名句到 vault（按 work.objectId 去重）。"""
    print(f"=== 采集 xcz 名句 (getQuotes) ===")
    print(f"  per_page={per_page}, rate_limit={rate_limit}, max_pages={max_pages}")

    quotes = fetch_all(per_page=per_page, rate_limit=rate_limit, max_pages=max_pages)
    print(f"\n  总获取 {len(quotes)} 条名句")

    written = 0
    skipped = 0
    by_kind = {}
    by_dynasty = {}
    seen_work_ids = set()

    for quote in quotes:
        work = quote.get("work", {})
        work_oid = work.get("objectId", "")
        if not work_oid:
            continue
        if work_oid in seen_work_ids:
            # 同一 work 多个 quote 只写一次（保留第一个名句）
            continue
        seen_work_ids.add(work_oid)

        out_dir = poem_output_dir(work, vault)
        out_dir.mkdir(parents=True, exist_ok=True)
        out_path = out_dir / f"xcz-{work_oid}.md"
        if out_path.exists():
            skipped += 1
            continue

        md = make_markdown(quote)
        if not md:
            continue
        out_path.write_text(md, encoding="utf-8")
        written += 1

        kind = work.get("kind", "shi")
        by_kind[kind] = by_kind.get(kind, 0) + 1
        dynasty = work.get("dynasty", "未知")
        by_dynasty[dynasty] = by_dynasty.get(dynasty, 0) + 1

    print(f"\n  → 新写入 {written} 个文件（去重后），跳过已存在 {skipped} 个")
    print(f"  按体裁: {by_kind}")
    print(f"  按朝代: {by_dynasty}")
    return {
        "total_quotes": len(quotes),
        "unique_works": len(seen_work_ids),
        "written": written,
        "skipped": skipped,
    }


if __name__ == "__main__":
    import argparse
    parser = argparse.ArgumentParser()
    parser.add_argument("--vault", required=True)
    parser.add_argument("--per-page", type=int, default=50)
    parser.add_argument("--rate-limit", type=float, default=0.2)
    parser.add_argument("--max-pages", type=int, default=300)
    parser.add_argument("--dry", action="store_true", help="只统计不写")
    args = parser.parse_args()
    vault = Path(args.vault)

    if args.dry:
        quotes = fetch_all(per_page=args.per_page, rate_limit=args.rate_limit, max_pages=args.max_pages)
        unique_works = {q.get("work", {}).get("objectId") for q in quotes if q.get("work", {}).get("objectId")}
        print(f"  总名句: {len(quotes)}")
        print(f"  关联去重 work: {len(unique_works)}")
    else:
        result = collect_all(vault, per_page=args.per_page, rate_limit=args.rate_limit, max_pages=args.max_pages)
        print(f"\n最终: {result}")
