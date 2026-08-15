"""Tests that the pipeline is correctly reduced to 2 platforms."""
import inspect
import subprocess
from pathlib import Path
from unittest.mock import patch, MagicMock
import pytest
from src.pipeline import ADAPTERS, run_pipeline
import src.pipeline as pipeline_module


def test_adapters_dict_has_only_wechat_toutiao():
    assert set(ADAPTERS.keys()) == {"wechat", "toutiao"}


def test_aspect_map_has_only_2_platforms():
    """Verify _generate_all_images source references only 2 platforms."""
    src = inspect.getsource(pipeline_module._generate_all_images)
    assert '"wechat": "16:9"' in src
    assert '"toutiao": "3:2"' in src
    assert "xiaohongshu" not in src
    assert "zhihu" not in src
    assert "douyin" not in src


def test_run_pipeline_signature_has_no_with_audio():
    sig = inspect.signature(run_pipeline)
    assert "with_audio" not in sig.parameters


def test_pipeline_dry_run_produces_2_platforms(monkeypatch):
    """End-to-end: dry-run produces only wechat.md + toutiao.md."""
    from src.knowledge_base.models import load_seeds
    seeds = load_seeds(Path("data/seeds.json"))
    verified = [s for s in seeds if s.verified]
    if not verified:
        pytest.skip("no verified seeds")
    monkeypatch.setenv("MINIMAX_API_KEY", "dryrun-placeholder")

    r = run_pipeline(dry_run=True, no_images=True, seed_id=verified[0].id)
    plat = r.get("platforms")
    assert sorted(plat) == ["toutiao", "wechat"]


def test_no_imports_of_deleted_modules():
    """No file should import deleted platform modules."""
    repo_root = Path("/Users/wz/Documents/iFun/github/ai_writer")
    deleted_modules = ["xiaohongshu", "zhihu", "douyin"]
    bad_imports = []
    for py_file in (repo_root / "src").rglob("*.py"):
        content = py_file.read_text(encoding="utf-8")
        for mod in deleted_modules:
            if f"from src.writer.platforms.{mod}" in content or f"import src.writer.platforms.{mod}" in content:
                bad_imports.append(str(py_file.relative_to(repo_root)))
    assert not bad_imports, f"found stale imports: {bad_imports}"


def test_no_yaml_prompt_files_for_deleted():
    repo_root = Path("/Users/wz/Documents/iFun/github/ai_writer")
    for name in ["xiaohongshu.yaml", "zhihu.yaml", "douyin.yaml"]:
        assert not (repo_root / "config" / "prompts" / name).exists(), f"{name} should be deleted"


def test_no_adapter_python_files_for_deleted():
    repo_root = Path("/Users/wz/Documents/iFun/github/ai_writer")
    for name in ["xiaohongshu.py", "zhihu.py", "douyin.py"]:
        assert not (repo_root / "src" / "writer" / "platforms" / name).exists(), f"{name} should be deleted"


def test_no_audio_gen_module():
    repo_root = Path("/Users/wz/Documents/iFun/github/ai_writer")
    assert not (repo_root / "src" / "audio_gen").exists()
    assert not (repo_root / "tests" / "test_audio_gen").exists()
