# worker/celery_app.py

from celery import Celery
from celery.signals import after_setup_logger, after_setup_task_logger, setup_logging, worker_process_init
from packages.core.config import settings
from packages.core.audit.logging_config import configure_celery_logging, quiet_celery_lifecycle_loggers

import packages.db.base

configure_celery_logging()


@setup_logging.connect
def _configure_worker_logging(*args, **kwargs):
    configure_celery_logging()


@worker_process_init.connect
def _configure_worker_process_logging(*args, **kwargs):
    configure_celery_logging()


@after_setup_logger.connect
def _quiet_worker_lifecycle_logging(*args, **kwargs):
    quiet_celery_lifecycle_loggers()


@after_setup_task_logger.connect
def _quiet_task_lifecycle_logging(*args, **kwargs):
    quiet_celery_lifecycle_loggers()


celery_app = Celery(
    "worker",
    broker=settings.CELERY_BROKER_URL,
    backend=settings.CELERY_BACKEND_URL,
    include=[
        "worker.tasks.check_new_signals",
        "worker.tasks.analyze_segment",
        "worker.tasks.finalize_analysis",
        "worker.tasks.complete_session",
        "worker.tasks.mark_session_timeout",
        "worker.tasks.terminate_session_by_timeout",
        "worker.tasks.auto_recovery",
        "worker.tasks.retry_s3_migration",
        "worker.tasks.send_sms",
    ],
)

celery_app.conf.worker_hijack_root_logger = False
celery_app.conf.worker_redirect_stdouts_level = "WARNING"
celery_app.conf.beat_schedule = {
    "check-new-signals": {
        "task": "worker.tasks.check_new_signals",
        "schedule": 0.2,
    },
}
celery_app.conf.timezone = "UTC"

celery_app.conf.task_default_queue = "celery"

celery = celery_app   # celery CLI 자동 탐지용
