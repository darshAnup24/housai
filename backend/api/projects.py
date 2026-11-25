"""Project API routes."""

from __future__ import annotations

from copy import deepcopy
from typing import Any

from fastapi import APIRouter, HTTPException
from fastapi.requests import Request
from pydantic import BaseModel

from backend.ai.provider import get_provider
from backend.geometry.converter import spec_to_house_js
from backend.geometry.defaults import prepare_spec
from backend.floorplan.ocr import extract_hints
from backend.floorplan.preprocess import prepare_vision_artifact
from backend.geometry.units import to_metres
from backend.geometry.validator import validate_spec
from backend.validation.schemas import HouseSpec
from backend.storage.store import (
    create_project, delete_project, get_project, house_js_path, list_projects,
    save_house_js, save_spec,
)

router = APIRouter()


class ProjectCreate(BaseModel):
    description: str | None = None
    architectural_style: str = "generic"
    plot_width: float | None = None
    plot_depth: float | None = None
    plot_units: str = "m"


class ProjectOut(BaseModel):
    id: str
    spec: dict | None = None
    has_model: bool = False
    warnings: list[str] = []


class ReviewRequest(BaseModel):
    """Narrow corrections accepted after a low-confidence plan review."""

    plot_width: float | None = None
    plot_depth: float | None = None
    plot_units: str = "m"
    room_names: dict[str, str] | None = None


def _number(value) -> float | None:
    try:
        return float(value) if value not in (None, "") else None
    except (TypeError, ValueError):
        return None


def _scaled_point(point: Any, scale: float, offset_x: float, offset_y: float) -> list[float]:
    return [
        round(float(point[0]) * scale + offset_x, 4),
        round(float(point[1]) * scale + offset_y, 4),
    ]


def _rescale_spec(spec: dict[str, Any], width: float, depth: float) -> dict[str, Any]:
    """Uniformly refit existing geometry to a corrected plot in metres."""
    old_plot = spec.get("plot") if isinstance(spec.get("plot"), dict) else {}
    old_width = _number(old_plot.get("width")) or 12.0
    old_depth = _number(old_plot.get("depth")) or 9.0
    scale = min(width / old_width, depth / old_depth)
    offset_x = (width - old_width * scale) / 2.0
    offset_y = (depth - old_depth * scale) / 2.0

    point = lambda value: _scaled_point(value, scale, offset_x, offset_y)
    rect = lambda value: [
        *point(value[:2]), *point(value[2:4]),
    ] if isinstance(value, (list, tuple)) and len(value) >= 4 else value

    for room in spec.get("rooms") or []:
        if isinstance(room, dict) and isinstance(room.get("polygon"), list):
            room["polygon"] = [point(p) for p in room["polygon"] if isinstance(p, (list, tuple)) and len(p) >= 2]
    for wall in spec.get("walls") or []:
        if isinstance(wall, dict) and wall.get("rect"):
            wall["rect"] = rect(wall["rect"])
    for key in ("doors", "windows"):
        for item in spec.get(key) or []:
            if isinstance(item, dict) and item.get("opening"):
                item["opening"] = rect(item["opening"])
    for item in spec.get("furniture") or []:
        if isinstance(item, dict) and item.get("x") is not None and item.get("y") is not None:
            item["x"], item["y"] = point([item["x"], item["y"]])
    building = spec.get("building")
    if isinstance(building, dict):
        if isinstance(building.get("footprint"), list):
            building["footprint"] = [
                point(p) for p in building["footprint"]
                if isinstance(p, (list, tuple)) and len(p) >= 2
            ]
        for floor in building.get("floors") or []:
            if isinstance(floor, dict) and isinstance(floor.get("rooms"), list):
                for room in floor["rooms"]:
                    if isinstance(room, dict) and isinstance(room.get("polygon"), list):
                        room["polygon"] = [
                            point(p) for p in room["polygon"]
                            if isinstance(p, (list, tuple)) and len(p) >= 2
                        ]
    for floor in spec.get("floors") or []:
        if isinstance(floor, dict) and isinstance(floor.get("rooms"), list):
            for room in floor["rooms"]:
                if isinstance(room, dict) and isinstance(room.get("polygon"), list):
                    room["polygon"] = [
                        point(p) for p in room["polygon"]
                        if isinstance(p, (list, tuple)) and len(p) >= 2
                    ]
    spec["plot"] = {"width": round(width, 4), "depth": round(depth, 4), "units": "m"}
    return spec


@router.post("/projects", response_model=ProjectOut)
async def create_project_endpoint(req: Request):
    """Create a project, generate its spec with AI, and write a render-ready model.

    Creation is deliberately end-to-end: the dashboard can open any newly
    created project in 3D immediately. If AI is unavailable, a dimensioned
    default plan is used and the response says so in `warnings`.
    """
    ct = req.headers.get("content-type", "")
    try:
        if "multipart/form-data" in ct:
            form = await req.form()
            description = form.get("description")
            file = form.get("file")
            architectural_style = form.get("architectural_style") or "generic"
            plot_width = _number(form.get("plot_width"))
            plot_depth = _number(form.get("plot_depth"))
            plot_units = form.get("plot_units") or "m"
        else:
            body = await req.json()
            description = body.get("description")
            file = None
            architectural_style = body.get("architectural_style") or "generic"
            plot_width = _number(body.get("plot_width"))
            plot_depth = _number(body.get("plot_depth"))
            plot_units = body.get("plot_units") or "m"

        upload = None
        upload_notes: list[str] = []
        ocr_hints: dict | None = None
        vision_analysis: dict | None = None
        if file is not None:
            from backend.floorplan.parser import validate_upload
            upload_bytes = await file.read()
            upload_mime, _ext = validate_upload(file.filename or "upload", upload_bytes)
            # Rotate, enhance and rasterise locally so every provider sees the
            # same clean drawing instead of a phone-rotated scan or raw PDF.
            artifact = prepare_vision_artifact(upload_bytes, upload_mime)
            upload = (artifact.data, artifact.mime_type, file.filename)
            upload_notes = list(artifact.notes)
            vision_analysis = artifact.analysis
            # OCR is evidence, not authority: it is passed to both vision
            # providers and used to flag genuinely uncertain room labels.
            ocr_hints = extract_hints(artifact.data, artifact.mime_type)
            upload_notes.extend(ocr_hints.get("notes") or [])
        elif not description:
            raise HTTPException(status_code=400, detail="Provide a description or upload a file.")

        project_id = create_project()
        warnings: list[str] = []
        context = {
            "architectural_style": architectural_style,
            "plot_width": plot_width,
            "plot_depth": plot_depth,
            "plot_units": plot_units,
        }
        if ocr_hints is not None:
            context["ocr_hints"] = ocr_hints
            context["image_analysis"] = vision_analysis or {}
            if vision_analysis and vision_analysis.get("pdf_page"):
                context["pdf_page"] = vision_analysis["pdf_page"]
        try:
            if upload:
                spec = await get_provider().interpret_plan(upload[0], upload[1], context=context)
            else:
                spec = await get_provider().generate_spec(description, context=context)
        except Exception as exc:  # noqa: BLE001 - never leave the viewer without a model
            warnings.append(f"AI generation unavailable ({exc}); used a dimensioned default plan.")
            spec = {"metadata": {"source": "plan" if upload else "text",
                                 "confidence": 0.0, "unresolved_dimensions": []}}

        spec.setdefault("metadata", {})["source"] = "plan" if upload else "text"
        if upload:
            unresolved = spec["metadata"].get("unresolved_dimensions") or [
                "dimensions estimated from the uploaded plan"
            ]
            unresolved = list(unresolved) + [note for note in upload_notes if note not in unresolved]
            spec["metadata"]["unresolved_dimensions"] = unresolved
            evidence = spec["metadata"].get("vision_evidence") or {
                "ocr": ocr_hints or {},
                "image_analysis": vision_analysis or {},
                "pdf_page": (vision_analysis or {}).get("pdf_page"),
                "providers": [],
                "candidate_count": 0,
                "review_reasons": [],
                "reviewed": False,
            }
            reasons = list(evidence.get("review_reasons") or [])
            if ocr_hints and ocr_hints.get("needs_review") and not reasons:
                reasons.append("uploaded plan needs manual confirmation")
            evidence["review_reasons"] = reasons
            spec["metadata"]["vision_evidence"] = evidence
            spec["metadata"]["needs_review"] = bool(
                spec["metadata"].get("needs_review") or reasons
            )
            if spec["metadata"]["needs_review"] and reasons:
                warnings.append("Plan review recommended: " + reasons[0])
        spec.setdefault("architectural_style", architectural_style)

        if plot_width and plot_depth:
            # The user's plot is authoritative, but the AI may have echoed feet
            # into room polygons even when the user selected metres. Convert the
            # whole spec when either side declared feet, then overwrite the plot
            # with the user's bounds in metres. Doing this only for matching
            # units left metre plots with feet-sized rooms.
            feet = str(plot_units).lower() in ("ft", "feet", "foot")
            ai_units = str((spec.get("plot") or {}).get("units")
                           or (spec.get("building") or {}).get("units") or "m").lower()
            if feet or ai_units in ("ft", "feet", "foot"):
                spec = to_metres(HouseSpec.model_validate(spec)).model_dump(mode="json")
            factor = 0.3048 if feet else 1.0
            spec["plot"] = {
                "width": round(plot_width * factor, 4),
                "depth": round(plot_depth * factor, 4),
                "units": "m",
            }

        prepared = prepare_spec(spec)
        problems = validate_spec(prepared)
        if problems:
            warnings.append(f"Geometry review: {problems[0]}" + (f" (+{len(problems) - 1} more)" if len(problems) > 1 else ""))

        resolved = prepared.model_dump(mode="json")
        save_spec(project_id, resolved)
        save_house_js(project_id, spec_to_house_js(prepared))
        return ProjectOut(id=project_id, spec=resolved, has_model=True, warnings=warnings)
    except HTTPException:
        raise
    except Exception as exc:  # noqa: BLE001
        raise HTTPException(status_code=500, detail=str(exc))


@router.get("/projects", response_model=list[ProjectOut])
async def list_projects_endpoint():
    return list_projects()


@router.get("/projects/{project_id}", response_model=ProjectOut)
async def get_project_endpoint(project_id: str):
    proj = get_project(project_id)
    if proj is None:
        raise HTTPException(status_code=404, detail="Project not found")
    return ProjectOut(
        id=project_id,
        spec=proj,
        has_model=house_js_path(project_id).exists(),
        warnings=[],
    )


@router.delete("/projects/{project_id}")
async def delete_project_endpoint(project_id: str):
    if not delete_project(project_id):
        raise HTTPException(status_code=404, detail="Project not found")
    return {"deleted": project_id}


@router.post("/projects/{project_id}/review", response_model=ProjectOut)
async def review_project_endpoint(project_id: str, req: ReviewRequest):
    """Apply user-confirmed labels/dimensions and regenerate the 3D model."""
    stored = get_project(project_id)
    if stored is None:
        raise HTTPException(status_code=404, detail="Project not found")

    spec = deepcopy(stored)
    corrections: list[str] = []
    width = _number(req.plot_width)
    depth = _number(req.plot_depth)
    if width is not None or depth is not None:
        old_plot = spec.get("plot") if isinstance(spec.get("plot"), dict) else {}
        old_width = _number(old_plot.get("width")) or 12.0
        old_depth = _number(old_plot.get("depth")) or 9.0
        factor = 0.3048 if str(req.plot_units).lower() in ("ft", "feet", "foot") else 1.0
        new_width = (width if width is not None else old_width / factor) * factor
        new_depth = (depth if depth is not None else old_depth / factor) * factor
        if new_width <= 0 or new_depth <= 0:
            raise HTTPException(status_code=400, detail="Plot dimensions must be positive")
        spec = _rescale_spec(spec, new_width, new_depth)
        corrections.append("plot dimensions")

    if req.room_names:
        renamed: dict[str, str] = {}
        for key, value in req.room_names.items():
            name = str(value).strip()
            if key and name:
                renamed[str(key)] = name[:80]
        if renamed:
            groups: list[list[Any]] = [spec.get("rooms") or []]
            building = spec.get("building") if isinstance(spec.get("building"), dict) else {}
            for floor in building.get("floors") or []:
                if isinstance(floor, dict):
                    groups.append(floor.get("rooms") or [])
            for floor in spec.get("floors") or []:
                if isinstance(floor, dict):
                    groups.append(floor.get("rooms") or [])
            for group in groups:
                for room in group:
                    if isinstance(room, dict) and str(room.get("id")) in renamed:
                        room["name"] = renamed[str(room["id"])]
            corrections.append("room names")

    metadata = spec.setdefault("metadata", {})
    metadata["needs_review"] = False
    evidence = metadata.get("vision_evidence") or {}
    evidence["reviewed"] = True
    evidence["corrections"] = corrections
    metadata["vision_evidence"] = evidence
    if corrections:
        unresolved = list(metadata.get("unresolved_dimensions") or [])
        note = "user confirmed " + " and ".join(corrections)
        if note not in unresolved:
            unresolved.append(note)
        metadata["unresolved_dimensions"] = unresolved

    prepared = prepare_spec(spec)
    problems = validate_spec(prepared)
    resolved = prepared.model_dump(mode="json")
    save_spec(project_id, resolved)
    save_house_js(project_id, spec_to_house_js(prepared))
    warnings = []
    if problems:
        warnings.append(f"Geometry review: {problems[0]}")
    return ProjectOut(id=project_id, spec=resolved, has_model=True, warnings=warnings)

