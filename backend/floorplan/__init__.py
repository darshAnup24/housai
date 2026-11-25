"""Floor-plan upload, normalisation and local evidence extraction."""

from backend.floorplan.ocr import extract_hints  # noqa: F401
from backend.floorplan.parser import FloorplanError, extract_pdf_pages, validate_upload  # noqa: F401
from backend.floorplan.preprocess import prepare_vision_artifact, prepare_vision_image  # noqa: F401

__all__ = [
    "validate_upload",
    "extract_pdf_pages",
    "extract_hints",
    "prepare_vision_artifact",
    "prepare_vision_image",
    "FloorplanError",
]
