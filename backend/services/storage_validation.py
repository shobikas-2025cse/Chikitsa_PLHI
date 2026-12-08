"""Strict file upload validation using magic bytes, size caps, and safe filenames."""

from __future__ import annotations

import hashlib
import re
import uuid
from dataclasses import dataclass

from fastapi import HTTPException, status

ALLOWED_MIME_TO_EXT = {
    "image/jpeg": "jpg",
    "image/png": "png",
    "application/pdf": "pdf",
}

_SAFE_FILENAME_RE = re.compile(r"[^A-Za-z0-9._-]")


@dataclass(frozen=True)
class ValidatedUpload:
    """Validated file metadata ready for private object storage."""

    sanitized_filename: str
    storage_path: str
    mime_type: str
    byte_size: int
    sha256_hex: str


def detect_magic_mime(payload: bytes) -> str | None:
    """Identify JPEG, PNG, or PDF solely from leading file signature bytes."""
    if payload.startswith(b"\xff\xd8\xff"):
        return "image/jpeg"
    if payload.startswith(b"\x89PNG\r\n\x1a\n"):
        return "image/png"
    if payload.startswith(b"%PDF-"):
        return "application/pdf"
    return None


def sanitize_filename(original_name: str | None) -> str:
    """Strip path traversal and unsafe characters from user-supplied filename."""
    base = (original_name or "document").replace("\\", "/").split("/")[-1].strip()
    cleaned = _SAFE_FILENAME_RE.sub("_", base).lstrip(".")
    if not cleaned:
        cleaned = "document"
    return cleaned[:120]


def validate_upload_bytes(
    *,
    payload: bytes,
    declared_content_type: str | None,
    original_filename: str | None,
    owner_user_id: str,
    max_bytes: int,
) -> ValidatedUpload:
    """Validate uploaded file bytes against size, magic signature, and MIME rules."""
    if not payload:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Uploaded file is empty.",
        )
    if len(payload) > max_bytes:
        raise HTTPException(
            status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
            detail=f"File exceeds maximum allowed size of {max_bytes // (1024 * 1024)} MB.",
        )

    detected_mime = detect_magic_mime(payload)
    if detected_mime is None or detected_mime not in ALLOWED_MIME_TO_EXT:
        raise HTTPException(
            status_code=status.HTTP_415_UNSUPPORTED_MEDIA_TYPE,
            detail="Only valid JPEG, PNG, and PDF files are permitted.",
        )

    normalized_declared = (declared_content_type or "").split(";")[0].strip().lower()
    if (
        normalized_declared
        and normalized_declared not in {detected_mime, "application/octet-stream"}
        and not (detected_mime == "image/jpeg" and normalized_declared == "image/jpg")
    ):
        raise HTTPException(
            status_code=status.HTTP_415_UNSUPPORTED_MEDIA_TYPE,
            detail="Declared file content type does not match actual file signature.",
        )

    ext = ALLOWED_MIME_TO_EXT[detected_mime]
    sanitized = sanitize_filename(original_filename)
    storage_path = f"{owner_user_id}/{uuid.uuid4()}.{ext}"
    digest = hashlib.sha256(payload).hexdigest()

    return ValidatedUpload(
        sanitized_filename=sanitized,
        storage_path=storage_path,
        mime_type=detected_mime,
        byte_size=len(payload),
        sha256_hex=digest,
    )
