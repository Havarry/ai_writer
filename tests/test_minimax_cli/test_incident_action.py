"""Tests for incident log action_required field."""
import json
from src.minimax_cli.errors import MmXAuthError, MmXNotInstalledError


def test_log_incident_appends_action_required_for_mmx_auth_error(tmp_path, monkeypatch):
    """When exception is MmXAuthError, log_incident must include action_required."""
    monkeypatch.setattr("src.utils.incident_log.data_dir", lambda: tmp_path)
    from src.utils.incident_log import log_incident

    exc = MmXAuthError(stderr="401")
    log_incident("test_module", "auth failed", final_state="failed", exc=exc)

    log_path = tmp_path / "incidents.log"
    lines = log_path.read_text(encoding="utf-8").strip().split("\n")
    assert len(lines) == 1
    entry = json.loads(lines[0])
    assert entry.get("action_required") is not None
    assert "mmx auth login" in entry["action_required"]


def test_log_incident_no_action_required_for_non_mmx_error(tmp_path, monkeypatch):
    """When exception is plain Exception (not MmXError), no action_required field."""
    monkeypatch.setattr("src.utils.incident_log.data_dir", lambda: tmp_path)
    from src.utils.incident_log import log_incident

    exc = ValueError("regular error")
    log_incident("test_module", "failed", final_state="failed", exc=exc)

    log_path = tmp_path / "incidents.log"
    lines = log_path.read_text(encoding="utf-8").strip().split("\n")
    entry = json.loads(lines[0])
    assert "action_required" not in entry


def test_log_incident_action_required_for_mmx_not_installed_error(tmp_path, monkeypatch):
    """MmXNotInstalledError carries 'npm install -g mmx-cli' as action_required."""
    monkeypatch.setattr("src.utils.incident_log.data_dir", lambda: tmp_path)
    from src.utils.incident_log import log_incident

    exc = MmXNotInstalledError(binary="mmx")
    log_incident("test_module", "not installed", final_state="failed", exc=exc)

    log_path = tmp_path / "incidents.log"
    entry = json.loads(log_path.read_text(encoding="utf-8").strip())
    assert entry.get("action_required") == "npm install -g mmx-cli"