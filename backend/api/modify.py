"""House modification routes."""

from __future__ import annotations

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel

from backend.ai.provider import get_provider
from backend.storage.store import get_project, save_spec
from backend.geometry.validator import validate_spec
from backend.validation.schemas import HouseSpec

router = APIRouter()


class ModifyRequest(BaseModel):
    instruction: str


@router.post("/projects/{project_id}/modify")
async def modify(project_id: str, req: ModifyRequest):
    proj = get_project(project_id)
    if proj is None:
        raise HTTPException(status_code=404, detail="Project not found")

    try:
        updated = await get_provider().modify_spec(proj, req.instruction)
        HouseSpec.model_validate(updated)
        problems = validate_spec(HouseSpec.model_validate(updated))
        save_spec(project_id, updated)
        return {
            "project_id": project_id,
            "spec": updated,
            "validation_problems": problems,
        }
    except HTTPException:
        raise
    except Exception as exc:  # noqa: BLE001
        raise HTTPException(status_code=500, detail=f"Modification failed: {exc}")
