"""错误事件日志：pipeline 各环节失败时追加一行 JSON 到 data/incidents.log。"""
import datetime
import gzip
import json
import shutil
from src.utils.config import data_dir

MAX_LOG_SIZE = 10 * 1024 * 1024  # 10 MB


def _maybe_rotate(path):
    """Rotate incidents.log to gz archive if > MAX_LOG_SIZE; start fresh."""
    if not path.exists():
        return
    if path.stat().st_size < MAX_LOG_SIZE:
        return
    archive_dir = path.parent / "incidents"
    archive_dir.mkdir(parents=True, exist_ok=True)
    ts = datetime.datetime.now().strftime("%Y%m%d-%H%M%S")
    archive_path = archive_dir / f"incidents-{ts}.log.gz"
    with path.open("rb") as f_in:
        with gzip.open(archive_path, "wb") as f_out:
            shutil.copyfileobj(f_in, f_out)
    path.unlink()


def log_incident(
    module: str,
    error: str,
    retries: int = 0,
    final_state: str = "failed",
    exc=None,
) -> None:
    """记录一次错误事件到 data/incidents.log (JSONL 格式)。

    如果 exc 有 action_required 属性（MmXAuthError / MmXNotInstalledError），
    会写入日志条目，仪表盘 diagnostics tab 会展示。
    """
    path = data_dir() / "incidents.log"
    path.parent.mkdir(parents=True, exist_ok=True)
    _maybe_rotate(path)  # NEW: rotate if too large
    entry = {
        "timestamp": datetime.datetime.now(datetime.timezone.utc).isoformat(),
        "module": module,
        "error": error,
        "retries": retries,
        "final_state": final_state,
    }
    action_required = getattr(exc, "action_required", None)
    if action_required:
        entry["action_required"] = action_required
    with path.open("a", encoding="utf-8") as f:
        f.write(json.dumps(entry, ensure_ascii=False) + "\n")