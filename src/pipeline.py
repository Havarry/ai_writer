"""主 pipeline：串联所有模块跑一次生成。

设计原则：每个阶段都有 try/except 包裹，失败 log_incident 后降级或返回
错误 dict 而不是抛出。pipeline 整体失败也不能让 scheduler 整个挂掉。
"""
import datetime
import json
import os
import sqlite3
from pathlib import Path
from typing import Dict, List, Optional

from src.image_gen.generator import ImageGenerator
from src.knowledge_base.curator import Curator
from src.knowledge_base.harvester import SeedHarvester
from src.knowledge_base.models import Seed, load_seeds, save_seeds
from src.knowledge_base.sampler import SeedSampler
from src.reviewer.reviewer import Reviewer
from src.utils.config import data_dir, output_dir
from src.utils.incident_log import log_incident
from src.writer.de_ai_polish import polish_all_batched
from src.writer.platforms.base import PlatformContent
from src.writer.platforms.toutiao import ToutiaoAdapter
from src.writer.platforms.wechat import WechatAdapter

ADAPTERS = {
    "wechat": WechatAdapter,
    "toutiao": ToutiaoAdapter,
}


def _vision_judge_match(prompt: str, description: str) -> bool:
    """Use M3 to judge whether image description matches prompt.

    Returns True on match, False on mismatch. On any error returns True
    (default to match — never block pipeline on judge failures).
    """
    if not description:
        return True
    try:
        from src.minimax_client import MinimaxClient
        client = MinimaxClient()
        resp = client.complete(
            system="你是图像内容审核员，严格判断 vision 描述是否与 prompt 匹配。",
            user=(
                f"image prompt: {prompt}\n"
                f"vision description: {description}\n\n"
                "Reply with exactly 'yes' or 'no'."
            ),
            max_tokens=10,
            temperature=0.1,
        )
        text = resp.text.strip().lower()
        if text.startswith("no"):
            return False
        return True
    except Exception:
        return True


def quota_preflight(threshold_pct: int = None) -> tuple:
    """Run mmx quota before pipeline; warn if remaining below threshold.

    Returns (ok, remaining_pct). On any error returns (True, 100) — never blocks.
    """
    from src.minimax_cli.runner import _default_runner, classify_proc
    if threshold_pct is None:
        try:
            threshold_pct = int(os.environ.get("MINIMAX_QUOTA_THRESHOLD_PCT", "20"))
        except ValueError:
            threshold_pct = 20
    try:
        cmd = ["mmx", "quota"]
        proc = _default_runner(cmd, timeout=30)
        classify_proc(proc, cmd=cmd)
        raw = proc.stdout or ""
        # Try JSON first (modern mmx CLI), then regex (legacy text panel)
        data = {}
        try:
            data = json.loads(raw)
        except (ValueError, TypeError):
            from src.minimax_cli.quota import parse_quota
            data = parse_quota(raw)
        pct = data.get("generic_remaining_pct", 100)
        ok = pct >= threshold_pct
        if not ok:
            log_incident(
                "quota_preflight",
                f"quota remaining {pct}% below threshold {threshold_pct}%",
                final_state="warning",
            )
        return (ok, pct)
    except Exception:
        return (True, 100)


def _init_db() -> None:
    db_path = data_dir() / "articles.db"
    with sqlite3.connect(str(db_path)) as conn:
        conn.execute("""
            CREATE TABLE IF NOT EXISTS articles (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                date TEXT, seed_id TEXT, platform TEXT,
                title TEXT, body TEXT, tags TEXT, status TEXT
            )
        """)
        conn.execute("""
            CREATE INDEX IF NOT EXISTS idx_articles_date ON articles(date)
        """)
        conn.commit()


def _ensure_seeds(min_count: int = 10) -> List[Seed]:
    """保证知识库里有足够的 verified seeds。任何异常都返回已有列表（不抛）。"""
    seeds_path = data_dir() / "seeds.json"
    try:
        seeds = load_seeds(seeds_path)
    except Exception as e:
        log_incident("load_seeds", f"{type(e).__name__}: {e}", final_state="failed")
        return []
    verified = [s for s in seeds if s.verified]
    if len(verified) >= min_count:
        return seeds
    # 不够就采集 + 抽检
    try:
        raw = SeedHarvester().harvest()
        if raw:
            verified_batch = SeedSampler(sampling_size=min(3, len(raw))).verify_batch(raw)
            seeds.extend(verified_batch)
            save_seeds(seeds, seeds_path)
    except Exception as e:
        log_incident("harvester", str(e), final_state="failed")
    return seeds


def _generate_all_images(contents, out_dir, max_workers: int = 4):
    """Generate all platform images in parallel; return {platform: [ImageResult]}.

    Uses ThreadPoolExecutor with 4 workers (chosen to balance speed vs mmx CLI rate limits).
    Failed generations get a fallback ImageResult so markdown writer doesn't crash.

    Side effects: writes `image_status` (list of {generated, prompt, [vision_check]})
    into each content.meta so the markdown writer can render the
    "## ⚠️ 配图生成报告" section. Opt-in vision soft-warn (ENABLE_VISION_CHECK=1)
    is preserved here so existing behavior is unchanged.
    """
    from concurrent.futures import ThreadPoolExecutor
    from src.image_gen.generator import ImageResult

    aspect_map = {
        "wechat": "16:9",
        "toutiao": "3:2",
    }
    tasks = []
    for p, content in contents.items():
        aspect = aspect_map.get(p, "1:1")
        for i, prompt in enumerate(content.image_prompts):
            filename = f"{p}_{i+1}.png"
            tasks.append((p, filename, prompt, aspect))

    results = {p: [] for p in contents.keys()}
    fallbacks = {p: [] for p in contents.keys()}
    if not tasks:
        return results

    gen = ImageGenerator(output_dir=out_dir)
    image_status: dict = {}
    vision_enabled = os.environ.get("ENABLE_VISION_CHECK", "0") == "1"

    def _gen_one(p, filename, prompt, aspect):
        meta = {"generated": False, "prompt": prompt}
        try:
            result = gen.generate_with_fallback(
                prompt, filename, aspect_ratio=aspect,
            )
            meta["generated"] = not result.used_fallback
            if not result.used_fallback and vision_enabled:
                description = gen.describe_image(result.path, prompt)
                if description:
                    if _vision_judge_match(prompt, description):
                        meta["vision_check"] = "match"
                    else:
                        meta["vision_check"] = "mismatch"
                        log_incident(
                            "vision_check",
                            f"image {filename}: prompt='{prompt[:60]}' vs vision='{description[:80]}'",
                            final_state="warning",
                        )
                    meta["vision_description"] = description
            return p, filename, result, meta
        except Exception as e:
            log_incident(f"image_{filename}", f"{type(e).__name__}: {e}", final_state="failed", exc=e)
            fallback = ImageResult(path=out_dir / filename, url="", used_fallback=True, image_b64="")
            return p, filename, fallback, meta

    with ThreadPoolExecutor(max_workers=max_workers) as ex:
        futures = [
            ex.submit(_gen_one, p, filename, prompt, aspect)
            for (p, filename, prompt, aspect) in tasks
        ]
        for fut in futures:
            p, filename, result, status_meta = fut.result()
            bucket = fallbacks if result.used_fallback else results
            bucket[p].append(result)
            image_status[filename] = status_meta

    # 成功的在前，失败的 fallback 在后（保持 markdown 渲染顺序稳定）
    for p in results:
        results[p].extend(fallbacks[p])

    # 把每平台 image_status 写到 meta（markdown writer 依赖此字段渲染 fallback 报告）
    for p, content in contents.items():
        if not hasattr(content, "meta") or not isinstance(content.meta, dict):
            continue
        content.meta["image_status"] = [
            image_status.get(f"{p}_{i+1}.png", {"generated": False})
            for i in range(len(content.image_prompts))
        ]

    return results


def _save_article_record(
    date_str: str,
    seed: Seed,
    contents: Dict[str, PlatformContent],
    review=None,
    out_dir: Optional[Path] = None,
) -> None:
    """INSERT 每个平台 1 行，status 按 review 结果 + markdown 是否落盘计算。"""
    db_path = data_dir() / "articles.db"
    out_dir = out_dir if out_dir is not None else output_dir(date_str)
    review_passed: Dict[str, bool] = {}
    if review is not None:
        for plat, pr in getattr(review, "platforms", {}).items():
            review_passed[plat] = bool(getattr(pr, "all_pass", False))
    with sqlite3.connect(str(db_path)) as conn:
        for platform, content in contents.items():
            md_ok = (out_dir / f"{platform}.md").exists()
            # 没有该平台的预审结论时，不因“缺预审”降级
            review_ok = review_passed.get(platform, True)
            if md_ok and review_ok:
                status = "ready"
            elif not md_ok and not review_ok:
                status = "partial"
            elif not md_ok:
                status = "markdown_failed"
            else:
                status = "review_failed"
            conn.execute(
                """INSERT INTO articles (date, seed_id, platform, title, body, tags, status)
                   VALUES (?, ?, ?, ?, ?, ?, ?)""",
                (date_str, seed.id, platform, content.title, content.body,
                 json.dumps(content.tags, ensure_ascii=False), status),
            )
        conn.commit()


def run_pipeline(
    date_str: Optional[str] = None,
    platforms: Optional[List[str]] = None,
    no_images: bool = False,
    no_review: bool = False,
    dry_run: bool = False,
    seed_id: Optional[str] = None,
    allow_repeat_seed: bool = False,
    use_image_cache: bool = False,
) -> dict:
    """跑一次完整 pipeline。每步 try/except 包裹，失败 log + 降级/返回错误 dict。

    Args:
        date_str: 目标日期 (默认今天)
        platforms: 平台列表（默认 wechat + toutiao）
        no_images: 跳过图片生成（调试用）
        no_review: 跳过 Kimi/M3 预审
        dry_run: 用 fixture seed + mock adapter（不调 API）
        seed_id: 强制使用指定 seed（不 curator 选）
        allow_repeat_seed: 允许 curator 选择最近 60 天内已用过的 seed
        use_image_cache: 启用 image 缓存（env MINIMAX_IMAGE_CACHE=1）— 相同 prompt+aspect 直接复用
    """
    if date_str is None:
        date_str = datetime.date.today().isoformat()
    if platforms is None:
        platforms = list(ADAPTERS.keys())
    # Track dry_run patches so we can stop them at function exit (prevents
    # test pollution where render() stays mocked after dry_run completes).
    _dryrun_patches: list = []
    try:
        return _run_pipeline_impl(date_str, platforms, no_images, no_review, dry_run, seed_id, allow_repeat_seed, use_image_cache, _dryrun_patches)
    finally:
        for _p in _dryrun_patches:
            _p.stop()


def _run_pipeline_impl(date_str, platforms, no_images, no_review, dry_run, seed_id, allow_repeat_seed, use_image_cache, _dryrun_patches):
    if use_image_cache:
        os.environ["MINIMAX_IMAGE_CACHE"] = "1"

    # 0. Quota preflight (soft warn, never blocks)
    quota_ok, quota_pct = quota_preflight()
    if not quota_ok:
        print(f"  [warn] mmx quota remaining {quota_pct}%, may fail mid-run")

    # 1. DB 初始化（失败就让 pipeline 退）
    try:
        _init_db()
    except Exception as e:
        log_incident("init_db", f"{type(e).__name__}: {e}", final_state="failed")
        return {"date": date_str, "error": f"init_db failed: {e}"}

    # 2. 知识库（已自带降级）
    seeds = _ensure_seeds()

    # 3. 策展（或强制指定 seed）+ search 取今日热点
    today_hot = ""
    try:
        if seed_id:
            seed = next((s for s in seeds if s.id == seed_id), None)
            if seed is None:
                return {"date": date_str, "error": f"seed_id={seed_id} not found"}
        else:
            recent = set() if allow_repeat_seed else Curator.load_recent_used_ids(days=60)
            curator = Curator(seeds=seeds, recent_used_ids=recent)
            # mmx search query 拿今日热点；失败自动回退硬编码 "无"
            today_hot = Curator._get_today_hot_via_search()
            seed = curator.pick_seed(today_hot=today_hot)
    except Exception as e:
        log_incident("curator", f"{type(e).__name__}: {e}", final_state="failed")
        return {"date": date_str, "error": f"curator failed: {e}"}
    if seed is None:
        log_incident("curator", "无可用主题", final_state="failed")
        return {"date": date_str, "error": "无可用主题"}

    # dry_run 模式：覆盖 adapter 的 render 不调真实 API
    if dry_run:
        import unittest.mock as _mock
        for p in platforms:
            original_cls = ADAPTERS[p]
            fake_content = type("FakeContent", (), {
                "platform": p, "title": f"Fake {p}", "body": "x" * 2000,
                "tags": ["fake"], "image_prompts": ["x"],
                "meta": {"seed_id": seed.id, "tone": "学术"},
            })()
            def _fake_render(self, seed, tone, today_hot=""):
                return fake_content
            patcher = _mock.patch.object(original_cls, "render", _fake_render)
            patcher.start()
            _dryrun_patches.append(patcher)

    # 4. 输出目录（dry-run 写到 tmp，不污染真产物）
    try:
        if dry_run:
            import tempfile
            out_dir = Path(tempfile.mkdtemp(prefix=f"ai_writer_dryrun_{date_str}_"))
        else:
            out_dir = output_dir(date_str)
    except Exception as e:
        log_incident("output_dir", f"{type(e).__name__}: {e}", final_state="failed")
        return {"date": date_str, "error": f"output_dir failed: {e}"}

    # 5. 平台生成（单平台失败只丢该平台）
    adapters = {}
    contents: Dict[str, PlatformContent] = {}
    for p in platforms:
        try:
            adapter = ADAPTERS[p]()
            contents[p] = adapter.render(seed, tone=adapter.default_tone, today_hot=today_hot)
            adapters[p] = adapter
        except Exception as e:
            log_incident(f"platform_{p}", str(e), final_state="failed", exc=e)
            continue

    # 6. 去 AI 味（原地改写 content.body）
    try:
        contents = polish_all_batched(contents)
    except Exception as e:
        log_incident("polish", f"{type(e).__name__}: {e}", final_state="failed")

    # 7. Kimi 预审（可跳过）
    review = None
    if not no_review:
        try:
            review = Reviewer().review(contents, seed, date_str=date_str)
        except Exception as e:
            log_incident("reviewer", str(e), final_state="failed")

    # 8. 配图（5 平台共 13 张）— 可跳过
    if no_images:
        # 跳过：标记全部为占位
        for p, content in contents.items():
            if not hasattr(content, "meta") or not isinstance(content.meta, dict):
                continue
            content.meta["image_status"] = [
                {"generated": False, "prompt": "SKIPPED"}
                for _ in range(len(content.image_prompts))
            ]
    else:
        try:
            _generate_all_images(contents, out_dir=out_dir / "images")
        except Exception as e:
            log_incident("image_gen", f"{type(e).__name__}: {e}", final_state="failed")

    # 9. 写 markdown（图片状态已写入 meta）
    for p, content in contents.items():
        try:
            md = adapters[p].to_markdown(content)
            # 在 markdown 末尾追加图片生成状态（如有 fallback）
            n_fallback = sum(
                1 for s in content.meta.get("image_status", []) if not s.get("generated")
            )
            if n_fallback > 0 and content.meta.get("image_status"):
                fallback_section = (
                    f"\n\n---\n\n## ⚠️ 配图生成报告\n\n"
                    f"- 总数：{len(content.meta['image_status'])} 张\n"
                    f"- 成功：{len(content.meta['image_status']) - n_fallback} 张\n"
                    f"- **占位（需手动重生成）**：{n_fallback} 张\n\n"
                    f"占位图为 SVG placeholder，文件位于 `output/{date_str}/images/`。"
                    f"重生成命令：\n```bash\n"
                    f"python -c \"from src.image_gen.generator import ImageGenerator; "
                    f"ImageGenerator().generate('PROMPT', '{p}_N.png', '1024x1024')\"\n```\n"
                )
                md += fallback_section
            (out_dir / f"{p}.md").write_text(md, encoding="utf-8")
        except Exception as e:
            log_incident(f"write_{p}", str(e), final_state="failed")

    # 10. 写 SQLite（带状态判定）
    try:
        _save_article_record(date_str, seed, contents, review=review, out_dir=out_dir)
    except Exception as e:
        log_incident("save_article", f"{type(e).__name__}: {e}", final_state="failed")
        return {
            "date": date_str,
            "seed": seed.to_dict(),
            "platforms": list(contents.keys()),
            "review": review.to_dict() if review else None,
            "warning": f"markdown saved but db write failed: {e}",
        }

    return {
        "date": date_str,
        "seed": seed.to_dict(),
        "platforms": list(contents.keys()),
        "review": review.to_dict() if review else None,
    }
