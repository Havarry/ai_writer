"""Tests for mmx subprocess retry with exponential backoff."""
import pytest
from src.minimax_cli.errors import MmXTimeoutError, MmxError, MmXParseError
from src.minimax_cli.runner import retry_mmx


def test_retry_succeeds_on_second_attempt():
    call_count = [0]
    def flaky_callable():
        call_count[0] += 1
        if call_count[0] == 1:
            raise MmXTimeoutError(timeout=30, cmd=["mmx"])
        return "success"

    with pytest.MonkeyPatch.context() as mp:
        mp.setattr("time.sleep", lambda s: None)  # don't actually sleep
        result = retry_mmx(flaky_callable, max_retries=2, initial_delay=2.0)
    assert result == "success"
    assert call_count[0] == 2


def test_retry_exponential_backoff():
    call_count = [0]
    sleep_delays = []
    def always_timeout():
        call_count[0] += 1
        raise MmXTimeoutError(timeout=30, cmd=["mmx"])

    with pytest.MonkeyPatch.context() as mp:
        mp.setattr("src.minimax_cli.runner._time.sleep", lambda d: sleep_delays.append(d))
        with pytest.raises(MmXTimeoutError):
            retry_mmx(always_timeout, max_retries=3, initial_delay=1.0)
    # Sleeps after attempts 1, 2, 3 (initial_delay, 2x, 4x); no sleep after the last failure.
    assert sleep_delays == [1.0, 2.0, 4.0]


def test_retry_does_not_retry_on_non_transient_errors():
    call_count = [0]
    def non_transient():
        call_count[0] += 1
        raise MmxError("parse error")

    with pytest.MonkeyPatch.context() as mp:
        mp.setattr("src.minimax_cli.runner._time.sleep", lambda s: None)
        with pytest.raises(MmxError):
            retry_mmx(non_transient, max_retries=3, initial_delay=1.0)
    assert call_count[0] == 1  # no retries for non-transient


def test_retry_max_retries_zero_means_single_attempt():
    call_count = [0]
    def flaky():
        call_count[0] += 1
        raise MmXTimeoutError(timeout=30, cmd=["mmx"])

    with pytest.MonkeyPatch.context() as mp:
        mp.setattr("src.minimax_cli.runner._time.sleep", lambda s: None)
        with pytest.raises(MmXTimeoutError):
            retry_mmx(flaky, max_retries=0, initial_delay=1.0)
    assert call_count[0] == 1


def test_retry_does_not_retry_on_parse_error():
    """MmXParseError (parse failures) won't recover with retry."""
    call_count = [0]
    def parse_fail():
        call_count[0] += 1
        raise MmXParseError(raw="bad", reason="invalid json")

    with pytest.MonkeyPatch.context() as mp:
        mp.setattr("src.minimax_cli.runner._time.sleep", lambda s: None)
        with pytest.raises(MmXParseError):
            retry_mmx(parse_fail, max_retries=3, initial_delay=1.0)
    assert call_count[0] == 1