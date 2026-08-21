"""Upload safety checks applied before any signed URL is handed out."""

from __future__ import annotations

import os
import re

from django.conf import settings

from apps.common.exceptions import FormValidationError
from apps.documents.constants import (
    ALLOWED_CONTENT_TYPES,
    BLOCKED_EXTENSIONS,
    MAX_FILENAME_LENGTH,
)

UNSAFE_CHARS = re.compile(r"[^A-Za-z0-9._ \-()]")


def sanitise_filename(filename: str) -> str:
    """Strip directory components and anything that could confuse a filesystem or header."""
    base = os.path.basename(str(filename or "").replace("\\", "/")).strip()
    base = UNSAFE_CHARS.sub("_", base)
    base = base.lstrip(".") or "upload"
    return base[:MAX_FILENAME_LENGTH]


def safe_extension(filename: str) -> str:
    _, extension = os.path.splitext(sanitise_filename(filename))
    extension = extension.lower()
    if not extension or len(extension) > 10 or extension in BLOCKED_EXTENSIONS:
        return ""
    return extension


def validate_upload(*, filename: str, content_type: str, size_bytes: int) -> tuple[str, str]:
    """Validate an upload request. Returns the sanitised (filename, content_type)."""
    errors: dict[str, list[str]] = {}

    clean_name = sanitise_filename(filename)
    extension = os.path.splitext(clean_name)[1].lower()
    content_type = (content_type or "").split(";")[0].strip().lower()

    if extension in BLOCKED_EXTENSIONS:
        errors["filename"] = ["That file type is not allowed."]

    allowed_extensions = ALLOWED_CONTENT_TYPES.get(content_type)
    if allowed_extensions is None:
        errors["content_type"] = ["That file type is not allowed."]
    elif extension and extension not in allowed_extensions:
        errors["filename"] = ["The file extension does not match its type."]

    ceiling = settings.MAX_UPLOAD_SIZE_MB * 1024 * 1024
    if size_bytes <= 0:
        errors["size_bytes"] = ["The file appears to be empty."]
    elif size_bytes > ceiling:
        errors["size_bytes"] = [f"Files must be {settings.MAX_UPLOAD_SIZE_MB}MB or smaller."]

    if errors:
        raise FormValidationError("This file cannot be uploaded.", fields=errors)

    return clean_name, content_type
