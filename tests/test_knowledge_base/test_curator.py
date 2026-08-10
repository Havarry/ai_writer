"""测试策展器。"""
import datetime
import random
import sqlite3
import pytest
from src.knowledge_base.curator import Curator
from src.knowledge_base.models import Seed


def make_seed(id: str, tags: list, verified: bool = True) -> Seed:
    return Seed(
        id=id, poem_title="t", poem_author="a", poem_dynasty="d",
        poem_content="c", cold_fact_brief="b", cold_fact_detail="d",
        tags=tags, verified=verified,
    )


# --- 核心行为 ---

def test_curator_excludes_recently_used():
    seeds = [make_seed(f"poem_{i:04d}", ["李白", "月"]) for i in range(5)]
    recent_ids = {f"poem_000{i}" for i in range(3)}
    picked = Curator(seeds=seeds, recent_used_ids=recent_ids, hot_keywords=[]).pick_seed()
    assert picked is not None
    assert picked.id not in recent_ids


def test_curator_only_verified_seeds():
    seeds = [
        make_seed("poem_0001", ["李白"], verified=True),
        make_seed("poem_0002", ["苏轼"], verified=False),
    ]
    picked = Curator(seeds=seeds, recent_used_ids=set(), hot_keywords=[]).pick_seed()
    assert picked.id == "poem_0001"


def test_curator_hot_keyword_boost_picks_max_overlap():
    seeds = [
        make_seed("poem_0001", ["李白", "月"]),
        make_seed("poem_0002", ["杜甫", "春"]),
    ]
    picked = Curator(
        seeds=seeds, recent_used_ids=set(),
        hot_keywords=["杜甫", "春", "清明"],
    ).pick_seed()
    assert picked.id == "poem_0002"


def test_curator_returns_none_when_empty():
    assert Curator(seeds=[], recent_used_ids=set(), hot_keywords=[]).pick_seed() is None


def test_curator_returns_none_when_all_recently_used():
    seeds = [make_seed(f"poem_{i:04d}", ["李白"]) for i in range(3)]
    picked = Curator(
        seeds=seeds,
        recent_used_ids={s.id for s in seeds},  # 全部都在 recent
        hot_keywords=[],
    ).pick_seed()
    assert picked is None


def test_curator_zero_overlap_falls_through_to_uniform():
    """热点与所有 tags 都不重叠时，max_score=0，所有候选并列，应返回其中一个。"""
    seeds = [
        make_seed("poem_0001", ["李白"]),
        make_seed("poem_0002", ["苏轼"]),
    ]
    picked = Curator(
        seeds=seeds, recent_used_ids=set(),
        hot_keywords=["杜甫", "春"],  # 都不匹配
    ).pick_seed()
    assert picked is not None
    assert picked.id in {"poem_0001", "poem_0002"}


def test_curator_empty_tags():
    seeds = [make_seed("poem_0001", []), make_seed("poem_0002", [])]
    picked = Curator(
        seeds=seeds, recent_used_ids=set(),
        hot_keywords=["李白", "月"],
    ).pick_seed()
    assert picked is not None


# --- RNG 注入 ---

def test_curator_rng_injection_tiebreak():
    """两个候选并列时，注入 rng 决定输出。"""
    seeds = [
        make_seed("poem_0001", ["李白"]),
        make_seed("poem_0002", ["李白"]),
    ]
    rng = random.Random(42)
    picked = Curator(seeds=seeds, recent_used_ids=set(), hot_keywords=[]).pick_seed(rng=rng)
    # 同一 seed 重新跑 rng.choice([s1, s2]) 得到相同结果
    expected = rng.choice(seeds)
    assert picked.id == expected.id


# --- load_recent_used_ids ---

def test_load_recent_ids_db_missing(tmp_path):
    """DB 不存在时返回空集（首次运行不崩）。"""
    result = Curator.load_recent_used_ids(db_path=tmp_path / "nope.db", days=60)
    assert result == set()


def test_load_recent_ids_table_missing(tmp_path):
    """DB 存在但 articles 表还没建时返回空集。"""
    db = tmp_path / "empty.db"
    sqlite3.connect(str(db)).close()
    result = Curator.load_recent_used_ids(db_path=db, days=60)
    assert result == set()


def test_load_recent_ids_round_trip(tmp_path):
    """插入几行 → load_recent_ids 返回 distinct seed_id。"""
    db = tmp_path / "test.db"
    with sqlite3.connect(str(db)) as conn:
        conn.execute("""
            CREATE TABLE articles (
                id INTEGER PRIMARY KEY,
                date TEXT, seed_id TEXT
            )
        """)
        today = datetime.date.today().isoformat()
        conn.executemany(
            "INSERT INTO articles (date, seed_id) VALUES (?, ?)",
            [(today, "poem_0001"), (today, "poem_0002"), (today, "poem_0001")],  # poem_0001 重复
        )
        conn.commit()
    result = Curator.load_recent_used_ids(db_path=db, days=60)
    assert result == {"poem_0001", "poem_0002"}


def test_load_recent_ids_respects_days_window(tmp_path):
    """超出 days 窗口的 seed 不返回。"""
    db = tmp_path / "test.db"
    with sqlite3.connect(str(db)) as conn:
        conn.execute("""
            CREATE TABLE articles (
                id INTEGER PRIMARY KEY,
                date TEXT, seed_id TEXT
            )
        """)
        old = (datetime.date.today() - datetime.timedelta(days=100)).isoformat()
        recent = datetime.date.today().isoformat()
        conn.executemany(
            "INSERT INTO articles (date, seed_id) VALUES (?, ?)",
            [(old, "poem_old"), (recent, "poem_new")],
        )
        conn.commit()
    result = Curator.load_recent_used_ids(db_path=db, days=60)
    assert "poem_new" in result
    assert "poem_old" not in result
