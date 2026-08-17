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
# Scan
# ---------------------------------------------------------------------------

_AUTHOR_RE = re.compile(r'author:\s*"\[\[(?P<name>[^\]]+)\]\]"')
_AUTHOR_RE_BARE = re.compile(r"author:\s*(?P<name>\S+)")
_MOC_BASENAME_RE = re.compile(r"^_MOC\b")


def scan_poets(vault_root: Path) -> Dict[str, int]:
    """Scan all poem markdown files under 02 Resources/诗 for author counts.

    Returns: {author_name: count}
    Skips files whose basename starts with '_MOC' (the MOC index pages).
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
            name = m.group("name").strip().strip('"').strip("'")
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

    # Poet homepages under 02 Resources/诗人/历代/  (unknown dynasty bucket)
    poets_root = vault_root / "02 Resources" / "诗人" / "历代"
    poets_root.mkdir(parents=True, exist_ok=True)

    n = 0
    for name, count in sorted(poets.items()):
        poet_file = poets_root / f"{name}.md"
        poet_file.write_text(make_poet_page(name, count), encoding="utf-8")
        if verbose:
            print(f"  -> 诗人主页：{name}（{count} 首）")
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