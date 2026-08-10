"""APScheduler 调度器：每天 8:00 跑 pipeline。"""
import logging

from apscheduler.schedulers.background import BackgroundScheduler

from src.pipeline import run_pipeline
from src.utils.config import get

logger = logging.getLogger(__name__)


def daily_job():
    logger.info("开始每日 pipeline...")
    try:
        result = run_pipeline()
        logger.info(
            f"pipeline 完成: {result['date']} {len(result.get('platforms', []))} 平台"
        )
    except Exception as e:
        logger.exception(f"pipeline 失败: {e}")


def start_scheduler():
    scheduler = BackgroundScheduler()
    scheduler.add_job(
        daily_job,
        "cron",
        hour=int(get("DAILY_RUN_HOUR", "8")),
        minute=int(get("DAILY_RUN_MINUTE", "0")),
    )
    scheduler.start()
    logger.info("调度器已启动")
    return scheduler
