"""策展器：每天从 verified seeds 里选 1 个主题，结合热点加权。"""
import datetime
import random
import sqlite3
from pathlib import Path
from typing import List, Optional, Set
from src.knowledge_base.models import Seed, load_seeds
from src.utils.config import data_dir


class Curator:
    def __init__(
        self,
        seeds: List[Seed] = None,
        recent_used_ids: Set[str] = None,
        hot_keywords: List[str] = None,
        seeds_path: Path = None,
        dedup_days: int = 60,
    ):
        self.seeds = seeds if seeds is not None else self._load_seeds(seeds_path)
        self.recent_used_ids = recent_used_ids or set()
        self.hot_keywords = hot_keywords or []
        self.dedup_days = dedup_days

    def _load_seeds(self, seeds_path: Path = None) -> List[Seed]:
        if seeds_path is None:
            seeds_path = data_dir() / "seeds.json"
        return load_seeds(seeds_path)

    def pick_seed(self) -> Optional[Seed]:
        """按 (verified, 排除近期, 热点加权) 顺序筛选。"""
        candidates = [s for s in self.seeds if s.verified]
        candidates = [s for s in candidates if s.id not in self.recent_used_ids]
        if not candidates:
            return None
        if not self.hot_keywords:
            return random.choice(candidates)
        # 热点加权：每个 seed 的 tags 与 hot_keywords 重合数越多，加权越大
        scored = []
        for s in candidates:
            overlap = sum(1 for kw in self.hot_keywords if kw in s.tags)
            scored.append((overlap, s))
        max_score = max(score for score, _ in scored)
        top = [s for score, s in scored if score == max_score]
        return random.choice(top)

    @staticmethod
    def load_recent_used_ids(db_path: Path = None, days: int = 60) -> Set[str]:
        """从 SQLite 加载最近 N 天用过的 seed_id。"""
        if db_path is None:
            db_path = data_dir() / "articles.db"
        if not db_path.exists():
            return set()
        cutoff = (datetime.date.today() - datetime.timedelta(days=days)).isoformat()
        with sqlite3.connect(str(db_path)) as conn:
            rows = conn.execute(
                "SELECT DISTINCT seed_id FROM articles WHERE date >= ?",
                (cutoff,),
            ).fetchall()
        return {row[0] for row in rows}
