"""Project persistence: JSON on disk under houses/<project-id>/."""

from __future__ import annotations

import json
import os
import shutil
import uuid
from pathlib import Path
from typing import Any

REPO_ROOT = Path(__file__).resolve().parents[2]
HOUSES_DIR = REPO_ROOT / "houses"


def project_dir(project_id: str) -> Path:
    return HOUSES_DIR / project_id


def spec_path(project_id: str) -> Path:
    return project_dir(project_id) / "spec.json"


def house_js_path(project_id: str) -> Path:
    return project_dir(project_id) / "house.js"


def create_project(spec: dict[str, Any] | None = None) -> str:
    project_id = str(uuid.uuid4())[:8]
    d = project_dir(project_id)
    d.mkdir(parents=True, exist_ok=True)
    if spec is not None:
        save_spec(project_id, spec)
    return project_id


def get_project(project_id: str) -> dict[str, Any] | None:
    p = spec_path(project_id)
    if not p.exists():
        return None
    with p.open() as f:
        return json.load(f)


def save_spec(project_id: str, spec: dict[str, Any]) -> None:
    d = project_dir(project_id)
    d.mkdir(parents=True, exist_ok=True)
    with spec_path(project_id).open("w") as f:
        json.dump(spec, f, indent=2)


def save_house_js(project_id: str, source: str) -> None:
    d = project_dir(project_id)
    d.mkdir(parents=True, exist_ok=True)
    with house_js_path(project_id).open("w") as f:
        f.write(source)


def delete_project(project_id: str) -> bool:
    """Remove a project directory; returns False when it does not exist."""
    d = project_dir(project_id)
    if not d.is_dir():
        return False
    shutil.rmtree(d)
    return True


def list_projects() -> list[dict[str, Any]]:
    out: list[dict[str, Any]] = []
    if not HOUSES_DIR.exists():
        return out
    for d in sorted(HOUSES_DIR.iterdir()):
        if not d.is_dir():
            continue
        sp = d / "spec.json"
        if sp.exists():
            try:
                with sp.open() as f:
                    spec = json.load(f)
                out.append(
                    {
                        "id": d.name,
                        "spec": spec,
                        "has_model": (d / "house.js").exists(),
                    }
                )
            except Exception:
                continue
    return out
