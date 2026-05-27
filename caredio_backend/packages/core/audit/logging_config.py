import logging
import os
import sys
import time
from logging.handlers import TimedRotatingFileHandler

import structlog


class DailyFileHandler(TimedRotatingFileHandler):
    def __init__(self, log_dir: str, filename_getter=None, **kwargs):
        self.log_dir = log_dir
        self.filename_getter = filename_getter
        super().__init__(filename=self._dated_filename(), **kwargs)

    def _dated_filename(self) -> str:
        if self.filename_getter is None:
            from packages.core.audit.log_helper import get_today_log_filename

            filename = get_today_log_filename()
        else:
            filename = self.filename_getter()
        return os.path.join(self.log_dir, filename)

    def doRollover(self):
        if self.stream:
            self.stream.close()
            self.stream = None

        self.baseFilename = self._dated_filename()
        self.stream = self._open()
        self.rolloverAt = self.computeRollover(int(time.time()))


def configure_logging() -> None:
    _configure_structlog_file_logging(
        log_dir=_configured_log_dir("ACCESS_LOG_DIR", "access"),
    )


def configure_celery_logging() -> None:
    from packages.core.audit.log_helper import get_today_celery_log_filename

    _configure_structlog_file_logging(
        log_dir=_configured_log_dir("CELERY_LOG_DIR", "celery"),
        filename_getter=get_today_celery_log_filename,
        quiet_celery_lifecycle=True,
        log_format_override="json",
    )


def _configured_log_dir(env_name: str, kind: str) -> str:
    configured = os.getenv(env_name)
    if os.getenv("APP_ENV", "dev").lower() == "prod" and (not configured or configured.replace("\\", "/").startswith("./storage/log")):
        return _default_log_dir(kind)
    return configured or _default_log_dir(kind)


def _default_log_dir(kind: str) -> str:
    if os.getenv("APP_ENV", "dev").lower() == "prod":
        return os.path.join(os.getenv("NFS_MOUNT_PATH", "./storage/ecg-raw"), "log", kind)
    return os.path.join("./storage/log", kind)


def quiet_celery_lifecycle_loggers() -> None:
    for logger_name in (
        "celery",
        "celery.app.trace",
        "celery.beat",
        "celery.redirected",
        "celery.task",
        "celery.worker",
        "celery.worker.request",
        "celery.worker.strategy",
        "kombu",
    ):
        logging.getLogger(logger_name).setLevel(logging.WARNING)


def _configure_structlog_file_logging(
    log_dir: str,
    filename_getter=None,
    quiet_celery_lifecycle: bool = False,
    log_format_override: str | None = None,
) -> None:
    log_level_name = os.getenv("LOG_LEVEL", "INFO").upper()
    log_level = getattr(logging, log_level_name, logging.INFO)
    log_format = (log_format_override or os.getenv("LOG_FORMAT", "json")).lower()

    common_pre_chain = [
        structlog.processors.TimeStamper(fmt="%Y-%m-%dT%H:%M:%S.%fZ", utc=True),
        structlog.stdlib.add_log_level,
    ]

    console_handler = logging.StreamHandler(sys.stdout)
    if log_format == "dev":
        console_formatter = structlog.stdlib.ProcessorFormatter(
            processor=structlog.dev.ConsoleRenderer(),
            foreign_pre_chain=common_pre_chain,
        )
    else:
        console_formatter = structlog.stdlib.ProcessorFormatter(
            processor=structlog.processors.JSONRenderer(),
            foreign_pre_chain=common_pre_chain,
        )
    console_handler.setFormatter(console_formatter)

    os.makedirs(log_dir, exist_ok=True)
    file_handler = DailyFileHandler(
        log_dir=log_dir,
        filename_getter=filename_getter,
        when="midnight",
        interval=1,
        backupCount=0,
        encoding="utf-8",
        utc=True,
    )
    file_handler.setFormatter(
        structlog.stdlib.ProcessorFormatter(
            processor=structlog.processors.JSONRenderer(),
            foreign_pre_chain=common_pre_chain,
        )
    )
    file_handler.setLevel(logging.INFO)

    root = logging.getLogger()
    root.handlers.clear()
    root.addHandler(console_handler)
    root.addHandler(file_handler)
    root.setLevel(log_level)

    if quiet_celery_lifecycle:
        quiet_celery_lifecycle_loggers()

    structlog.configure(
        processors=[
            structlog.contextvars.merge_contextvars,
            structlog.stdlib.add_log_level,
            structlog.processors.TimeStamper(fmt="%Y-%m-%dT%H:%M:%S.%fZ", utc=True),
            structlog.processors.EventRenamer("message"),
            structlog.stdlib.ProcessorFormatter.wrap_for_formatter,
        ],
        logger_factory=structlog.stdlib.LoggerFactory(),
        wrapper_class=structlog.stdlib.BoundLogger,
        cache_logger_on_first_use=True,
    )
