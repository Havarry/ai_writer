"""策展器：每天从 verified seeds 里选 1 个主题，结合热点加权。

选主题规则（按顺序）：
1. 必须是 verified=True
2. 不能在 recent_used_ids 里（最近 dedup_days 天内用过的）
3. 如果有 hot_keywords：选 tags 与热点重叠数最多的，并在并列项中随机打破
4. 如果没有 hot_keywords：从候选中均匀随机
"""
import datetime
import os
import random
import sqlite3
from pathlib import Path
from typing import List, Optional, Set
from src.knowledge_base.models import Seed, load_seeds
from src.minimax_cli.runner import _default_runner, classify_proc
from src.minimax_cli.search import _parse_search_response
from src.utils.config import data_dir
from src.utils.incident_log import log_incident


class Curator:
    def __init__(
        self,
        seeds: Optional[List[Seed]] = None,
        recent_used_ids: Optional[Set[str]] = None,
        hot_keywords: Optional[List[str]] = None,
        seeds_path: Optional[Path] = None,
        dedup_days: int = 60,
    ):
        self.seeds = seeds if seeds is not None else self._load_seeds(seeds_path)
        # 若未传 recent_used_ids，从 SQLite 自动加载 dedup_days 窗口内的 IDs
        if recent_used_ids is not None:
            self.recent_used_ids = recent_used_ids
        else:
            self.recent_used_ids = self.load_recent_used_ids(days=dedup_days)
        self.hot_keywords = hot_keywords if hot_keywords is not None else []
        self.dedup_days = dedup_days

    @staticmethod
    def _load_seeds(seeds_path: Optional[Path] = None) -> List[Seed]:
        if seeds_path is None:
            seeds_path = data_dir() / "seeds.json"
        return load_seeds(seeds_path)

    def pick_seed(
        self,
        rng: Optional[random.Random] = None,
        today_hot: str = "",
    ) -> Optional[Seed]:
        """选 1 个主题。rng 参数用于测试注入确定性。today_hot 来自 mmx search。"""
        candidates = [s for s in self.seeds if s.verified]
        candidates = [s for s in candidates if s.id not in self.recent_used_ids]
        if not candidates:
            return None
        chooser = rng.choice if rng is not None else random.choice
        if not self.hot_keywords:
            return chooser(candidates)
        # 计算每个候选与热点的 tag 重叠数，取 max 并列集合
        scored = [
            (sum(1 for kw in self.hot_keywords if kw in s.tags), s)
            for s in candidates
        ]
        max_score = max(score for score, _ in scored)
        top = [s for score, s in scored if score == max_score]
        return chooser(top)

    @staticmethod
    def load_recent_used_ids(db_path: Optional[Path] = None, days: int = 60) -> Set[str]:
        """从 SQLite 加载最近 N 天用过的 seed_id。DB 或表不存在时返回空集。"""
        if db_path is None:
            db_path = data_dir() / "articles.db"
        if not db_path.exists():
            return set()
        cutoff = (datetime.date.today() - datetime.timedelta(days=days)).isoformat()
        try:
            with sqlite3.connect(str(db_path)) as conn:
                rows = conn.execute(
                    "SELECT DISTINCT seed_id FROM articles WHERE date >= ?",
                    (cutoff,),
                ).fetchall()
        except sqlite3.OperationalError:
            # 表不存在等初始化问题
            return set()
        return {row[0] for row in rows}

    @staticmethod
    def _get_today_hot_via_search(
        query: Optional[str] = None,
        runner=_default_runner,
        timeout: int = 30,
    ) -> str:
        """Fetch today's hot topics via mmx search; concatenate top-3 snippets as today_hot input.

        Falls back to "无" on any error (logged to incidents.log) so pipeline never blocks.
        """
        if query is None:
            query = os.environ.get("MINIMAX_SEARCH_QUERY_DEFAULT", "今日 古诗词 热点")
        try:
            cmd = [
                "mmx", "search", "query",
                "--q", query,
                "--output", "json",
            ]
            proc = runner(cmd, timeout=timeout)
            classify_proc(proc, cmd=cmd)
            results = _parse_search_response(proc, query=query)
        except Exception as e:
            log_incident("search_today_hot", f"{type(e).__name__}: {e}", final_state="failed", exc=e)
            return "无"
        if not results.results:
            return "无"
        top3 = results.results[:3]
        return "\n".join(
            f"- {r.title}: {r.snippet[:120]}" for r in top3 if r.title or r.snippet
        )
