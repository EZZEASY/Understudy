"""S3 operations for screenshots and event logs."""

from __future__ import annotations

import json
from typing import Any

import boto3

from backend.config import settings

_s3 = boto3.client("s3", region_name=settings.aws_region)


def upload_json(key: str, data: Any) -> str:
    """Upload a JSON-serializable object. Returns the S3 key."""
    _s3.put_object(
        Bucket=settings.s3_bucket,
        Key=key,
        Body=json.dumps(data, default=str),
        ContentType="application/json",
    )
    return key


def upload_screenshot(key: str, png_bytes: bytes) -> str:
    """Upload a PNG screenshot. Returns the S3 key."""
    _s3.put_object(
        Bucket=settings.s3_bucket,
        Key=key,
        Body=png_bytes,
        ContentType="image/png",
    )
    return key


def presigned_url(key: str, expires_in: int = 3600) -> str:
    """Generate a presigned GET URL."""
    return _s3.generate_presigned_url(
        "get_object",
        Params={"Bucket": settings.s3_bucket, "Key": key},
        ExpiresIn=expires_in,
    )


def download_bytes(key: str) -> bytes:
    resp = _s3.get_object(Bucket=settings.s3_bucket, Key=key)
    return resp["Body"].read()
