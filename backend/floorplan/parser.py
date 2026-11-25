"""Floor-plan upload handling (stub for Phase 5).

Handles file validation and extraction for PNG/JPG/PDF uploads.
Gemini vision interpretation is wired in the API layer.
"""

from __future__ import annotations

import os
from pathlib import Path
from typing import Tuple

ALLOWED_IMAGE = {".png", ".jpg", ".jpeg"}
ALLOWED_PDF = {".pdf"}
MAX_UPLOAD_BYTES = 25 * 1024 * 1024  # 25 MB


class FloorplanError(Exception):
    pass


def validate_upload(filename: str, data: bytes) -> Tuple[str, str]:
    """Validate an uploaded floor-plan file. Returns (mime_type, ext)."""
    if len(data) > MAX_UPLOAD_BYTES:
        raise FloorplanError("File too large (max 25 MB).")
    ext = Path(filename).suffix.lower()
    if ext in ALLOWED_IMAGE:
        mime = {
            ".png": "image/png",
            ".jpg": "image/jpeg",
            ".jpeg": "image/jpeg",
        }[ext]
        return mime, ext
    if ext in ALLOWED_PDF:
        return "application/pdf", ext
    raise FloorplanError(
        "Unsupported file type. Upload PNG, JPG/JPEG, or PDF."
    )


def extract_pdf_pages(data: bytes) -> list[bytes]:
    """Extract page images from a PDF (stub; returns the raw PDF as one entry)."""
    # Phase 5 will integrate pdf2image/PyMuPDF here.
    return [data]
