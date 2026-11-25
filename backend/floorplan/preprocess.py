"""Deterministic preprocessing for uploaded floor plans.

Vision accuracy depends heavily on the pixels sent to the model. This module
fixes EXIF rotation, measures line quality, deskews and contrast-lifts faint
scans, resizes to a stable resolution and rasterises the most plan-like PDF page
before inference. Every operation is local and repeatable; no AI-generated
imagery is substituted for the drawing.
"""

from __future__ import annotations

import io
import re
import shutil
import subprocess
import tempfile
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import numpy as np
from PIL import Image, ImageFilter, ImageOps

from backend.floorplan.analysis import analyse_image_bytes
from backend.floorplan.parser import FloorplanError

MAX_MODEL_IMAGE_EDGE = 2048
MIN_USEFUL_EDGE = 800
PDF_DPI = 180
MAX_PDF_PAGES = 8

try:  # pragma: no cover - depends on the deployment environment
    import cv2
except ImportError:  # pragma: no cover
    cv2 = None


@dataclass
class VisionArtifact:
    """Model-ready drawing plus the deterministic diagnostics behind it."""

    data: bytes
    mime_type: str
    notes: list[str] = field(default_factory=list)
    analysis: dict[str, Any] = field(default_factory=dict)
    pdf_page: int | None = None


def _temp_dir() -> str:
    """Use the approved scratch directory when present."""
    candidate = Path("/tmp/opencode")
    if candidate.exists():
        return str(candidate)
    return tempfile.gettempdir()


def _pdf_page_count(pdf_path: Path) -> int | None:
    if not shutil.which("pdfinfo"):
        return None
    try:
        output = subprocess.run(
            ["pdfinfo", str(pdf_path)], capture_output=True, text=True,
            timeout=20, check=False,
        ).stdout
        match = re.search(r"^Pages:\s*(\d+)", output, re.MULTILINE)
        return int(match.group(1)) if match else None
    except (OSError, subprocess.SubprocessError, ValueError):
        return None


def _render_pdf_pages(data: bytes) -> tuple[list[tuple[int, bytes]], list[str]]:
    """Rasterise up to MAX_PDF_PAGES pages and return (page number, JPEG bytes)."""
    if not shutil.which("pdftoppm"):
        return [], ["PDF rasterisation unavailable; the original PDF was sent to vision"]
    notes: list[str] = []
    with tempfile.TemporaryDirectory(dir=_temp_dir()) as work:
        pdf_path = Path(work) / "floorplan.pdf"
        pdf_path.write_bytes(data)
        page_count = _pdf_page_count(pdf_path)
        last_page = min(page_count or MAX_PDF_PAGES, MAX_PDF_PAGES)
        out_base = Path(work) / "page"
        try:
            subprocess.run(
                ["pdftoppm", "-jpeg", "-jpegopt", "quality=92", "-r", str(PDF_DPI),
                 "-f", "1", "-l", str(last_page), str(pdf_path), str(out_base)],
                capture_output=True, timeout=90, check=True,
            )
        except (OSError, subprocess.SubprocessError) as exc:
            raise FloorplanError(f"Could not rasterise the uploaded PDF: {exc}") from exc
        pages: list[tuple[int, bytes]] = []
        for rendered in sorted(Path(work).glob("page-*.jpg")):
            match = re.search(r"page-(\d+)\.jpg$", rendered.name)
            if not match:
                continue
            pages.append((int(match.group(1)), rendered.read_bytes()))
        if not pages:
            raise FloorplanError("PDF rasterisation produced no page image")
        if page_count and page_count > 1:
            notes.append(
                f"inspected {len(pages)} of {page_count} PDF pages and used the plan-like one"
                if page_count > last_page
                else f"inspected {len(pages)} PDF pages and used the plan-like one"
            )
        return pages, notes


def _pick_pdf_page(pages: list[tuple[int, bytes]]) -> tuple[int, bytes]:
    """Choose the page with the strongest line work, not simply page 1."""
    def score(item: tuple[int, bytes]) -> float:
        analysis = analyse_image_bytes(item[1])
        if not analysis.get("available"):
            return 0.0
        return float(analysis["dark_ratio"]) * float(analysis["contrast"]) * (
            1.0 + min(float(analysis["sharpness"]) / 2000.0, 0.5)
        )

    return max(pages, key=score)


def _rotate_deskew(image: Image.Image, angle: float) -> Image.Image:
    if cv2 is None or abs(angle) < 0.5:
        return image
    try:
        rgb = np.asarray(image.convert("RGB"), dtype=np.uint8)
        height, width = rgb.shape[:2]
        matrix = cv2.getRotationMatrix2D((width / 2, height / 2), angle, 1.0)
        rotated = cv2.warpAffine(
            rgb, matrix, (width, height), flags=cv2.INTER_CUBIC,
            borderMode=cv2.BORDER_CONSTANT, borderValue=(255, 255, 255),
        )
        return Image.fromarray(rotated)
    except (cv2.error, ValueError, TypeError):
        return image


def _enhance_faint(image: Image.Image, analysis: dict[str, Any]) -> Image.Image:
    """Lift faint line work without destroying label shapes."""
    if cv2 is None:
        return ImageOps.autocontrast(image.convert("L"), cutoff=1).convert("RGB")
    try:
        rgb = np.asarray(image.convert("RGB"), dtype=np.uint8)
        lab = cv2.cvtColor(rgb, cv2.COLOR_RGB2LAB)
        light, a, b = cv2.split(lab)
        light = cv2.createCLAHE(clipLimit=2.2, tileGridSize=(8, 8)).apply(light)
        enhanced = cv2.cvtColor(cv2.merge([light, a, b]), cv2.COLOR_LAB2RGB)
        # Very pale scans still need a hard line/noise separation; only the
        # lowest-contrast drawings get this binarisation step.
        if float(analysis.get("contrast", 100)) < 35:
            gray = cv2.cvtColor(enhanced, cv2.COLOR_RGB2GRAY)
            gray = cv2.GaussianBlur(gray, (3, 3), 0)
            bw = cv2.adaptiveThreshold(
                gray, 255, cv2.ADAPTIVE_THRESH_GAUSSIAN_C, cv2.THRESH_BINARY, 31, 9
            )
            enhanced = cv2.cvtColor(bw, cv2.COLOR_GRAY2RGB)
        return Image.fromarray(enhanced)
    except (cv2.error, ValueError, TypeError):
        return ImageOps.autocontrast(image.convert("L"), cutoff=1).convert("RGB")


def _crop_whitespace(image: Image.Image, analysis: dict[str, Any]) -> Image.Image:
    """Trim large empty borders while keeping the drawing centred."""
    if not analysis.get("crop") or cv2 is None:
        return image
    bounds = analysis.get("ink_bounds")
    if not bounds or len(bounds) != 4:
        return image
    x1 = int(max(0, float(bounds[0]) * image.width - image.width * 0.04))
    y1 = int(max(0, float(bounds[1]) * image.height - image.height * 0.04))
    x2 = int(min(image.width, float(bounds[2]) * image.width + image.width * 0.04))
    y2 = int(min(image.height, float(bounds[3]) * image.height + image.height * 0.04))
    if x2 - x1 < image.width * 0.5 or y2 - y1 < image.height * 0.5:
        return image
    return image.crop((x1, y1, x2, y2))


def _encode(image: Image.Image, original_format: str | None) -> tuple[bytes, str]:
    buffer = io.BytesIO()
    # Line drawings stay lossless when the upload was PNG; fall back to
    # high-quality JPEG only if the PNG would exceed the model's limit.
    if original_format == "PNG":
        image.save(buffer, format="PNG", optimize=True)
        if buffer.tell() > 19 * 1024 * 1024:
            buffer = io.BytesIO()
            image.save(buffer, format="JPEG", quality=90, optimize=True)
            return buffer.getvalue(), "image/jpeg"
        return buffer.getvalue(), "image/png"
    image.save(buffer, format="JPEG", quality=90, optimize=True)
    return buffer.getvalue(), "image/jpeg"


def _normalise_image(data: bytes, mime: str, analysis: dict[str, Any] | None = None
                     ) -> VisionArtifact:
    """Rotate, enhance, crop and resize a raster floor-plan image."""
    try:
        with Image.open(io.BytesIO(data)) as source:
            original_format = source.format
            image = ImageOps.exif_transpose(source)
            image.load()
            original = image.size
            if image.mode == "L":
                image = image.convert("RGB")
            elif image.mode not in ("RGB",):
                background = Image.new("RGB", image.size, "white")
                if "A" in image.getbands():
                    background.paste(image, mask=image.getchannel("A"))
                else:
                    background.paste(image.convert("RGB"))
                image = background

            analysis = analysis or analyse_image_bytes(data)
            notes: list[str] = []
            if analysis.get("deskew"):
                image = _rotate_deskew(image, float(analysis.get("skew", 0.0)))
                notes.append(f"deskewed drawing by {analysis['skew']} degrees")
            if analysis.get("crop"):
                cropped = _crop_whitespace(image, analysis)
                if cropped.size != image.size:
                    image = cropped
                    notes.append("trimmed empty drawing margins")
            if analysis.get("faint"):
                image = _enhance_faint(image, analysis)
                notes.append("contrast-lifted faint wall lines")
            else:
                image = ImageOps.autocontrast(image, cutoff=1)
            image = image.filter(ImageFilter.UnsharpMask(radius=1.0, percent=110, threshold=3))

            longest = max(image.size)
            scale = 1.0
            if longest > MAX_MODEL_IMAGE_EDGE:
                scale = MAX_MODEL_IMAGE_EDGE / longest
            elif longest < MIN_USEFUL_EDGE:
                scale = min(2.0, MIN_USEFUL_EDGE / max(1, longest))
            if scale != 1.0:
                size = (max(1, round(image.width * scale)), max(1, round(image.height * scale)))
                image = image.resize(size, Image.Resampling.LANCZOS)

            encoded, encoded_mime = _encode(image, original_format)
            if original != image.size:
                notes.append(
                    f"normalised upload from {original[0]}x{original[1]} to {image.width}x{image.height}"
                )
            final_analysis = analyse_image_bytes(encoded)
            final_analysis["source"] = analysis
            return VisionArtifact(encoded, encoded_mime, notes, final_analysis)
    except FloorplanError:
        raise
    except Exception as exc:  # noqa: BLE001 - let the provider chain try raw bytes
        raise FloorplanError(f"Could not read the uploaded image: {exc}") from exc


def prepare_vision_artifact(data: bytes, mime: str) -> VisionArtifact:
    """Return model-ready image bytes plus deterministic preprocessing notes."""
    if mime == "application/pdf":
        pages, notes = _render_pdf_pages(data)
        if not pages:
            return VisionArtifact(data, mime, notes, {"available": False})
        page_number, page_bytes = _pick_pdf_page(pages)
        artifact = _normalise_image(page_bytes, "image/jpeg")
        artifact.notes = notes + artifact.notes
        artifact.pdf_page = page_number
        artifact.analysis["pdf_page"] = page_number
        return artifact
    return _normalise_image(data, mime)


def prepare_vision_image(data: bytes, mime: str) -> tuple[bytes, str, list[str]]:
    """Backward-compatible tuple view of :func:`prepare_vision_artifact`."""
    artifact = prepare_vision_artifact(data, mime)
    return artifact.data, artifact.mime_type, artifact.notes


def describe(vision_bytes: bytes, vision_mime: str, notes: list[str]) -> dict[str, Any]:
    """Small helper used by diagnostics/tests; never logs image bytes."""
    return {"bytes": len(vision_bytes), "mime": vision_mime, "notes": list(notes)}
