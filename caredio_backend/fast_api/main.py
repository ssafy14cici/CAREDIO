
# api/main.py
import os
import structlog
import time
import uuid
from datetime import datetime, timezone
from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware


from packages.core.config import settings
from packages.core.audit.logging_config import configure_logging


# DB 임포트 명시
import packages.db.base


# 실체 API 처리 router 연결
from .api.v1.routers import router_v1



configure_logging()
log = structlog.get_logger("app")



# 시작 로그
log.info(
    "fast-api_start",
    service_name="fastapi-server",
    version=getattr(settings, "PROJECT_VERSION", "unknown"),
    env=settings.APP_ENV
)



app = FastAPI(
    title=settings.PROJECT_NAME,
    description=f"{settings.PROJECT_NAME} FastAPI 서버",
    version=settings.PROJECT_VERSION,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_allowed_origins,
    allow_credentials=False,
    allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"],
    allow_headers=["Authorization", "Content-Type", "X-Request-ID"],
)



@app.middleware("http")
async def access_logger(request: Request, call_next):
    start = time.perf_counter()
    request.state.received_at = datetime.now(timezone.utc)
    request_id = request.headers.get("X-Request-ID", str(uuid.uuid4()))
    task_id = request.headers.get("X-Task-ID", str(uuid.uuid4()))
    request.state.request_id = request_id
    request.state.task_id = task_id

    # 공통 컨텍스트 바인딩
    structlog.contextvars.bind_contextvars(
        request_id=request_id,
        task_id=task_id,
        method=request.method,
        path=request.url.path,
        service_name="fastapi-server",
        env=settings.APP_ENV,
        version=getattr(settings, "PROJECT_VERSION", "1.1.0"),
    )

    try:
        response = await call_next(request)
        elapsed_ms = round((time.perf_counter() - start) * 1000, 2)

        structlog.get_logger("http").info(
            "http_access",
            status=response.status_code,
            client_ip=request.client.host if request.client else None,
            latency_ms=elapsed_ms,
        )
        return response

    except Exception as ex:
        elapsed_ms = round((time.perf_counter() - start) * 1000, 2)

        structlog.get_logger("http").exception(
            "http_access",
            status=500,
            client_ip=request.client.host if request.client else None,
            latency_ms=elapsed_ms,
            error_type=ex.__class__.__name__,
            error_message=str(ex),
        )
        raise

    finally:
        structlog.contextvars.clear_contextvars()


# X-Frame-Options, CSP, X-Content-Type-Options, Referrer-Policy, Permissions-Policy,
# HSTS는 운영 Nginx에서 처리 — FastAPI 레벨에서 중복 설정하지 않음.
# API 응답의 캐시 방지는 Nginx 설정에 없으므로 백엔드에서 책임진다.
_API_CACHE_HEADERS: dict[str, str] = {
    "Cache-Control": "no-store",
    "Pragma": "no-cache",
    "Expires": "0",
}


@app.middleware("http")
async def security_headers_middleware(request: Request, call_next):
    response = await call_next(request)
    if request.url.path.startswith("/api/"):
        for header, value in _API_CACHE_HEADERS.items():
            response.headers[header] = value
    return response


app.include_router(router_v1, prefix="/api/v1")     # preictal



@app.get("/", include_in_schema=False)
async def root():
    structlog.get_logger("health").info("root")
    return {"message": "Fastapi server is running"}


