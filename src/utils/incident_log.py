"""错误事件日志：pipeline 各环节失败时追加一行 JSON 到 data/incidents.log。"""
import datetime
import json
from src.utils.config import data_dir


def log_incident(
    module: str, error: str, retries: int = 0, final_state: str = "failed"
) -> None:
    path = data_dir() / "incidents.log"
    path.parent.mkdir(parents=True, exist_ok=True)
    entry = {
        "timestamp": datetime.datetime.now(datetime.timezone.utc).isoformat(),
        "module": module,
        "error": error,
        "retries": retries,
        "final_state": final_state,
    }
    with path.open("a", encoding="utf-8") as f:
        f.write(json.dumps(entry, ensure_ascii=False) + "\n")
