"""S3 compatible private object storage.

The browser never receives long-lived credentials. Uploads go straight to the bucket with
a short-lived signed PUT that the backend only issues after an authorisation check, and
downloads use an equally short-lived signed GET.
"""

from __future__ import annotations

import logging
import uuid
from dataclasses import dataclass
from functools import lru_cache

from django.conf import settings

logger = logging.getLogger("ashflow.documents")


class StorageError(RuntimeError):
    """Raised when object storage is unreachable or rejects an operation."""


@dataclass(frozen=True)
class PresignedUpload:
    url: str
    method: str
    headers: dict[str, str]
    storage_key: str
    expires_in: int


@lru_cache(maxsize=1)
def get_client():
    """Boto3 S3 client. Cached because client construction is comparatively expensive."""
    import boto3
    from botocore.config import Config

    return boto3.client(
        "s3",
        region_name=settings.AWS_REGION,
        endpoint_url=settings.AWS_S3_ENDPOINT_URL,
        aws_access_key_id=settings.AWS_ACCESS_KEY_ID,
        aws_secret_access_key=settings.AWS_SECRET_ACCESS_KEY,
        config=Config(
            signature_version="s3v4",
            s3={"addressing_style": settings.AWS_S3_ADDRESSING_STYLE},
            retries={"max_attempts": 3, "mode": "standard"},
        ),
    )


@lru_cache(maxsize=1)
def get_public_client():
    """Client whose endpoint is reachable from the browser.

    With MinIO in Docker the backend talks to `http://minio:9000` while the browser must
    use `http://localhost:9000`; signed URLs have to be generated against the browser
    visible host or the signature will not match.
    """
    if not settings.AWS_S3_PUBLIC_ENDPOINT_URL:
        return get_client()

    import boto3
    from botocore.config import Config

    return boto3.client(
        "s3",
        region_name=settings.AWS_REGION,
        endpoint_url=settings.AWS_S3_PUBLIC_ENDPOINT_URL,
        aws_access_key_id=settings.AWS_ACCESS_KEY_ID,
        aws_secret_access_key=settings.AWS_SECRET_ACCESS_KEY,
        config=Config(
            signature_version="s3v4",
            s3={"addressing_style": settings.AWS_S3_ADDRESSING_STYLE},
            retries={"max_attempts": 3, "mode": "standard"},
        ),
    )


def build_storage_key(*, organization_id, patient_id, filename: str) -> str:
    """Keys are namespaced per tenant so a mis-scoped read is obvious in the bucket."""
    from apps.documents.utils import safe_extension

    return (
        f"organizations/{organization_id}/patients/{patient_id or 'unassigned'}/"
        f"{uuid.uuid4().hex}{safe_extension(filename)}"
    )


def presign_upload(*, storage_key: str, content_type: str, max_bytes: int) -> PresignedUpload:
    try:
        url = get_public_client().generate_presigned_url(
            "put_object",
            Params={
                "Bucket": settings.AWS_STORAGE_BUCKET_NAME,
                "Key": storage_key,
                "ContentType": content_type,
            },
            ExpiresIn=settings.UPLOAD_URL_TTL_SECONDS,
        )
    except Exception as exc:  # noqa: BLE001 - surfaced as a clean API error
        logger.exception("Failed to presign upload")
        raise StorageError("File storage is unavailable. Please try again.") from exc

    return PresignedUpload(
        url=url,
        method="PUT",
        headers={"Content-Type": content_type},
        storage_key=storage_key,
        expires_in=settings.UPLOAD_URL_TTL_SECONDS,
    )


def presign_download(*, storage_key: str, filename: str) -> str:
    try:
        return get_public_client().generate_presigned_url(
            "get_object",
            Params={
                "Bucket": settings.AWS_STORAGE_BUCKET_NAME,
                "Key": storage_key,
                "ResponseContentDisposition": f'attachment; filename="{filename}"',
            },
            ExpiresIn=settings.DOWNLOAD_URL_TTL_SECONDS,
        )
    except Exception as exc:  # noqa: BLE001
        logger.exception("Failed to presign download")
        raise StorageError("File storage is unavailable. Please try again.") from exc


def head_object(storage_key: str) -> dict | None:
    """Confirm the object actually landed in the bucket and read its true size."""
    try:
        response = get_client().head_object(
            Bucket=settings.AWS_STORAGE_BUCKET_NAME, Key=storage_key
        )
    except Exception:  # noqa: BLE001 - a missing object is an expected outcome
        return None
    return {
        "size_bytes": int(response.get("ContentLength", 0)),
        "content_type": response.get("ContentType", ""),
        "etag": str(response.get("ETag", "")).strip('"'),
    }


def delete_object(storage_key: str) -> bool:
    try:
        get_client().delete_object(Bucket=settings.AWS_STORAGE_BUCKET_NAME, Key=storage_key)
    except Exception:  # noqa: BLE001
        logger.exception("Failed to delete object %s", storage_key)
        return False
    return True
