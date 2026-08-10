"""主 pipeline：串联所有模块跑一次生成。

单点失败不中断整条链路——每个环节自己 try/except 并写 incidents.log，
最终尽可能多地产出内容（缺图不缺文，缺预审不缺文）。
"""
import datetime
import json
import logging
import sqlite3
from typing import Dict, List, Optional

from src.image_gen.generator import ImageGenerator
from src.knowledge_base.curator import Curator
from src.knowledge_base.harvester import SeedHarvester
from src.knowledge_base.models import Seed, load_seeds, save_seeds
from src.knowledge_base.sampler import SeedSampler
from src.reviewer.reviewer import Reviewer
from src.utils.config import data_dir, output_dir
from src.utils.incident_log import log_incident
from src.writer.de_ai_polish import polish_all
from src.writer.platforms.base import PlatformContent
from src.writer.platforms.douyin import DouyinAdapter
from src.writer.platforms.toutiao import ToutiaoAdapter
from src.writer.platforms.wechat import WechatAdapter
from src.writer.platforms.xiaohongshu import XiaohongshuAdapter
from src.writer.platforms.zhihu import ZhihuAdapter

logger = logging.getLogger(__name__)


ADAPTERS = {
    "wechat": WechatAdapter,
    "xiaohongshu": XiaohongshuAdapter,
    "toutiao": ToutiaoAdapter,
    "zhihu": ZhihuAdapter,
    "douyin": DouyinAdapter,
}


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
        conn.commit()


def _ensure_seeds(min_count: int = 10) -> List[Seed]:
    """保证知识库里有足够的 verified seeds。采集失败时返回已有 seeds，不抛。"""
    seeds_path = data_dir() / "seeds.json"
    seeds = load_seeds(seeds_path)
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


def _save_article_record(
    date_str: str, seed: Seed, contents: Dict[str, PlatformContent]
) -> None:
    db_path = data_dir() / "articles.db"
    with sqlite3.connect(str(db_path)) as conn:
        for platform, content in contents.items():
            conn.execute(
                """INSERT INTO articles (date, seed_id, platform, title, body, tags, status)
                   VALUES (?, ?, ?, ?, ?, ?, ?)""",
                (date_str, seed.id, platform, content.title, content.body,
                 json.dumps(content.tags, ensure_ascii=False), "ready"),
            )
        conn.commit()


def run_pipeline(
    date_str: Optional[str] = None, platforms: Optional[List[str]] = None
) -> dict:
    """跑一次完整 pipeline，返回 {date, seed, platforms, review}。"""
    if date_str is None:
        date_str = datetime.date.today().isoformat()
    if platforms is None:
        platforms = list(ADAPTERS.keys())

    _init_db()
    seeds = _ensure_seeds()
    recent = Curator.load_recent_used_ids(days=60)
    curator = Curator(seeds=seeds, recent_used_ids=recent, hot_keywords=[])
    seed = curator.pick_seed()
    if seed is None:
        log_incident("curator", "无可用主题", final_state="failed")
        return {"date": date_str, "error": "无可用主题"}

    out_dir = output_dir(date_str)
    adapters = {}
    contents: Dict[str, PlatformContent] = {}
    for p in platforms:
        try:
            adapter = ADAPTERS[p]()
            contents[p] = adapter.render(seed, tone=adapter.default_tone, today_hot="")
            adapters[p] = adapter
        except Exception as e:
            log_incident(f"platform_{p}", str(e), final_state="failed")
            continue

    # 去 AI 味（原地改写 content.body）
    contents = polish_all(contents)

    # Kimi 预审
    review = None
    try:
        review = Reviewer().review(contents, seed, date_str=date_str)
    except Exception as e:
        log_incident("reviewer", str(e), final_state="failed")

    # 写文件
    for p, content in contents.items():
        try:
            md = adapters[p].to_markdown(content)
            (out_dir / f"{p}.md").write_text(md, encoding="utf-8")
        except Exception as e:
            log_incident(f"write_{p}", str(e), final_state="failed")

    # 配图（5 平台共 13 张）
    try:
        gen = ImageGenerator(output_dir=out_dir / "images")
        for p, content in contents.items():
            for i, prompt in enumerate(content.image_prompts):
                try:
                    gen.generate_with_fallback(
                        prompt=prompt,
                        filename=f"{p}_{i+1}.png",
                        size="1024x1024",
                    )
                except Exception as e:
                    log_incident(f"image_{p}_{i+1}", str(e), final_state="failed")
    except Exception as e:
        log_incident("image_gen", str(e), final_state="failed")

    _save_article_record(date_str, seed, contents)
    return {
        "date": date_str,
        "seed": seed.to_dict(),
        "platforms": list(contents.keys()),
        "review": review.to_dict() if review else None,
    }
