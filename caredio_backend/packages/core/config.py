# config.py

from typing import Literal
from pathlib import Path
from pydantic_settings import BaseSettings, SettingsConfigDict


BASE_DIR = Path(__file__).resolve().parents[2]


class Settings(BaseSettings):
    """
    프로젝트 설정값 관리 클래스
    .env 파일 또는 환경 변수로부터 값을 읽어옵니다.
    """

    model_config = SettingsConfigDict(env_file=BASE_DIR / ".env", env_file_encoding="utf-8", extra="ignore")

    # 1. 프로젝트 기본 설정
    PROJECT_NAME: str = "OceansBio Preictal Prediction"
    PROJECT_VERSION: str = "1.0"
    APP_ENV: Literal["dev", "prod"]
    LOG_FORMAT: str
    CORS_ALLOWED_ORIGINS: str = ""

    # 2. DB 설정 (.env 필수)
    DB_HOST: str
    DB_PORT: int
    DB_USER: str | None = None
    DB_PASSWORD: str | None = None
    APP_DB_NAME: str
    AUDIT_DB_NAME: str
    APP_DB_USER: str | None = None
    APP_DB_PASSWORD: str | None = None
    AUDIT_DB_HOST: str | None = None
    AUDIT_DB_PORT: int | None = None
    AUDIT_DB_USER: str | None = None
    AUDIT_DB_PASSWORD: str | None = None
    DB_CA_CERT_PATH: str = ""
    DB_SSL_MODE: str | None = None
    CA_CERT_PATH: str = ""   # 빈 문자열이면 sslmode=disable

    # 3. REDIS 설정
    REDIS_HOST: str
    REDIS_PORT: int
    REDIS_CACHE_EXPIRATION_SECONDS: int = 3600    # 1시간으로 설정

    # 4. Celery 메시지 큐 설정
    ECG_SEGMENT_DIR: str        # 10초 단위 raw 세그먼트 (.csv)
    ECG_PREPROCESS_DIR: str     # 전처리(cleaned) 결과 (.npy)
    ECG_MERGE_DIR: str          # 병합(merged) 결과 전용

    # 5. Keycloak 설정
    KEYCLOAK_BASE_URL: str = ""
    KEYCLOAK_REALM: str = ""
    KEYCLOAK_ISSUER_URL: str
    KEYCLOAK_JWKS_URL: str
    KEYCLOAK_JWKS_CACHE_TTL_SECONDS: int = 3600
    KEYCLOAK_AUDIENCE: str = "oceansbio-backend"
    KEYCLOAK_WINDOWS_CLIENT_ID: str = ""
    KEYCLOAK_ANDROID_CLIENT_ID: str = ""
    KEYCLOAK_BACKEND_CLIENT_ID: str = ""

    # 6. SMS settings
    SMS_ENABLED: bool = False
    SMS_PROVIDER: Literal["solapi"] = "solapi"
    SMS_API_KEY: str = ""
    SMS_API_SECRET: str = ""
    SMS_FROM_NUMBER: str = ""
    SMS_SOLAPI_BASE_URL: str = "https://api.solapi.com"
    ALERT_PAGE_BASE_URL: str = "http://localhost:5500"

    # ── S3 설정 ──────────────────────────────────────────────
    S3_ENDPOINT_URL: str = ""        # 비어있으면 AWS 정식 S3
    S3_REGION: str = "ap-southeast-2"
    AWS_DEFAULT_REGION: str = "ap-southeast-2"
    
    AWS_ACCESS_KEY_ID: str
    AWS_SECRET_ACCESS_KEY: str
    
    S3_BUCKET_NAME: str
    S3_LOCAL_DIR: str = "./storage/s3"
    S3_PREFIX_RAW: str = "ecg/raw"
    S3_PREFIX_PREPROCESSED: str = "ecg/preprocessed"
    S3_PREFIX_MERGED: str = "ecg/merged"

    # DB_HOST와 DB_PORT를 조합하여 DATABASE_URL을 동적으로 생성
    # 개발/테스트 단계라면: sslmode=verify-ca 또는 sslmode=require를 먼저 시도 (정식 인증서 도입 전까지는요!)
    @property
    def _ssl_params(self) -> str:
        ssl_mode = self.DB_SSL_MODE or ("verify-ca" if (self.DB_CA_CERT_PATH or self.CA_CERT_PATH) else "disable")
        cert_path = self.DB_CA_CERT_PATH or self.CA_CERT_PATH
        if not cert_path:
            return f"sslmode={ssl_mode}"
        return f"sslmode={ssl_mode}&sslrootcert={cert_path}"

    @property
    def DATABASE_URL(self) -> str:
        user = self.APP_DB_USER or self.DB_USER
        password = self.APP_DB_PASSWORD if self.APP_DB_PASSWORD is not None else self.DB_PASSWORD
        return f"postgresql+psycopg2://{user}:{password}@{self.DB_HOST}:{self.DB_PORT}/{self.APP_DB_NAME}?{self._ssl_params}"

    # audit_log 접속
    @property
    def AUDIT_URL(self) -> str:
        host = self.AUDIT_DB_HOST or self.DB_HOST
        port = self.AUDIT_DB_PORT or self.DB_PORT
        user = self.AUDIT_DB_USER or self.DB_USER
        password = self.AUDIT_DB_PASSWORD if self.AUDIT_DB_PASSWORD is not None else self.DB_PASSWORD
        return f"postgresql+psycopg2://{user}:{password}@{host}:{port}/{self.AUDIT_DB_NAME}?{self._ssl_params}"


    @property
    def cors_allowed_origins(self) -> list[str]:
        return [
            origin.strip()
            for origin in self.CORS_ALLOWED_ORIGINS.split(",")
            if origin.strip()
        ]


    @property
    def REDIS_URL(self) -> str:
        return f"redis://{self.REDIS_HOST}:{self.REDIS_PORT}"

    @property
    def CELERY_BROKER_URL(self) -> str:
        # 0: Broker 전용
        return f"{self.REDIS_URL}/0"

    @property
    def CELERY_BACKEND_URL(self) -> str:
        # 1: Backend 전용
        # 2~15: 구분하여 작업 가능. 같은 DB에서 key:value로도 구분 가능
        return f"{self.REDIS_URL}/1"

    # -----------------------------------------------------------
    # 5. AI 설정
    TARGET_FS: int = 250             ## 목표 샘플링 주파수
    STRIDE_HRV: int = 10    # 10초 간격
    STRIDE_PRED: int = 1    # 1칸 간격


    # -----------------------------------------------------------
    GPU_NO: str = '1'
    MODULE_PATH: str = 'worker.ai.processing.preictal'

    WINDOW_HRV: int = 30            # (60 * 5분)초 윈도우
    WINDOW_PRED: int = 30         # (1분에 6개 * 5분) 윈도우


    # -----------------------------------------------------------


settings = Settings()



