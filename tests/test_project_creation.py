"""Project creation must always produce a render-ready 3D model."""

from __future__ import annotations

import io
import shutil

from fastapi.testclient import TestClient
from PIL import Image, ImageDraw, ImageFont

from backend.api import projects
from backend.geometry.defaults import prepare_spec
from backend.main import app
from backend.validation.schemas import HouseSpec

client = TestClient(app)


class FakeProvider:
    def __init__(self, spec=None, error=None):
        self.spec = spec or {}
        self.error = error

    async def generate_spec(self, text, context=None):
        if self.error:
            raise self.error
        return self.spec

    async def interpret_plan(self, image_bytes, mime_type, context=None):
        return self.spec


class ContextProvider(FakeProvider):
    """Capture the vision context so OCR evidence wiring can be asserted."""

    def __init__(self, spec=None):
        super().__init__(spec)
        self.context = None

    async def interpret_plan(self, image_bytes, mime_type, context=None):
        self.context = context
        return self.spec


def _patch(monkeypatch, provider):
    monkeypatch.setattr(projects, "get_provider", lambda: provider)


def test_sparse_ai_spec_becomes_renderable_model(monkeypatch, tmp_path, tmp_path_factory):
    _patch(monkeypatch, FakeProvider({"architectural_style": "malnad"}))
    # Redirect storage to a temporary directory.
    from backend.storage import store
    monkeypatch.setattr(store, "HOUSES_DIR", tmp_path)

    res = client.post("/api/projects", json={
        "description": "A Malnad house", "architectural_style": "malnad",
        "plot_width": 15, "plot_depth": 12,
    })
    assert res.status_code == 200, res.text
    data = res.json()
    assert data["has_model"] is True
    assert data["warnings"] == []
    project_dir = tmp_path / data["id"]
    source = (project_dir / "house.js").read_text()
    assert "walls: []," not in source and "rooms: []," not in source
    assert "roof:" in source and "verandahs:" in source
    # Plot dimensions were honoured rather than the fixed 12 x 9 m template.
    assert "[0.0, 0.0, 15.0, 0.287]" in source or "15.0" in source


def test_ai_feet_geometry_is_converted_even_when_user_plot_is_metres(monkeypatch, tmp_path):
    _patch(monkeypatch, FakeProvider({
        "plot": {"width": 40, "depth": 60, "units": "ft"},
        "rooms": [{
            "id": "living", "name": "Living",
            "polygon": [[0, 0], [10, 0], [10, 8], [0, 8]],
        }],
    }))
    from backend.storage import store
    monkeypatch.setattr(store, "HOUSES_DIR", tmp_path)

    res = client.post("/api/projects", json={
        "description": "A room", "plot_width": 12, "plot_depth": 9,
        "plot_units": "m",
    })
    assert res.status_code == 200, res.text
    spec = res.json()["spec"]
    assert spec["plot"] == {"width": 12.0, "depth": 9.0, "units": "m"}
    assert max(p[0] for p in spec["rooms"][0]["polygon"]) == 3.048


def test_ai_failure_still_creates_a_model_with_a_warning(monkeypatch, tmp_path):
    _patch(monkeypatch, FakeProvider(error=RuntimeError("offline")))
    from backend.storage import store
    monkeypatch.setattr(store, "HOUSES_DIR", tmp_path)

    res = client.post("/api/projects", json={"description": "A house", "architectural_style": "malnad"})
    assert res.status_code == 200, res.text
    data = res.json()
    assert data["has_model"] is True
    assert any("AI generation unavailable" in w for w in data["warnings"])
    assert (tmp_path / data["id"] / "house.js").exists()


def test_delete_project_removes_files(monkeypatch, tmp_path):
    _patch(monkeypatch, FakeProvider({"architectural_style": "malnad"}))
    from backend.storage import store
    monkeypatch.setattr(store, "HOUSES_DIR", tmp_path)
    created = client.post("/api/projects", json={"description": "A house"}).json()
    project_dir = tmp_path / created["id"]
    assert project_dir.exists()
    res = client.delete("/api/projects/" + created["id"])
    assert res.status_code == 200
    assert not project_dir.exists()
    assert client.delete("/api/projects/" + created["id"]).status_code == 404


def test_uploaded_plan_passes_local_ocr_evidence_to_vision(monkeypatch, tmp_path):
    if not shutil.which("tesseract"):
        return
    provider = ContextProvider({
        "plot": {"width": 12, "depth": 9, "units": "m"},
        "rooms": [{"id": "kitchen", "name": "Kitchen",
                   "polygon": [[0, 0], [6, 0], [6, 5], [0, 5]]}],
    })
    _patch(monkeypatch, provider)
    from backend.storage import store
    monkeypatch.setattr(store, "HOUSES_DIR", tmp_path)

    image = Image.new("RGB", (900, 300), "white")
    try:
        font = ImageFont.truetype("/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf", 64)
    except OSError:
        font = None
    ImageDraw.Draw(image).text((60, 90), "KITCHEN", fill="black", font=font)
    buffer = io.BytesIO()
    image.save(buffer, format="PNG")

    res = client.post(
        "/api/projects",
        files={"file": ("plan.png", buffer.getvalue(), "image/png")},
        data={"plot_width": 12, "plot_depth": 9, "plot_units": "m"},
    )
    assert res.status_code == 200, res.text
    hints = provider.context["ocr_hints"]
    assert "KITCHEN" in hints["labels"]
    evidence = res.json()["spec"]["metadata"]["vision_evidence"]
    assert evidence["ocr"]["labels"] == hints["labels"]
    assert evidence["reviewed"] is False


def test_review_corrections_regenerate_the_model(monkeypatch, tmp_path):
    _patch(monkeypatch, FakeProvider({
        "plot": {"width": 12, "depth": 9, "units": "m"},
        "rooms": [{"id": "living", "name": "Living",
                   "polygon": [[0, 0], [4, 0], [4, 4], [0, 4]]}],
    }))
    from backend.storage import store
    monkeypatch.setattr(store, "HOUSES_DIR", tmp_path)
    created = client.post("/api/projects", json={
        "description": "A compact house", "plot_width": 12, "plot_depth": 9,
    }).json()

    res = client.post("/api/projects/" + created["id"] + "/review", json={
        "plot_width": 18,
        "plot_depth": 12,
        "room_names": {"living": "Library"},
    })
    assert res.status_code == 200, res.text
    data = res.json()
    spec = data["spec"]
    assert spec["plot"] == {"width": 18.0, "depth": 12.0, "units": "m"}
    assert spec["rooms"][0]["name"] == "Library"
    # Uniform refit: min(18/12, 12/9) = 1.333, centred in the wider plot.
    assert abs(spec["rooms"][0]["polygon"][0][0] - 1.0) < 0.01
    assert data["has_model"] is True

    evidence = spec["metadata"]["vision_evidence"]
    assert evidence["reviewed"] is True
    assert "plot dimensions" in evidence["corrections"]
    assert "Library" in (tmp_path / created["id"] / "house.js").read_text()


def test_zero_thickness_ai_walls_become_real_rectangles():
    spec = HouseSpec.model_validate({
        "walls": [
            {"rect": [0, 0, 10, 0]}, {"rect": [0, 10, 10, 10]},
            {"rect": [0, 0, 0, 10]}, {"rect": [10, 0, 10, 10]},
        ]
    })
    prepared = prepare_spec(spec.model_dump())
    assert len(prepared.walls) == 4
    for wall in prepared.walls:
        x1, y1, x2, y2 = wall.rect
        assert (x2 - x1 >= 0.2) or (y2 - y1 >= 0.2)


def test_rooms_without_walls_get_enclosed():
    spec = HouseSpec.model_validate({
        "architectural_style": "malnad",
        "rooms": [{"id": "living", "name": "Living", "polygon": [[0, 0], [4, 0], [4, 4], [0, 4]]}],
    })
    prepared = prepare_spec(spec.model_dump())
    assert len(prepared.walls) == 4
    assert all(len(w.rect) == 4 for w in prepared.walls)
