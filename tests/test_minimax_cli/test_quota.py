"""Tests for quota parser. Interface stability for next spec's pipeline integration."""
from src.minimax_cli.quota import parse_quota


def test_parse_quota_extracts_generic_remaining():
    """Generic quota line: '通用    剩余             89%'"""
    stdout = """
╭────────────────────────────────────────────────────────────────────────╮
│ MINIMAX  TokenPlan 配额面板              周期: 2026-08-09 — 2026-08-16 │
├────────────────────────────────────────────────────────────────────────┤
│ 通用    剩余             89%   周剩余              无限  重置 52m      │
├────────────────────────────────────────────────────────────────────────┤
│ 视频    剩余            0 / 3  周剩余            0 / 21  重置 9h 52m   │
╰────────────────────────────────────────────────────────────────────────╯
""".strip()
    result = parse_quota(stdout)
    assert result["generic_remaining_pct"] == 89
    assert result["video_remaining"] == 0
    assert result["video_quota"] == 3


def test_parse_quota_returns_empty_dict_on_empty():
    assert parse_quota("") == {}


def test_parse_quota_returns_empty_dict_on_unparseable():
    assert parse_quota("not a quota panel") == {}
