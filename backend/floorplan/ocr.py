"""Local OCR hints for uploaded floor plans.

Tesseract output is deliberately treated as *hints*, not as geometry: labels can
be wrong, rotated or missing. The vision providers receive these strings and
must still confirm them against pixels. This keeps OCR useful for faint room
names without letting it invent a floor plan.
"""

from __future__ import annotations

import csv
import difflib
import io
import re
import shutil
import subprocess
from typing import Any

from PIL import Image, ImageOps

MAX_OCR_EDGE = 1800
WORD_CONF_FLOOR = 0.0
ROOM_SYNONYMS = {
    "BED RM": "BEDROOM", "BED RMS": "BEDROOMS", "BED": "BEDROOM",
    "KIT": "KITCHEN", "KITCH": "KITCHEN", "LIV": "LIVING",
    "LIVING RM": "LIVING", "DRW": "DRAWING", "DYNG": "DINING",
    "TOI": "TOILET", "WC": "TOILET", "VERANDA": "VERANDAH",
}
IGNORED_WORDS = {
    "PLAN", "SCALE", "DATE", "TITLE", "N", "NORTH", "SOUTH", "EAST", "WEST",
    "FEET", "FOOT", "FT", "INCH", "INCHES", "METRE", "METRES", "METER",
    "METERS", "MM", "CM", "GROUND", "FIRST", "FLOOR", "TOTAL", "AREA", "SQ",
    "SECTION", "ELEVATION", "DRAWING", "PROJECT",
}
ROOM_VOCABULARY = (
    "STUDIO", "LIVING", "KITCHEN", "BEDROOM", "BATH", "TOILET", "COURTYARD",
    "VERANDAH", "DINING", "HALL", "UTILITY", "TERRACE", "BALCONY", "GARDEN",
    "STORE", "POOJA", "BED 1", "BED 2", "BED 3",
)

FEET_INCHES = re.compile(
    r"(?<!\d)(\d{1,2})\s*(?:['’]|ft\.?|feet|foot)\s*[- ]?\s*(\d{1,2})?\s*(?:[\"”]|in\.?|inches)?",
    re.I,
)
METRES = re.compile(r"(?<!\d)(\d+(?:\.\d+)?)\s*(?:m|met(?:re|er)s?)\b", re.I)
MILLIMETRES = re.compile(r"(?<!\d)(\d{3,5})\s*mm\b", re.I)
CENTIMETRES = re.compile(r"(?<!\d)(\d{2,4})\s*cm\b", re.I)


def _language() -> str | None:
    binary = shutil.which("tesseract")
    if not binary:
        return None
    try:
        result = subprocess.run(
            [binary, "--list-langs"], capture_output=True, text=True, timeout=15, check=False
        )
        languages = {line.strip() for line in result.stdout.splitlines() if line.strip()}
    except (OSError, subprocess.SubprocessError):
        return "eng"
    if "eng" in languages:
        return "eng"
    return next((lang for lang in sorted(languages) if lang and lang != "osd"), None)


def _variants(data: bytes) -> list[tuple[str, bytes]]:
    """Return the model-ready drawing and one line-art threshold view."""
    try:
        with Image.open(io.BytesIO(data)) as source:
            image = ImageOps.exif_transpose(source)
            image = image.convert("RGB")
            image.load()
            if max(image.size) > MAX_OCR_EDGE:
                scale = MAX_OCR_EDGE / max(image.size)
                image = image.resize(
                    (max(1, round(image.width * scale)), max(1, round(image.height * scale))),
                    Image.Resampling.LANCZOS,
                )
            gray = ImageOps.autocontrast(image, cutoff=1).convert("L")
            thresholded = gray.point(lambda value: 255 if value > 205 else 0).convert("RGB")
            buffer = io.BytesIO()
            thresholded.save(buffer, format="PNG", optimize=True)
            return [("source", data), ("threshold", buffer.getvalue())]
    except Exception:
        return []


def _tesseract_tsv(image_bytes: bytes, psm: int, language: str) -> str:
    binary = shutil.which("tesseract")
    if not binary:
        return ""
    try:
        result = subprocess.run(
            [binary, "stdin", "stdout", "-l", language, "--psm", str(psm), "tsv"],
            input=image_bytes,
            capture_output=True,
            timeout=12,
            check=False,
        )
        return result.stdout.decode("utf-8", errors="ignore")
    except (OSError, subprocess.SubprocessError):
        return ""


def _parse_tsv(tsv: str, source: str) -> tuple[list[dict[str, Any]], list[str]]:
    words: list[dict[str, Any]] = []
    lines: dict[tuple[str, str, str, str, str], list[str]] = {}
    if not tsv.strip():
        return words, []
    reader = csv.DictReader((line for line in tsv.splitlines() if line.strip()), delimiter="\t")
    for row in reader:
        text = (row.get("text") or "").strip()
        if not text or row.get("level") != "5":
            continue
        raw_conf = row.get("conf") or "-1"
        try:
            confidence = float(raw_conf)
        except ValueError:
            confidence = 0.0
        if confidence < WORD_CONF_FLOOR:
            continue
        words.append({"text": text, "confidence": confidence})
        key = (source, row.get("page_num", ""), row.get("block_num", ""),
               row.get("par_num", ""), row.get("line_num", ""))
        lines.setdefault(key, []).append(text)
    joined = [" ".join(values).strip() for values in lines.values()]
    return words, joined


def _canonical_token(token: str) -> str:
    """Repair minor OCR damage using a conservative room vocabulary."""
    if token in ROOM_VOCABULARY or token in IGNORED_WORDS:
        return token
    if len(token) < 4:
        return token
    match = difflib.get_close_matches(token, ROOM_VOCABULARY, n=1, cutoff=0.78)
    return match[0] if match else token


def _clean_label(text: str) -> str | None:
    value = re.sub(r"[^A-Za-z0-9 '&./-]+", " ", text)
    value = re.sub(r"\s+", " ", value).strip().upper().strip(" .-/")
    if not (2 <= len(value) <= 32) or not re.search(r"[A-Z]", value):
        return None
    if value in ROOM_SYNONYMS:
        return ROOM_SYNONYMS[value]
    tokens = [token for token in value.split() if token not in IGNORED_WORDS]
    if not tokens:
        return None
    value = " ".join(ROOM_SYNONYMS.get(token, _canonical_token(token)) for token in tokens)
    if re.fullmatch(r"[0-9 ./-]+", value):
        return None
    if re.fullmatch(r"\d+(?:\.\d+)?\s*(?:M|FT|MM|CM)", value):
        return None
    return ROOM_SYNONYMS.get(value, value)


def _dimensions(text: str) -> list[dict[str, Any]]:
    found: list[dict[str, Any]] = []
    for match in FEET_INCHES.finditer(text):
        feet = float(match.group(1))
        inches = float(match.group(2) or 0)
        metres = (feet + inches / 12.0) * 0.3048
        found.append({"text": match.group(0).strip(), "metres": round(metres, 3)})
    for match in METRES.finditer(text):
        found.append({"text": match.group(0).strip(), "metres": round(float(match.group(1)), 3)})
    for match in MILLIMETRES.finditer(text):
        found.append({"text": match.group(0).strip(), "metres": round(float(match.group(1)) / 1000, 3)})
    for match in CENTIMETRES.finditer(text):
        found.append({"text": match.group(0).strip(), "metres": round(float(match.group(1)) / 100, 3)})
    return found


def _dedupe(items: list[dict[str, Any]], key: str, limit: int) -> list[dict[str, Any]]:
    seen: set[Any] = set()
    result: list[dict[str, Any]] = []
    for item in sorted(items, key=lambda value: -float(value.get("confidence", 0))):
        marker = item.get(key)
        if marker in seen:
            continue
        seen.add(marker)
        result.append(item)
        if len(result) >= limit:
            break
    return result


def extract_hints(image_bytes: bytes, mime_type: str) -> dict[str, Any]:
    """Return room-label and dimension hints with confidence, never image bytes."""
    if mime_type == "application/pdf":
        return {
            "labels": [], "dimensions": [], "confidence": 0.0,
            "needs_review": True, "notes": ["OCR skipped for raw PDF"],
        }
    language = _language()
    if not language:
        return {
            "labels": [], "dimensions": [], "confidence": 0.0,
            "needs_review": True, "notes": ["Tesseract OCR unavailable"],
        }

    words: list[dict[str, Any]] = []
    line_texts: list[str] = []
    notes: list[str] = []
    variants = _variants(image_bytes)
    if not variants:
        return {
            "labels": [], "dimensions": [], "confidence": 0.0,
            "needs_review": True, "notes": ["OCR input could not be decoded"],
        }
    for name, variant in variants[:2]:
        for psm in (11, 6):
            tsv = _tesseract_tsv(variant, psm, language)
            parsed_words, parsed_lines = _parse_tsv(tsv, f"{name}-{psm}")
            words.extend(parsed_words)
            line_texts.extend(parsed_lines)
    if not words:
        notes.append("no local OCR text found")
    if len(variants) > 1:
        notes.append(f"OCR ran on {language} with {len(variants)} enhanced views")

    labels = _dedupe([
        {"text": label, "confidence": max(
            (float(word["confidence"]) for word in words
             if _clean_label(word["text"]) == label),
            default=0.0,
        )}
        for text in line_texts
        if (label := _clean_label(text))
    ], "text", 14)
    dims_by_key: dict[tuple[str, float], dict[str, Any]] = {}
    for text in line_texts:
        for dimension in _dimensions(text):
            key = (dimension["text"], dimension["metres"])
            dims_by_key.setdefault(key, {**dimension, "confidence": 50.0})
    dimensions = _dedupe(list(dims_by_key.values()), "text", 10)

    confidences = [float(word["confidence"]) for word in words]
    confidence = round(sum(confidences) / max(1, len(confidences)), 2) if confidences else 0.0
    needs_review = not labels or confidence < 45
    return {
        "labels": [item["text"] for item in labels],
        "dimensions": dimensions,
        "confidence": confidence,
        "needs_review": bool(needs_review),
        "notes": notes,
    }
