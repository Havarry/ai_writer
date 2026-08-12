"""render_xiaohongshu.py — 只渲染小红书（之前失败的）
不重跑其他平台，不换 seed，pipeline 强制选凉州词。
"""
import datetime
import os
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
from src.utils.incident_log import log_incident
from src.writer.platforms.xiaohongshu import XiaohongshuAdapter


def main():
    date_str = datetime.date.today().isoformat()
    print(f"=== 只渲染小红书 for {date_str} ===\n")

    # 找凉州词 seed
    seeds = load_seeds(data_dir() / "seeds.json")
    seed = next((s for s in seeds if s.id == "poem_lps_horse"), None)
    if not seed:
        print("凉州词 seed 不存在")
        return

    print(f"seed: {seed.poem_title} ({seed.poem_dynasty}·{seed.poem_author})")

    out_dir = output_dir(date_str)
    try:
        adapter = XiaohongshuAdapter()
        content = adapter.render(seed, tone=adapter.default_tone, today_hot="")
        md = adapter.to_markdown(content)
        (out_dir / "xiaohongshu.md").write_text(md, encoding="utf-8")
        print(f"\nOK: {len(content.body)} chars body, saved to output/{date_str}/xiaohongshu.md")
    except Exception as e:
        log_incident("platform_xiaohongshu", repr(e), final_state="failed")
        print(f"\nFAILED: {e!r}")


if __name__ == "__main__":
    main()
