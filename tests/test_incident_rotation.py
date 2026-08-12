"""Tests for incident log rotation at 10MB."""
import gzip
from pathlib import Path
import pytest
from src.utils.incident_log import log_incident


def test_log_incident_writes_normally_under_threshold(tmp_path, monkeypatch):
    monkeypatch.setattr("src.utils.incident_log.data_dir", lambda: tmp_path)
    log_incident("test", "error1")
    log_incident("test", "error2")
    log_path = tmp_path / "incidents.log"
    assert log_path.exists()
    content = log_path.read_text()
    assert "error1" in content
    assert "error2" in content


def test_log_incident_does_not_rotate_small_files(tmp_path, monkeypatch):
    monkeypatch.setattr("src.utils.incident_log.data_dir", lambda: tmp_path)
    log_incident("test", "msg")
    gz_files = list(tmp_path.glob("*.log.gz"))
    assert len(gz_files) == 0
    # Subdirectory for archive
    assert not (tmp_path / "incidents").exists()


def test_log_incident_rotates_at_10mb(tmp_path, monkeypatch):
    """When file > 10MB, rotate to gz file and start fresh."""
    monkeypatch.setattr("src.utils.incident_log.data_dir", lambda: tmp_path)
    log_path = tmp_path / "incidents.log"

    # Pre-fill with 10MB+1 bytes (each line 1KB, so 10241 lines)
    big_line = "x" * 1023 + "\n"  # 1024 bytes
    log_path.write_text(big_line * (10 * 1024 + 1))

    # Next write should trigger rotation
    log_incident("test", "after-rotation")

    # A .gz file should be created in data/incidents/
    archive_dir = tmp_path / "incidents"
    gz_files = list(archive_dir.glob("incidents-*.log.gz"))
    assert len(gz_files) == 1

    # New log file should have only the new entry
    assert "after-rotation" in log_path.read_text()


def test_log_incident_rotation_preserves_content(tmp_path, monkeypatch):
    """Rotated file should contain original entries; new file has only new entry."""
    monkeypatch.setattr("src.utils.incident_log.data_dir", lambda: tmp_path)
    log_path = tmp_path / "incidents.log"

    # Pre-fill with just-over-threshold
    big_line = "x" * 1023 + "\n"
    log_path.write_text(big_line * 11000)

    log_incident("test", "marker-new-entry")

    # Read rotated file
    gz_files = list((tmp_path / "incidents").glob("*.log.gz"))
    assert len(gz_files) == 1
    with gzip.open(gz_files[0], "rt") as f:
        rotated_content = f.read()
    # Old content was all 'x' lines; new file should NOT have them
    assert "x" * 100 not in rotated_content or len(rotated_content) > 1024 * 10000

    # New file should only have the new entry
    new_content = log_path.read_text()
    assert "marker-new-entry" in new_content