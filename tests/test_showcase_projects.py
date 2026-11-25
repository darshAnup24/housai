"""The original example and the reference house are visible as showcase projects."""

from __future__ import annotations

import json
from pathlib import Path

from backend.geometry.validator import validate_spec
from backend.validation.schemas import HouseSpec

REPO_ROOT = Path(__file__).resolve().parents[1]
SHOWCASE = ("apartment-4a", "karnataka-standard")


def test_showcase_projects_have_valid_specs_and_models():
    for project_id in SHOWCASE:
        directory = REPO_ROOT / "houses" / project_id
        raw = json.loads((directory / "spec.json").read_text())
        spec = HouseSpec.model_validate(raw)
        assert raw["metadata"]["showcase"] is True
        assert spec.rooms
        assert validate_spec(spec) == []
        assert (directory / "house.js").is_file()
        assert spec.metadata.unresolved_dimensions
