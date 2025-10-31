from celery import Celery
from celery.schedules import crontab
from celery.signals import after_setup_logger, after_setup_task_logger

from src.common.configs.settings import get_settings
from src.common.handlers.log_handler import setup_logging

settings = get_settings()

# Initialize Celery
celery_app = Celery(
    "trading_assistant",
    broker=settings.redis_url,
    backend=settings.redis_url,
)

# Celery configuration
celery_app.conf.update(
    task_serializer="json",
    accept_content=["json"],
    result_serializer="json",
    timezone="UTC",
    enable_utc=True,
    task_track_started=True,
    task_time_limit=30 * 60,  # 30 minutes
    task_soft_time_limit=25 * 60,  # 25 minutes
    beat_dburi=settings.mysql_url,
    beat_schema=None,
)

# Celery Beat schedule - trigger trade action every 5 minutes
celery_app.conf.beat_schedule = {
    "execute-trade-every-5-minutes": {
        "task": "workers.tasks.execute_trade",
        "schedule": crontab(minute="*/5"),  # Every 5 minutes÷
    },
}


# Setup Loguru for Celery workers
@after_setup_logger.connect
def setup_celery_logger(**kwargs):
    """Replace Celery logger with Loguru"""
    setup_logging(
        app=None,
        log_level="INFO",
        log_file=None,
        json_logs=False,
    )


@after_setup_task_logger.connect
def setup_celery_task_logger(**kwargs):
    """Replace Celery task logger with Loguru"""
    setup_logging(
        app=None,
        log_level="INFO",
        log_file=None,
        json_logs=False,
    )


# Auto-discover tasks
celery_app.autodiscover_tasks(["workers"])
