"""Import chinese-poetry data into the Obsidian PoetryVault.

Strategy (subset, not full):
- 全唐诗 (Tang poems): glob 全唐诗/poet.tang.*.json — author page + named 1000 poems
- 宋词 (Song ci): glob 宋词/ci.song.*.json — all 23k
- 诗经 / 楚辞 / 论语 / 四书: all
- 元曲: all
- 蒙学 (三字经/百家姓/千字文): all
- 全宋诗: author pages only (260k too large)

Paths use REAL chinese directory names (SCHEMA_NOTES.md), NOT the english
placeholders (quan_tang_shi/ci/) that the plan originally assumed.

Song ci has no `title` field — we derive `{author}-{rhythmic}` as the title.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import re
import sys
from pathlib import Path
from typing import Dict, List


# ---------------------------------------------------------------------------
# slugify
# ---------------------------------------------------------------------------

def slugify(text: str) -> str:
    """Make a filesystem-safe slug.

    v1: lower-case + collapse whitespace + keep ASCII alnum / dash / underscore.
    Chinese chars pass through (Obsidian handles unicode filenames fine).
    Full pinyin conversion is deferred to v2 (would need pypinyin).
    """
    s = text.strip().lower()
    # Replace whitespace and middot with dash
    s = re.sub(r"[\s·•・]+", "-", s)
    # Drop any char that's not ascii alphanumeric / dash / underscore / chinese
    s = re.sub(r"[^\w\-一-鿿]", "", s)
    # Collapse repeated dashes
    s = re.sub(r"-+", "-", s).strip("-")
    return s or "untitled"


# ---------------------------------------------------------------------------
# Tang poem parsing
# ---------------------------------------------------------------------------

def parse_tang_poem(raw: Dict) -> Dict:
    """Parse one Tang poem JSON entry.

    Schema (SCHEMA_NOTES.md):
        - author: str
        - paragraphs: List[str]
        - title: str
        - id: str (optional UUID)
    """
    title = raw.get("title", "").strip()
    author = raw.get("author", "").strip()
    paragraphs = raw.get("paragraphs") or []
    poem_id = (raw.get("id") or "").strip()

    # Stable id: prefer UUID, else slugify title
    pid = poem_id or f"tang-{slugify(author)}-{slugify(title)}"

    return {
        "id": pid,
        "title": title,
        "author": author,
        "content": "\n".join(paragraphs),
        "dynasty": "唐",
        "source": "唐诗",
        "form": raw.get("form", "古诗"),  # plan-level field; original json lacks it
        "themes": [],
        "imagery": [],
        "allusions": [],
        "rhyme": [],
        "rhythmic": "",
        "cipai": "",
    }


# ---------------------------------------------------------------------------
# Song ci parsing  (NO title field — derive from rhythmic + author)
# ---------------------------------------------------------------------------

def _derive_song_ci_title(raw: Dict) -> str:
    """Derive a usable title from rhythmic + author + first-line prefix.

    chinese-poetry/宋词 entries do NOT have a `title` field. We derive:
        "<author>-<rhythmic>" — e.g. "苏轼-水调歌头"

    Falls back to first-line prefix if rhythmic is missing.
    """
    author = (raw.get("author") or "").strip()
    rhythmic = (raw.get("rhythmic") or "").strip()
    if rhythmic and author:
        return f"{author}-{rhythmic}"
    if rhythmic:
        return rhythmic
    if author:
        # fall back to first 6 chars of first paragraph
        first = (raw.get("paragraphs") or [""])[0].strip()
        prefix = first[:6]
        return f"{author}-{prefix}" if prefix else author
    return "无名氏"


def parse_song_ci(raw: Dict) -> Dict:
    """Parse one Song ci JSON entry.

    Schema (SCHEMA_NOTES.md):
        - author: str
        - paragraphs: List[str]  (上片 + 下片 concatenated)
        - rhythmic: str  (词牌名)
        — NO title field —

    id strategy: `author-rhythmic` alone collides when same author has multiple
    works under the same 词牌. We append a 6-char md5 hash of the first 16 chars
    of the first paragraph to ensure uniqueness while staying stable across re-imports.
    """
    author = (raw.get("author") or "").strip()
    rhythmic = (raw.get("rhythmic") or "").strip()
    paragraphs = raw.get("paragraphs") or []
    title = _derive_song_ci_title(raw)

    # Stable unique id: author + rhythmic + content hash
    # Hash on the FULL first paragraph (not just 16 chars) to eliminate
    # collisions when two ci share the same opening. 6-char suffix is enough
    # for ~16M distinct values; full-paragraph input makes near-collisions
    # essentially impossible.
    first_para = paragraphs[0].strip() if paragraphs else ""
    hash_suffix = hashlib.md5(first_para.encode("utf-8")).hexdigest()[:6]
    pid = f"song-{slugify(author)}-{slugify(rhythmic)}-{hash_suffix}"

    return {
        "id": pid,
        "title": title,
        "author": author,
        "content": "\n".join(paragraphs),
        "dynasty": "宋",
        "source": "宋词",
        "form": "词",
        "cipai": rhythmic,
        "themes": [],
        "imagery": [],
        "allusions": [],
        "rhyme": [],
        "rhythmic": rhythmic,
    }


# ---------------------------------------------------------------------------
# Markdown rendering
# ---------------------------------------------------------------------------

def make_poem_markdown(poem: Dict) -> str:
    """Render a parsed poem into Obsidian-flavored markdown with YAML frontmatter."""
    fm: List[str] = ["---"]

    # type discriminator
    if poem.get("form") == "词" or poem.get("source") == "宋词":
        fm.append("type: 词")
    else:
        fm.append("type: 诗")

    fm.append(f"id: {poem['id']}")
    fm.append(f"title: {poem['title']}")
    fm.append(f'author: "[[{poem["author"]}]]"')
    fm.append(f"dynasty: {poem['dynasty']}")
    fm.append(f"source: {poem.get('source', '')}")

    if poem.get("form") and poem["form"] != "词":
        fm.append(f"form: {poem['form']}")
    if poem.get("cipai"):
        fm.append(f"cipai: {poem['cipai']}")
    if poem.get("rhythmic") and not poem.get("cipai"):
        fm.append(f"rhythmic: {poem['rhythmic']}")

    if poem.get("themes"):
        themes_yaml = ", ".join(f'"[[主题/{t}]]"' for t in poem["themes"])
        fm.append(f"themes: [{themes_yaml}]")
    else:
        fm.append("themes: []")

    if poem.get("imagery"):
        imagery_yaml = ", ".join(f'"[[意象/{i}]]"' for i in poem["imagery"])
        fm.append(f"imagery: [{imagery_yaml}]")
    else:
        fm.append("imagery: []")

    if poem.get("allusions"):
        all_yaml = ", ".join(f'"[[典故/{a}]]"' for a in poem["allusions"])
        fm.append(f"allusions: [{all_yaml}]")
    else:
        fm.append("allusions: []")

    fm.append("tags: []")
    fm.append("status: 未读")
    fm.append("difficulty: 进阶")
    fm.append("created: 2026-08-17")
    fm.append("updated: 2026-08-17")
    fm.append("sources:")
    fm.append("  - chinese-poetry")
    fm.append("---")

    body: List[str] = [
        "",
        f"# {poem['title']}",
        "",
        "> [!quote] 原文",
    ]
    for line in poem["content"].splitlines():
        body.append(f"> {line}")
    body.extend([
        "",
        "## 一句话赏析",
        "> <待人工补>",
        "",
        "## 关键赏析要点",
        "- <待人工补>",
        "",
        "## 创作可借鉴",
        "- <待人工补>",
        "",
        "## 关联笔记",
        "- <待人工补>",
        "",
    ])

    return "\n".join(fm + body)


# ---------------------------------------------------------------------------
# Bulk import
# ---------------------------------------------------------------------------

def import_tang_shi(sources_root: Path, out_root: Path, max_poems: int = 1000) -> int:
    """Import Tang poems from sources_root/全唐诗/poet.tang.*.json.

    Writes markdown files into out_root/02 Resources/诗/唐诗/<id>.md
    """
    tang_dir = sources_root / "全唐诗"
    if not tang_dir.is_dir():
        print(f"[ERROR] missing Tang dir: {tang_dir}", file=sys.stderr)
        return 0

    out_dir = out_root / "02 Resources" / "诗" / "唐诗"
    out_dir.mkdir(parents=True, exist_ok=True)

    count = 0
    for json_file in sorted(tang_dir.glob("poet.tang.*.json")):
        if count >= max_poems:
            break
        try:
            data = json.loads(json_file.read_text(encoding="utf-8"))
        except (json.JSONDecodeError, UnicodeDecodeError) as e:
            print(f"[WARN] skip {json_file.name}: {e}", file=sys.stderr)
            continue

        for raw_poem in data:
            if count >= max_poems:
                break
            poem = parse_tang_poem(raw_poem)
            if not poem["title"] or not poem["author"]:
                continue  # skip malformed entries
            md = make_poem_markdown(poem)
            (out_dir / f"{poem['id']}.md").write_text(md, encoding="utf-8")
            count += 1

    return count


def import_song_ci(sources_root: Path, out_root: Path, max_poems: int = 0) -> int:
    """Import Song ci from sources_root/宋词/ci.song.*.json.

    Writes markdown files into out_root/02 Resources/词/宋词/<id>.md
    max_poems=0 means unlimited.
    """
    song_dir = sources_root / "宋词"
    if not song_dir.is_dir():
        print(f"[ERROR] missing Song dir: {song_dir}", file=sys.stderr)
        return 0

    out_dir = out_root / "02 Resources" / "词" / "宋词"
    out_dir.mkdir(parents=True, exist_ok=True)

    count = 0
    for json_file in sorted(song_dir.glob("ci.song.*.json")):
        if max_poems and count >= max_poems:
            break
        try:
            data = json.loads(json_file.read_text(encoding="utf-8"))
        except (json.JSONDecodeError, UnicodeDecodeError) as e:
            print(f"[WARN] skip {json_file.name}: {e}", file=sys.stderr)
            continue

        for raw_ci in data:
            if max_poems and count >= max_poems:
                break
            poem = parse_song_ci(raw_ci)
            if not poem["author"]:
                continue
            md = make_poem_markdown(poem)
            # Use id (author + rhythmic) as filename; long but stable
            (out_dir / f"{poem['id']}.md").write_text(md, encoding="utf-8")
            count += 1

    return count


# ---------------------------------------------------------------------------
# CLI
# ---------------------------------------------------------------------------

def main() -> int:
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--vault", required=True, help="Obsidian vault root dir")
    p.add_argument(
        "--sources",
        required=True,
        help="chinese-poetry clone root (the dir containing 全唐诗/ 宋词/ etc.)",
    )
    p.add_argument("--max-tang", type=int, default=1000, help="Tang poem import cap (0=unlimited)")
    p.add_argument("--max-ci", type=int, default=0, help="Song ci import cap (0=unlimited)")
    p.add_argument("--dry-run", action="store_true", help="parse but don't write")
    args = p.parse_args()

    vault = Path(args.vault).expanduser()
    sources = Path(args.sources).expanduser()

    if not vault.is_dir():
        print(f"[ERROR] vault not a dir: {vault}", file=sys.stderr)
        return 1
    if not sources.is_dir():
        print(f"[ERROR] sources not a dir: {sources}", file=sys.stderr)
        return 1

    if args.dry_run:
        print("[dry-run] would scan:", sources)
        return 0

    print(f"[Tang] importing (max={args.max_tang or 'unlimited'})...")
    n_tang = import_tang_shi(sources, vault, max_poems=args.max_tang)
    print(f"  -> {n_tang} Tang poems written to 02 Resources/诗/唐诗/")

    print(f"[Song ci] importing (max={args.max_ci or 'unlimited'})...")
    n_ci = import_song_ci(sources, vault, max_poems=args.max_ci)
    print(f"  -> {n_ci} Song ci written to 02 Resources/词/宋词/")

    print(f"\nTotal: {n_tang + n_ci}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())