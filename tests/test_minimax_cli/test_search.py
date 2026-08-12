"""Tests for mmx search query response parser."""
import json
from unittest.mock import MagicMock
import subprocess
import pytest
from src.minimax_cli.search import _parse_search_response, SearchResult, SearchResults
from src.minimax_cli.errors import MmXParseError


def _fake_proc(stdout, returncode=0):
    p = MagicMock(spec=subprocess.CompletedProcess)
    p.returncode = returncode
    p.stdout = stdout
    p.stderr = ""
    return p


def test_parse_search_returns_dataclass():
    """Real mmx 1.0.19 --output json: {organic: [{title, link, snippet, date}]}"""
    payload = json.dumps({
        "organic": [
            {"title": "李白诗", "link": "https://example.com/a", "snippet": "李白写了...abc", "date": "2026-08-12"},
            {"title": "杜甫诗", "link": "https://example.com/b", "snippet": "杜甫写了...def", "date": "2026-08-11"},
        ]
    })
    result = _parse_search_response(_fake_proc(payload), query="测试")
    assert isinstance(result, SearchResults)
    assert result.query == "测试"
    assert len(result.results) == 2
    assert result.results[0].title == "李白诗"
    assert result.results[1].snippet == "杜甫写了...def"


def test_parse_search_empty_organic_returns_empty_list():
    payload = json.dumps({"organic": []})
    result = _parse_search_response(_fake_proc(payload), query="x")
    assert result.results == []


def test_parse_search_missing_organic_field_returns_empty():
    payload = json.dumps({})
    result = _parse_search_response(_fake_proc(payload), query="x")
    assert result.results == []


def test_parse_search_invalid_json_raises_parse_error():
    with pytest.raises(MmXParseError):
        _parse_search_response(_fake_proc("not json"), query="x")


def test_parse_search_empty_stdout_raises_parse_error():
    with pytest.raises(MmXParseError):
        _parse_search_response(_fake_proc(""), query="x")
