"""Deterministic image diagnostics for uploaded floor plans.

The vision providers are probabilistic, but the pixels they receive do not have
to be. This module measures contrast, line sharpness, skew and border whitespace
locally so preprocessing can choose a suitable enhancement instead of applying
the same global filter to every drawing. OpenCV is optional: when it is absent
the conservative Pillow-only path still works.
"""

from __future__ import annotations

import io
from typing import Any

import numpy as np
from PIL import Image, ImageOps

try:  # pragma: no cover - depends on the deployment environment
    import cv2
except ImportError:  # pragma: no cover
    cv2 = None


ANALYSIS_EDGE = 1400


def _array_from_image_bytes(data: bytes) -> np.ndarray | None:
    try:
        with Image.open(io.BytesIO(data)) as source:
            image = ImageOps.exif_transpose(source)
            image = image.convert("L")
            if max(image.size) > ANALYSIS_EDGE:
                scale = ANALYSIS_EDGE / max(image.size)
                image = image.resize(
                    (max(1, round(image.width * scale)), max(1, round(image.height * scale))),
                    Image.Resampling.LANCZOS,
                )
            return np.asarray(image, dtype=np.uint8)
    except Exception:
        return None


def _dominant_skew(gray: np.ndarray) -> float:
    """Return a small rotation angle in degrees that straightens horizontal runs."""
    if cv2 is None:
        return 0.0
    try:
        edges = cv2.Canny(gray, 60, 160, apertureSize=3)
        min_length = max(36, gray.shape[1] // 14)
        lines = cv2.HoughLinesP(
            edges,
            1,
            np.pi / 360,
            threshold=max(70, gray.shape[1] // 10),
            minLineLength=min_length,
            maxLineGap=10,
        )
        if lines is None:
            return 0.0
        angles: list[tuple[float, float]] = []
        # OpenCV 4 and 5 differ in whether they insert a singleton axis.
        for x1, y1, x2, y2 in np.asarray(lines).reshape(-1, 4):
            length = float(np.hypot(x2 - x1, y2 - y1))
            if length < min_length:
                continue
            angle = float(np.degrees(np.arctan2(y2 - y1, x2 - x1)))
            # A plan's dominant runs are horizontal or vertical; fold to [-45, 45].
            angle = ((angle + 45.0) % 90.0) - 45.0
            if abs(angle) <= 18.0:
                angles.append((angle, length))
        if not angles:
            return 0.0
        # Weighted median is robust to a few diagonal dimension arrows.
        angles.sort()
        total = sum(weight for _, weight in angles) / 2
        running = 0.0
        for angle, weight in angles:
            running += weight
            if running >= total:
                return round(angle, 2)
        return round(angles[-1][0], 2)
    except (cv2.error, ValueError, TypeError):
        return 0.0


def analyse_image_bytes(data: bytes) -> dict[str, Any]:
    """Describe a raster drawing without modifying it.

    The returned booleans are suggestions; the caller still decides which
    enhancement is safe for the final model input.
    """
    gray = _array_from_image_bytes(data)
    if gray is None:
        return {"available": False, "enhance": False, "deskew": False, "skew": 0.0}

    contrast = float(np.std(gray))
    dark_ratio = float((gray < 210).mean())
    very_dark_ratio = float((gray < 90).mean())
    sharpeness = 0.0
    if cv2 is not None:
        try:
            sharpeness = float(cv2.Laplacian(gray, cv2.CV_64F).var())
        except cv2.error:
            sharpeness = 0.0

    # Bounding box of meaningful ink, used to detect oversized white margins.
    ys, xs = np.where(gray < 210)
    if len(xs):
        ink_bounds = [int(xs.min()), int(ys.min()), int(xs.max()), int(ys.max())]
        ink_coverage = (ink_bounds[2] - ink_bounds[0] + 1) * (ink_bounds[3] - ink_bounds[1] + 1)
        ink_coverage /= max(1, gray.shape[0] * gray.shape[1])
    else:
        ink_bounds = [0, 0, gray.shape[1] - 1, gray.shape[0] - 1]
        ink_coverage = 0.0

    skew = _dominant_skew(gray)
    faint = contrast < 55 or dark_ratio < 0.012 or sharpeness < 120
    result = {
        "available": True,
        "width": int(gray.shape[1]),
        "height": int(gray.shape[0]),
        "contrast": round(contrast, 2),
        "dark_ratio": round(dark_ratio, 4),
        "very_dark_ratio": round(very_dark_ratio, 4),
        "sharpness": round(sharpeness, 2),
        "skew": skew,
        "ink_bounds": [round(v / max(1, gray.shape[1]), 3) if i % 2 == 0
                       else round(v / max(1, gray.shape[0]), 3)
                       for i, v in enumerate(ink_bounds)],
        "ink_coverage": round(ink_coverage, 3),
        "faint": faint,
        "enhance": faint or abs(skew) > 1.0,
        "deskew": abs(skew) > 1.0,
        "crop": ink_coverage < 0.55,
    }
    return result
