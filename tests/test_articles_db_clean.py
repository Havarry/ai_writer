"""Verify articles.db has no rows for deleted platforms."""
import sqlite3
from pathlib import Path


def test_articles_db_has_no_deleted_platforms():
    """Production articles.db should have no rows for deleted platforms."""
    repo_db = Path("/Users/wz/Documents/iFun/github/ai_writer/data/articles.db")
    if not repo_db.exists():
        pytest.skip("articles.db doesn't exist yet")
    conn = sqlite3.connect(str(repo_db))
    try:
        cur = conn.execute(
            "SELECT COUNT(*) FROM articles WHERE platform IN ('douyin', 'zhihu', 'xiaohongshu')"
        )
        count = cur.fetchone()[0]
        assert count == 0, f"Found {count} rows for deleted platforms"
    finally:
        conn.close()
