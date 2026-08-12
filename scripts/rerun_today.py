"""runit.py — 一键重跑今日 pipeline（含 13 张图 + Kimi 预审）

直接 python scripts/rerun_today.py 即可，不需要 chmod。
"""
import datetime
import json
import os
import re
import subprocess
import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]
os.chdir(PROJECT_ROOT)
sys.path.insert(0, str(PROJECT_ROOT))

# 激活 venv（如果当前 Python 不在 venv 内）
def ensure_venv():
    venv_python = PROJECT_ROOT / ".venv" / "bin" / "python"
    if venv_python.exists() and Path(sys.executable).resolve() != venv_python.resolve():
        # 重启到 venv python
        print(f"Restarting in venv: {venv_python}")
        os.execv(str(venv_python), [str(venv_python), __file__, *sys.argv[1:]])

ensure_venv()

from src.knowledge_base.models import Seed, load_seeds
from src.knowledge_base.curator import Curator
from src.utils.config import data_dir, output_dir
from src.utils.incident_log import log_incident
from src.pipeline import run_pipeline
from src.reviewer.reviewer import Reviewer
from src.writer.platforms.base import PlatformContent


def main():
    date_str = datetime.date.today().isoformat()
    print(f"=== 重跑 pipeline for {date_str} ===\n")

    # 1. 清空
    out = PROJECT_ROOT / "output" / date_str
    if out.exists():
        subprocess.run(["rm", "-rf", str(out)], check=False)
    incidents = PROJECT_ROOT / "data" / "incidents.log"
    if incidents.exists():
        incidents.write_text("")
    review_path = PROJECT_ROOT / "data" / "review_reports" / f"{date_str}.json"
    if review_path.exists():
        review_path.unlink()

    # 2. 跑 pipeline（带阶段输出）
    print("[1/3] curator 选主题...", flush=True)
    seed = None
    try:
        from src.knowledge_base.curator import Curator
        from src.knowledge_base.models import load_seeds
        seeds = load_seeds(data_dir() / "seeds.json")
        recent = Curator.load_recent_used_ids(days=60)
        curator = Curator(seeds=seeds, recent_used_ids=recent)
        seed = curator.pick_seed()
        if seed:
            print(f"  -> {seed.id} - {seed.poem_title} ({seed.poem_dynasty}·{seed.poem_author})", flush=True)
        else:
            print("  -> 无可用主题！检查 data/seeds.json", flush=True)
            return
    except Exception as e:
        print(f"  -> curator 失败: {e}", flush=True)
        return

    print("[2/3] 跑 5 平台适配器 + Kimi 预审...", flush=True)
    result = run_pipeline(date_str=date_str)
    print()
    print("--- summary ---")
    if "seed" in result:
        s = result["seed"]
        print(f"seed: {s['id']} - {s['poem_title']} ({s['poem_dynasty']}·{s['poem_author']})")
    print(f"platforms: {result.get('platforms', [])}")
    if "error" in result:
        print(f"ERROR: {result['error']}")
        return

    # 3. 跑 Kimi 预审（5 平台）
    print()
    print("=== Kimi 预审 ===")
    seed_id = result["seed"]["id"]
    seed_dict = next(s for s in load_seeds(data_dir() / "seeds.json") if s.id == seed_id)
    out_dir = output_dir(date_str)
    contents = {}
    for p in ["wechat", "xiaohongshu", "toutiao", "zhihu", "douyin"]:
        md_path = out_dir / f"{p}.md"
        if not md_path.exists():
            continue
        text = md_path.read_text(encoding="utf-8")
        m = re.match(r"# (.+)", text)
        title = m.group(1) if m else p
        body = re.sub(r"^# .+\n\n!\[.*?\]\(.*?\)\n\n", "", text, count=1, flags=re.DOTALL)
        body = re.sub(r"\n+---\n+.*?$", "", body, flags=re.DOTALL).strip()
        contents[p] = PlatformContent(
            platform=p, title=title, body=body, tags=[],
            image_prompts=[], meta={"seed_id": seed_id, "tone": "学术"},
        )

    if contents:
        Reviewer().review(contents, seed_dict, date_str=date_str)
        print(f"Kimi 报告: data/review_reports/{date_str}.json")
        report = json.loads((PROJECT_ROOT / "data" / "review_reports" / f"{date_str}.json").read_text())
        for p, checks in report["platforms"].items():
            sens = checks["sensitivity"]
            ai = checks["ai_flavor"]
            fmt = checks["format_check"]
            fc = checks["fact_check"]
            def fmt_one(c):
                if c.get("reason"):
                    return f"reason={c['reason'][:50]}"
                return f"pass={c.get('pass')} issues={len(c.get('issues',[]))} score={c.get('score','-')}"
            print(f"  {p}:")
            print(f"    sensitivity: {fmt_one(sens)}")
            print(f"    ai_flavor:    {fmt_one(ai)}")
            print(f"    fact_check:   {fmt_one(fc)}")
            print(f"    format_check: {fmt_one(fmt)}")

    # 4. 总结
    print()
    print("=== Final state ===")
    if out.exists():
        md_files = sorted(out.glob("*.md"))
        print(f"markdown: {[f.name for f in md_files]}")
        img_dir = out / "images"
        if img_dir.exists():
            pngs = sorted(img_dir.glob("*.png"))
            print(f"images: {len(pngs)} 张, {sum(1 for p in pngs if p.stat().st_size > 1000)} 张非占位")
    if incidents.exists():
        print(f"incidents: {sum(1 for _ in incidents.open())} 条")


if __name__ == "__main__":
    main()
