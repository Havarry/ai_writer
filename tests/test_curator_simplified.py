"""Tests that Curator is simplified to topic candidate list only (no mmx search)."""
from src.knowledge_base.curator import Curator


def test_curator_has_list_verified():
    assert hasattr(Curator, "list_verified")


def test_curator_does_not_have_get_today_hot_via_search():
    """The mmx search method was removed; agent now uses mmx CLI directly."""
    assert not hasattr(Curator, "_get_today_hot_via_search")


def test_list_verified_returns_list():
    """list_verified() returns a list of seed dicts."""
    seeds = Curator.list_verified()
    assert isinstance(seeds, list)
    # Each item has at least an id
    for s in seeds:
        assert "id" in s
