import pytest
import structlog


@pytest.fixture(autouse=True)
def disable_structlog_cache():
    """Disable structlog's logger cache so capture_logs() intercepts all loggers."""
    structlog.configure(cache_logger_on_first_use=False)
    yield
    structlog.configure(cache_logger_on_first_use=True)
