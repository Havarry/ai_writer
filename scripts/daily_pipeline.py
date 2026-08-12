"""daily_pipeline.py — 古诗词冷知识图文每日生产 harness（一键脚本）

完整工作流：
  1. curator 选主题（基于 verified seeds + 60 天 dedup + 可选热点）
  2. 5 平台适配器并行生成（公众号/小红书/头条/知乎/抖音）
  3. 去 AI 味（黑名单正则 + M3 改写 + 失败降级）
  4. Kimi CLI 预审（失败仅跳过单次检查，无 M3 兜底）
  5. 13 张图生成（MiniMax image-01 base64 模式，按平台 aspect_ratio）
  6. SQLite 记录（articles.db, status=ready/review_failed/markdown_failed/partial）
  7. 写出 output/<date>/{5 个 .md} + images/{13 张}

用法：
  python scripts/daily_pipeline.py                  # 跑今天
  python scripts/daily_pipeline.py --date 2026-08-15  # 跑指定日期
  python scripts/daily_pipeline.py --platforms wechat,zhihu  # 只跑部分
  python scripts/daily_pipeline.py --no-images     # 跳过图片（快）
  python scripts/daily_pipeline.py --dry-run        # 用 fixture 不调 API
"""
import argparse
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


def parse_args():
    p = argparse.ArgumentParser(description="古诗词冷知识图文每日生产")
    p.add_argument("--date", default=None, help="日期 YYYY-MM-DD（默认今天）")
    p.add_argument("--platforms", default=None,
                   help="只跑指定平台，逗号分隔（wechat,xiaohongshu,toutiao,zhihu,douyin）")
    p.add_argument("--no-images", action="store_true", help="跳过图片生成")
    p.add_argument("--no-review", action="store_true", help="跳过 Kimi/M3 预审")
    p.add_argument("--dry-run", action="store_true", help="用 fixture 不调 API")
    p.add_argument("--seed-id", default=None, help="强制使用指定 seed_id（不 curator 选）")
    p.add_argument("--allow-repeat-seed", action="store_true",
                   help="允许 curator 选择最近 60 天内已用过的 seed（默认会排除）")
    p.add_argument("--with-audio", action="store_true",
                   help="给 xiaohongshu/douyin 生成 MP3 音频伴随（mmx speech synthesize）")
    p.add_argument("--use-image-cache", action="store_true",
                   help="启用 image 缓存 (env: MINIMAX_IMAGE_CACHE=1) — 相同 prompt+aspect 直接复用")
    return p.parse_args()


def main():
    args = parse_args()
    date_str = args.date or datetime.date.today().isoformat()
    print(f"=== 古诗词冷知识图文每日生产 ===")
    print(f"日期: {date_str}")
    print(f"参数: platforms={args.platforms or 'all'}, "
          f"no_images={args.no_images}, no_review={args.no_review}, "
          f"dry_run={args.dry_run}, seed_id={args.seed_id}, "
          f"with_audio={args.with_audio}, use_image_cache={args.use_image_cache}")
    print()

    from src.pipeline import run_pipeline

    platforms = args.platforms.split(",") if args.platforms else None

    result = run_pipeline(
        date_str=date_str,
        platforms=platforms,
        no_images=args.no_images,
        no_review=args.no_review,
        dry_run=args.dry_run,
        seed_id=args.seed_id,
        allow_repeat_seed=args.allow_repeat_seed,
        with_audio=args.with_audio,
        use_image_cache=args.use_image_cache,
    )

    print()
    print("--- summary ---")
    if "seed" in result:
        s = result["seed"]
        print(f"seed: {s['id']} - {s['poem_title']} ({s['poem_dynasty']}·{s['poem_author']})")
        print(f"cold_fact: {s['cold_fact_brief']}")
    print(f"platforms: {result.get('platforms', [])}")
    if "error" in result:
        print(f"ERROR: {result['error']}")
    if "warning" in result:
        print(f"WARNING: {result['warning']}")

    # 显示图片状态
    out_dir = PROJECT_ROOT / "output" / date_str
    if out_dir.exists():
        print()
        print("=== 输出文件 ===")
        for p in ["wechat", "xiaohongshu", "toutiao", "zhihu", "douyin"]:
            md = out_dir / f"{p}.md"
            if md.exists():
                size = md.stat().st_size
                print(f"  {md.name:20s}  {size:>6d} bytes")
        img_dir = out_dir / "images"
        if img_dir.exists():
            pngs = list(img_dir.glob("*.png"))
            real = sum(1 for p in pngs if p.stat().st_size > 1000)
            print(f"  images/  {len(pngs)} 张 ({real} 张真图)")


if __name__ == "__main__":
    main()
