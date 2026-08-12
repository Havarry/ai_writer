"""Regression test: Kimi failure does NOT trigger M3 fallback."""
from unittest.mock import MagicMock, patch
from src.reviewer.reviewer import Reviewer


def test_kimi_failure_does_not_fallback_to_m3():
    """When Kimi raises, reviewer must NOT call MinimaxClient.complete()."""
    reviewer = Reviewer.__new__(Reviewer)  # bypass __init__
    reviewer.kimi = MagicMock()
    reviewer.kimi.check.side_effect = Exception("kimi quota exhausted")
    reviewer.prompts = {"sensitivity": "check: {content}"}

    with patch("src.reviewer.reviewer.MinimaxClient") as mock_client_cls:
        result = reviewer._safe_check("sensitivity", "body text")

    mock_client_cls.assert_not_called()
    assert result["pass"] is True
    assert result["issues"] == []
    assert "未审" in result["reason"]
    assert "kimi quota exhausted" in result["reason"]
