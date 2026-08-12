"""错误事件日志：pipeline 各环节失败时追加一行 JSON 到 data/incidents.log。"""
import datetime
import json
from src.utils.config import data_dir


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