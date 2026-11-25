"""Uploaded drawings are normalised locally before vision inference."""

from __future__ import annotations

import io
import shutil

from PIL import Image, ImageDraw

from backend.floorplan.analysis import analyse_image_bytes
from backend.floorplan.preprocess import prepare_vision_artifact, prepare_vision_image


def _png(image: Image.Image) -> bytes:
    buffer = io.BytesIO()
    image.save(buffer, format="PNG")
    return buffer.getvalue()


def test_large_scan_is_resized_to_a_stable_vision_size():
    image = Image.new("RGB", (3000, 1500), "white")
    draw = ImageDraw.Draw(image)
    draw.rectangle([200, 200, 2800, 1300], outline="black", width=6)

    data, mime, notes = prepare_vision_image(_png(image), "image/png")

    assert mime in ("image/png", "image/jpeg")
    with Image.open(io.BytesIO(data)) as result:
        assert max(result.size) <= 2048
        assert result.size[0] > result.size[1]
    assert any("normalised upload" in note for note in notes)


def test_exif_rotation_is_applied_before_inference():
    image = Image.new("RGB", (800, 400), "white")
    exif = Image.Exif()
    exif[274] = 6  # rotate 90° clockwise for display
    buffer = io.BytesIO()
    image.save(buffer, format="JPEG", exif=exif.tobytes())

    data, mime, _notes = prepare_vision_image(buffer.getvalue(), "image/jpeg")

    assert mime == "image/jpeg"
    with Image.open(io.BytesIO(data)) as result:
        assert result.width < result.height


def test_pdf_upload_is_rasterised_to_an_image():
    if not shutil.which("pdftoppm"):
        return  # poppler is optional; the provider chain handles raw PDFs
    image = Image.new("RGB", (1000, 700), "white")
    ImageDraw.Draw(image).rectangle([100, 100, 900, 600], outline="black", width=4)
    buffer = io.BytesIO()
    image.save(buffer, format="PDF")

    data, mime, _notes = prepare_vision_image(buffer.getvalue(), "application/pdf")

    assert mime == "image/jpeg"
    with Image.open(io.BytesIO(data)) as result:
        assert result.width > 0 and result.height > 0


def test_faint_scan_is_contrast_lifted():
    image = Image.new("RGB", (900, 600), (252, 252, 252))
    draw = ImageDraw.Draw(image)
    for x in range(100, 800, 100):
        draw.line((x, 80, x, 520), fill=(225, 225, 225), width=4)
    for y in range(80, 521, 100):
        draw.line((100, y, 800, y), fill=(225, 225, 225), width=4)

    analysis = analyse_image_bytes(_png(image))
    artifact = prepare_vision_artifact(_png(image), "image/png")

    assert analysis["faint"] is True
    assert any("contrast-lifted" in note for note in artifact.notes)


def test_skewed_plan_is_deskewed_before_vision():
    image = Image.new("RGB", (900, 600), "white")
    draw = ImageDraw.Draw(image)
    draw.line((100, 150, 800, 216), fill="black", width=6)
    draw.line((100, 450, 800, 384), fill="black", width=6)
    for x in range(100, 800, 100):
        draw.line((x, 100, x + 37, 500), fill="black", width=6)

    artifact = prepare_vision_artifact(_png(image), "image/png")

    assert any("deskewed" in note for note in artifact.notes)
    assert abs(float(artifact.analysis["source"]["skew"])) > 3


def test_multi_page_pdf_selects_the_plan_like_page():
    if not shutil.which("pdftoppm"):
        return
    blank = Image.new("RGB", (900, 600), "white")
    plan = Image.new("RGB", (900, 600), "white")
    draw = ImageDraw.Draw(plan)
    for x in range(100, 800, 100):
        draw.line((x, 100, x, 500), fill="black", width=5)
    for y in range(100, 501, 100):
        draw.line((100, y, 800, y), fill="black", width=5)
    buffer = io.BytesIO()
    blank.save(buffer, format="PDF", save_all=True, append_images=[plan])

    artifact = prepare_vision_artifact(buffer.getvalue(), "application/pdf")

    assert artifact.pdf_page == 2
    assert any("plan-like" in note for note in artifact.notes)
