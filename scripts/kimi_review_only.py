"""kimi_review_only.py — 只跑 Kimi 预审（不重跑 pipeline）

用于：已经跑过 pipeline、有 markdown、想用 Kimi 复审。
用法：python scripts/kimi_review_only.py
"""
import datetime
import json
import os
import re
import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]
os.chdir(PROJECT_ROOT)
sys.path.insert(0, str(PROJECT_ROOT))

# 激活 venv
venv_python = PROJECT_ROOT / ".venv" / "bin" / "python"
if venv_python.exists() and Path(sys.executable).resolve() != venv_python.resolve():
    os.execv(str(venv_python), [str(venv_python), __file__])

from src.knowledge_base.models import Seed, load_seeds
from src.utils.config import data_dir, output_dir
from src.reviewer.reviewer import Reviewer
from src.writer.platforms.base import PlatformContent


def main():
    date_str = datetime.date.today().isoformat()
    print(f"=== Kimi 预审 for {date_str} ===\n")

    # 读 5 平台 markdown
    out_dir = output_dir(date_str)
    seeds = load_seeds(data_dir() / "seeds.json")
    contents = {}
    inferred_seed_id = None
    for p in ["wechat", "xiaohongshu", "toutiao", "zhihu", "douyin"]:
        md_path = out_dir / f"{p}.md"
        if not md_path.exists():
            print(f"  {p}: skip (no md)")
            continue
        text = md_path.read_text(encoding="utf-8")
        # 提取 title
        m = re.match(r"# (.+)", text)
        title = m.group(1) if m else p
        # 提取 body（去掉前导 title+image，去掉末尾的 ⚠️ 配图生成报告）
        body = re.sub(r"^# .+\n\n!\[.*?\]\(.*?\)\n\n", "", text, count=1, flags=re.DOTALL)
        body = re.sub(r"\n+---\n+\*\*字数\*\*.*$", "", body, flags=re.DOTALL)
        body = re.sub(r"\n+---\n+## ⚠️ 配图生成报告.*$", "", body, flags=re.DOTALL)
        body = body.strip()
        # 从 title 推断 seed（弱推断：跟 seeds.json title 匹配）
        if inferred_seed_id is None:
            for s in seeds:
                if s.poem_title in title:
                    inferred_seed_id = s.id
                    break
        contents[p] = PlatformContent(
            platform=p, title=title, body=body, tags=[],
            image_prompts=[], meta={"seed_id": "inferred", "tone": "学术"},
        )
        print(f"  {p}: read ({len(body)} chars body)")

    if not contents:
        print("No markdown found, aborting.")
        return

    if inferred_seed_id is None:
        # 退化：用第一个 verified seed
        for s in seeds:
            if getattr(s, "verified", False):
                inferred_seed_id = s.id
                break
        if inferred_seed_id is None:
            inferred_seed_id = seeds[0].id

    print(f"\n推断 seed: {inferred_seed_id}")
    seed_dict = next(s for s in seeds if s.id == inferred_seed_id)
    print(f"  -> {seed_dict.poem_title} ({seed_dict.poem_dynasty}·{seed_dict.poem_author})\n")

    # Kimi 预审
    Reviewer().review(contents, seed_dict, date_str=date_str)
    print(f"Kimi 报告: data/review_reports/{date_str}.json\n")

    # 打印结果
    report = json.loads((PROJECT_ROOT / "data" / "review_reports" / f"{date_str}.json").read_text())
    for p, checks in report["platforms"].items():
        def fmt_one(c):
            if c.get("reason"):
                return f"reason={c['reason'][:60]}"
            n = len(c.get("issues", []))
            return f"pass={c.get('pass')} issues={n} score={c.get('score', '-')}"
        print(f"  {p}:")
        print(f"    sensitivity: {fmt_one(checks['sensitivity'])}")
        print(f"    ai_flavor:    {fmt_one(checks['ai_flavor'])}")
        print(f"    fact_check:   {fmt_one(checks['fact_check'])}")
        print(f"    format_check: {fmt_one(checks['format_check'])}")


if __name__ == "__main__":
    main()
