"""主入口：启动仪表盘 + 调度器。"""
import logging

import uvicorn

from src.app import app
from src.scheduler import start_scheduler
from src.utils.config import get

logging.basicConfig(level=logging.INFO)

if __name__ == "__main__":
    start_scheduler()
    uvicorn.run(
        app,
        host=get("DASHBOARD_HOST", "127.0.0.1"),
        port=int(get("DASHBOARD_PORT", "5055")),  # 5000 被 macOS AirPlay 占用
    )
