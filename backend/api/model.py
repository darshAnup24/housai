"""Model serving routes."""

from __future__ import annotations

from fastapi import APIRouter, HTTPException

from backend.storage.store import get_project, house_js_path

router = APIRouter()


@router.get("/projects/{project_id}/model")
async def get_model(project_id: str):
    proj = get_project(project_id)
    if proj is None:
        raise HTTPException(status_code=404, detail="Project not found")
    p = house_js_path(project_id)
    if not p.exists():
        raise HTTPException(status_code=404, detail="Model not generated yet")
    return {"project_id": project_id, "model_url": f"/houses/{project_id}/house.js"}
