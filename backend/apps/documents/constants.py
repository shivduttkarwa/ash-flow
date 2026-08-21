"""Document states and upload safety rules."""

from __future__ import annotations

from django.db import models


class DocumentStatus(models.TextChoices):
    PENDING = "PENDING", "Awaiting upload"
    AVAILABLE = "AVAILABLE", "Available"
    DELETED = "DELETED", "Deleted"


#: Only these content types may be uploaded. Anything executable is rejected outright.
ALLOWED_CONTENT_TYPES = {
    "image/jpeg": (".jpg", ".jpeg"),
    "image/png": (".png",),
    "image/heic": (".heic",),
    "image/webp": (".webp",),
    "application/pdf": (".pdf",),
    "text/plain": (".txt",),
    "application/msword": (".doc",),
    "application/vnd.openxmlformats-officedocument.wordprocessingml.document": (".docx",),
    "application/vnd.ms-excel": (".xls",),
    "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet": (".xlsx",),
}

BLOCKED_EXTENSIONS = {
    ".exe",
    ".dll",
    ".bat",
    ".cmd",
    ".com",
    ".sh",
    ".ps1",
    ".js",
    ".jar",
    ".msi",
    ".scr",
    ".vbs",
    ".php",
    ".py",
    ".rb",
    ".html",
    ".htm",
    ".svg",
}

MAX_FILENAME_LENGTH = 180
PENDING_UPLOAD_TTL_HOURS = 24
