"""Local OCR reduces label ambiguity without becoming the geometry authority."""

from __future__ import annotations

import io
import shutil

from PIL import Image, ImageDraw, ImageFont

from backend.floorplan.ocr import _clean_label, _dimensions, extract_hints


def _png(image: Image.Image) -> bytes:
    buffer = io.BytesIO()
    image.save(buffer, format="PNG")
    return buffer.getvalue()


def test_common_room_abbreviations_are_canonicalised():
    assert _clean_label("KIT") == "KITCHEN"
    assert _clean_label("BED RM") == "BEDROOM"
    assert _clean_label("VERANDA") == "VERANDAH"
    assert _clean_label("GROUND FLOOR PLAN") is None


def test_dimension_strings_are_normalised_to_metres():
    found = {item["text"]: item["metres"] for item in _dimensions(
        "12'-6\" 3800 mm 3.6 m 15 ft"
    )}
    assert abs(found["12'-6\""] - 3.81) < 0.01
    assert abs(found["3800 mm"] - 3.8) < 0.01
    assert found["3.6 m"] == 3.6
    assert abs(found["15 ft"] - 4.572) < 0.01


def test_tesseract_hints_are_returned_as_evidence():
    if not shutil.which("tesseract"):
        return  # OCR is optional; the vision chain still works without it
    image = Image.new("RGB", (900, 300), "white")
    try:
        font = ImageFont.truetype("/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf", 64)
    except OSError:
        font = None
    ImageDraw.Draw(image).text((60, 90), "KITCHEN", fill="black", font=font)

    hints = extract_hints(_png(image), "image/png")

    assert "KITCHEN" in hints["labels"]
    assert hints["confidence"] > 50
    assert hints["needs_review"] is False
