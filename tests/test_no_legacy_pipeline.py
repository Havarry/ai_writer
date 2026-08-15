"""Verify that legacy pipeline artifacts are deleted and not referenced."""
from pathlib import Path
import subprocess


REPO_ROOT = Path("/Users/wz/Documents/iFun/github/ai_writer")


def test_no_daily_pipeline_script():
    assert not (REPO_ROOT / "scripts" / "daily_pipeline.py").exists()


def test_no_adapter_modules():
    assert not (REPO_ROOT / "src" / "writer" / "platforms" / "wechat.py").exists()
    assert not (REPO_ROOT / "src" / "writer" / "platforms" / "toutiao.py").exists()


def test_no_yaml_prompts_for_legacy_platforms():
    assert not (REPO_ROOT / "config" / "prompts" / "wechat.yaml").exists()
    assert not (REPO_ROOT / "config" / "prompts" / "toutiao.yaml").exists()


def test_no_articles_db():
    """articles.db was the only persistent record; agent workflow doesn't need it."""
    result = subprocess.run(
        ["grep", "-rln", "articles.db", str(REPO_ROOT / "src")],
        capture_output=True, text=True,
    )
    assert result.returncode != 0 or not result.stdout.strip(), (
        f"Source files still reference articles.db: {result.stdout}"
    )
