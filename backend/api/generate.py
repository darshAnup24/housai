"""Text-to-spec generation routes."""

from __future__ import annotations

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel

from backend.ai.provider import get_provider
from backend.storage.store import get_project, save_spec
from backend.geometry.validator import validate_spec
from backend.geometry.converter import spec_to_house_js
from backend.geometry.defaults import prepare_spec
from backend.storage.store import save_house_js

router = APIRouter()


class GenerateTextRequest(BaseModel):
    description: str
    architectural_style: str = "generic"


@router.post("/projects/{project_id}/generate-text")
async def generate_text(project_id: str, req: GenerateTextRequest):
    proj = get_project(project_id)
    if proj is None:
        raise HTTPException(status_code=404, detail="Project not found")

    try:
        spec = await get_provider().generate_spec(
            req.description, context={"architectural_style": req.architectural_style}
        )
        problems = validate_spec(__import__("backend.validation.schemas", fromlist=["HouseSpec"]).HouseSpec.model_validate(spec))
        save_spec(project_id, spec)
        return {"project_id": project_id, "spec": spec, "validation_problems": problems}
    except Exception as exc:  # noqa: BLE001
        raise HTTPException(status_code=500, detail=f"Generation failed: {exc}")


@router.post("/projects/{project_id}/generate-model")
async def generate_model(project_id: str):
    """Validate the spec and write house.js for the viewer."""
    proj = get_project(project_id)
    if proj is None:
        raise HTTPException(status_code=404, detail="Project not found")

    try:
        # Sparse AI specs (e.g. style only) get a complete, dimensioned plan.
        spec = prepare_spec(proj)
    except Exception as exc:  # noqa: BLE001
        raise HTTPException(status_code=400, detail=f"Invalid spec: {exc}")

    problems = validate_spec(spec)
    if problems:
        raise HTTPException(
            status_code=400,
            detail={"message": "Spec failed validation", "problems": problems},
        )

    source = spec_to_house_js(spec)
    save_house_js(project_id, source)
    return {
        "project_id": project_id,
        "model_url": f"/houses/{project_id}/house.js",
        "viewer_url": f"/viewer.html?house={project_id}",
    }
