"""Parse mmx search query stdout into SearchResults.

Real mmx 1.0.19 schema (--output json):
{
    "organic": [
        {"title": "...", "link": "...", "snippet": "...", "date": "YYYY-MM-DD"}
    ]
}
"""
import json
from dataclasses import dataclass
from typing import List
from src.minimax_cli.errors import MmXParseError


@dataclass
class SearchResult:
    title: str
    link: str
    snippet: str
    date: str


@dataclass
class SearchResults:
    query: str
    results: List[SearchResult]


def _parse_search_response(proc, query: str = "") -> SearchResults:
    raw = (proc.stdout or "").strip()
    if not raw:
        raise MmXParseError(raw="<empty stdout>", reason="empty response")
    try:
        data = json.loads(raw)
    except json.JSONDecodeError as e:
        raise MmXParseError(raw=raw, reason=f"invalid json: {e}") from e
    if not isinstance(data, dict):
        raise MmXParseError(raw=raw, reason="top-level not an object")
    organic = data.get("organic", []) or []
    results = []
    for item in organic:
        if not isinstance(item, dict):
            continue
        results.append(SearchResult(
            title=str(item.get("title", "")),
            link=str(item.get("link", "")),
            snippet=str(item.get("snippet", "")),
            date=str(item.get("date", "")),
        ))
    return SearchResults(query=query, results=results)
