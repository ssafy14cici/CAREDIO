# packages/core/s3_client.py

import boto3
from botocore.config import Config
from packages.core.config import settings

_s3_client = None


def get_s3_client():
    """S3 클라이언트 싱글톤. 커스텀 endpoint는 반드시 https:// 사용."""
    global _s3_client

    if _s3_client is None:
        endpoint_url = settings.S3_ENDPOINT_URL or None

        if endpoint_url and not endpoint_url.startswith("https://"):
            raise ValueError(
                f"S3_ENDPOINT_URL must use https:// for TLS (got: {endpoint_url!r}). "
                "Set S3_ENDPOINT_URL=https://... or leave empty for AWS S3."
            )

        _s3_client = boto3.client(
            "s3",
            endpoint_url=endpoint_url,
            region_name=settings.S3_REGION,
            aws_access_key_id=settings.AWS_ACCESS_KEY_ID,
            aws_secret_access_key=settings.AWS_SECRET_ACCESS_KEY,
            config=Config(
                signature_version="s3v4",
                retries={"max_attempts": 3, "mode": "standard"},
                request_checksum_calculation="when_required",
                response_checksum_validation="when_required",

            ),
        )
    return _s3_client