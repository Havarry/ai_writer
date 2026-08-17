"""Build MOC (Map of Content) index pages and poet homepages for PoetryVault.

After import_poetry.py has populated the vault with markdown notes, this script:
- scans 02 Resources/诗 for unique authors + counts
- writes a top-level MOC at 02 Resources/_MOC 诗词总览.md
- writes per-poet homepage under 02 Resources/诗人/<dynasty>/<name>.md
"""
from __future__ import annotations

import argparse
import re
import sys
from collections import defaultdict
from pathlib import Path
from typing import Dict


# ---------------------------------------------------------------------------
# Poet dynasty lookup
# ---------------------------------------------------------------------------

# Hardcoded mapping for the most-recognized 唐/宋 poets.
# Unknown authors fall through to 历代/ bucket.
POET_DYNASTY: Dict[str, str] = {
    # 唐代
    "李白": "唐", "杜甫": "唐", "王维": "唐", "孟浩然": "唐", "王昌龄": "唐", "高适": "唐", "岑参": "唐",
    "李贺": "唐", "杜牧": "唐", "李商隐": "唐", "韩愈": "唐", "柳宗元": "唐",
    "白居易": "唐", "元稹": "唐", "刘禹锡": "唐", "贺知章": "唐", "王勃": "唐",
    "骆宾王": "唐", "杨炯": "唐", "卢照邻": "唐", "温庭筠": "唐", "韦应物": "唐",
    "孟郊": "唐", "贾岛": "唐", "王之涣": "唐", "陈子昂": "唐", "张九龄": "唐",
    "张若虚": "唐", "崔颢": "唐", "王翰": "唐", "王湾": "唐", "祖咏": "唐",
    "崔涂": "唐", "崔护": "唐", "王建": "唐", "张继": "唐", "张祜": "唐",
    "杜荀鹤": "唐", "皮日休": "唐", "聂夷中": "唐", "于谦": "唐", "虞世南": "唐",
    "李峤": "唐", "宋之问": "唐", "沈佺期": "唐", "陈子昂": "唐", "张说": "唐",
    "苏颋": "唐", "韦元旦": "唐", "沈如筠": "唐", "刘长卿": "唐", "钱起": "唐",
    "郎士元": "唐", "李端": "唐", "司空曙": "唐", "卢纶": "唐", "李益": "唐",
    "韩翃": "唐", "刘方平": "唐", "柳中庸": "唐", "顾况": "唐", "戴叔伦": "唐",
    "韦庄": "唐", "司空图": "唐", "高骈": "唐", "许浑": "唐", "曹松": "唐",
    # 宋代
    "苏轼": "宋", "辛弃疾": "宋", "李清照": "宋", "陆游": "宋", "欧阳修": "宋",
    "王安石": "宋", "曾巩": "宋", "苏洵": "宋", "苏辙": "宋", "黄庭坚": "宋",
    "米芾": "宋", "蔡襄": "宋", "范仲淹": "宋", "柳永": "宋", "周邦彦": "宋",
    "秦观": "宋", "晏殊": "宋", "晏几道": "宋", "岳飞": "宋", "文天祥": "宋",
    "朱熹": "宋", "杨万里": "宋", "范成大": "宋", "姜夔": "宋", "吴文英": "宋",
    "张炎": "宋", "史达祖": "宋", "刘克庄": "宋", "贺铸": "宋", "刘辰翁": "宋",
    "张先": "宋", "欧阳修": "宋", "晏殊": "宋", "宋祁": "宋", "宋庠": "宋",
    "梅尧臣": "宋", "苏舜钦": "宋", "韩维": "宋", "沈括": "宋", "蔡确": "宋",
    "陈师道": "宋", "陈与义": "宋", "李纲": "宋", "张元干": "宋", "叶梦得": "宋",
    "陈亮": "宋", "刘过": "宋", "张孝祥": "宋", "陈人杰": "宋", "文及翁": "宋",
    "刘克庄": "宋", "吴潜": "宋", "李曾伯": "宋", "徐元杰": "宋", "牟子才": "宋",
    "家铉翁": "宋", "汪元量": "宋", "蒋捷": "宋", "王沂孙": "宋", "周密": "宋",
    "仇远": "宋", "张翥": "宋", "黄公绍": "宋", "赵秉文": "宋", "王若虚": "宋",
    "元好问": "宋", "段成己": "宋", "段克己": "宋",
}


def get_dynasty(name: str) -> str:
    """Return poet's dynasty bucket ('唐'/'宋') or '历代' for unknown authors."""
    if name in POET_DYNASTY:
        return POET_DYNASTY[name]
    return "历代"


# ---------------------------------------------------------------------------
# Scan
# ---------------------------------------------------------------------------

_AUTHOR_RE = re.compile(r'author:\s*"\[\[(?P<name>[^\]]+)\]\]"')
_AUTHOR_RE_BARE = re.compile(r"author:\s*(?P<name>\S+)")
_MOC_BASENAME_RE = re.compile(r"^_MOC\b")
_BRACKET_RE = re.compile(r"[\[\]]")


def scan_poets(vault_root: Path) -> Dict[str, int]:
    """Scan all poem markdown files under 02 Resources/诗 for author counts.

    Returns: {author_name: count}
    Skips files whose basename starts with '_MOC' (the MOC index pages).
    Author names are stripped of all `[` `]` chars after extraction, so:
    - "[[李白]]" → "李白"
    - "[[李[白]]]" → "李白"  (malformed frontmatter no longer produces dirty filenames)
    - "[[李白]]" with stray chars → "李白"
    """
    poetry_root = vault_root / "02 Resources" / "诗"
    if not poetry_root.exists():
        return {}

    poets: Dict[str, int] = defaultdict(int)

    for md_file in poetry_root.rglob("*.md"):
        if _MOC_BASENAME_RE.match(md_file.name):
            continue
        try:
            content = md_file.read_text(encoding="utf-8")
        except (UnicodeDecodeError, OSError):
            continue

        # Extract first author from frontmatter (delimited by ---)
        m = _AUTHOR_RE.search(content)
        if not m:
            m = _AUTHOR_RE_BARE.search(content)
        if m:
            # Strip any stray brackets — both from fallback (which keeps [[]])
            # and from malformed frontmatter with embedded [] in the name.
            name = _BRACKET_RE.sub("", m.group("name").strip().strip('"').strip("'"))
            if name:
                poets[name] += 1

    return dict(poets)


# ---------------------------------------------------------------------------
# Poet homepage
# ---------------------------------------------------------------------------

def make_poet_page(name: str, count: int = 0) -> str:
    """Generate a poet homepage with Dataview index block."""
    return f"""---
type: 诗人
id: poet-{name}
title: {name}
dynasty: <待补>
birth_death: "<待补>"
forms: [诗]
style_tags: []
related_poets: []
tags: [诗人]
status: 精读
poem_count: {count}
created: 2026-08-17
updated: 2026-08-17
sources: []
---

# {name}

## 生平
<待人工补>

## 创作分期
<待人工补>

## 作品索引（Dataview 自动）

```dataview
TABLE id, form, themes
FROM "02 Resources/诗"
WHERE author = "[[{name}]]"
SORT file.mtime DESC
```

## 研究专题
- <待人工补>
"""


# ---------------------------------------------------------------------------
# Top MOC
# ---------------------------------------------------------------------------

def make_top_moc() -> str:
    """Generate the top-level MOC overview linking all six knowledge axes."""
    return """---
type: MOC
id: moc-poetry-overview
title: 诗词总览
level: 顶层
scope: 全部
created: 2026-08-17
updated: 2026-08-17
tags: [MOC]
---

# 诗词总览

## 六轴入口

- [[02 Resources/诗/_MOC 诗|诗]]
- [[02 Resources/词/_MOC 词|词]]
- [[02 Resources/诗人/_MOC 诗人索引|诗人]]
- [[02 Resources/主题/_MOC 主题索引|主题]]
- [[02 Resources/意象/_MOC 意象库|意象]]
- [[02 Resources/典故/_MOC 典故库|典故]]

## 当前精读（个人进度）

```dataview
LIST
FROM "02 Resources"
WHERE status = "精读"
LIMIT 10
```

## 按朝代统计

```dataview
TABLE WITHOUT ID
  dynasty AS "朝代",
  length(rows) AS "作品数"
FROM "02 Resources"
WHERE type = "诗"
GROUP BY dynasty
SORT length(rows) DESC
```
"""


# ---------------------------------------------------------------------------
# Build orchestrator
# ---------------------------------------------------------------------------

def build_all_mocs(vault_root: Path, verbose: bool = True) -> int:
    """Scan vault, write top MOC + per-poet homepages.

    Poet pages are bucketed by dynasty: 02 Resources/诗人/唐代/ or 宋代/ or 历代/.
    Returns number of poet pages written.
    """
    poets = scan_poets(vault_root)
    if verbose:
        print(f"扫描到 {len(poets)} 位诗人")

    # Top MOC at 02 Resources/
    top_moc_path = vault_root / "02 Resources" / "_MOC 诗词总览.md"
    top_moc_path.parent.mkdir(parents=True, exist_ok=True)
    top_moc_path.write_text(make_top_moc(), encoding="utf-8")
    if verbose:
        print(f"  -> 顶层 MOC：{top_moc_path}")

    # Bucket poets by dynasty for directory layout
    poets_parent = vault_root / "02 Resources" / "诗人"
    poets_parent.mkdir(parents=True, exist_ok=True)

    # Group: {dynasty: [(name, count), ...]}
    by_dynasty: Dict[str, list] = defaultdict(list)
    for name, count in poets.items():
        dynasty = get_dynasty(name)
        by_dynasty[dynasty].append((name, count))

    n = 0
    for dynasty, members in sorted(by_dynasty.items()):
        # 历代 is already a complete word; 唐/宋 get the 代 suffix
        dir_name = "历代" if dynasty == "历代" else f"{dynasty}代"
        dynasty_dir = poets_parent / dir_name
        dynasty_dir.mkdir(parents=True, exist_ok=True)
        for name, count in sorted(members):
            poet_file = dynasty_dir / f"{name}.md"
            poet_file.write_text(make_poet_page(name, count), encoding="utf-8")
            if verbose:
                print(f"  -> [{dir_name}] {name}（{count} 首）")
            n += 1

    return n


# ---------------------------------------------------------------------------
# CLI
# ---------------------------------------------------------------------------

def main() -> int:
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--vault", required=True, help="Obsidian vault root dir")
    p.add_argument("--dry-run", action="store_true")
    args = p.parse_args()

    vault = Path(args.vault).expanduser()
    if not vault.is_dir():
        print(f"[ERROR] vault not a dir: {vault}", file=sys.stderr)
        return 1

    if args.dry_run:
        poets = scan_poets(vault)
        print(f"[dry-run] would build MOC + {len(poets)} poet pages")
        return 0

    n = build_all_mocs(vault)
    print(f"\nDone. Top MOC + {n} poet pages written.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())