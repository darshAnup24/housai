"""Regressions for plan accuracy: units, proportions, rooms, walls and openings."""

from __future__ import annotations

from backend.geometry.defaults import normalize_vision_spec, prepare_spec
from backend.geometry.validator import validate_spec


def _rects(spec):
    return [list(w.rect) for w in spec.walls]


def test_feet_spec_is_converted_to_metres_exactly_once():
    raw = {
        "plot": {"width": 40, "depth": 60, "units": "ft"},
        "rooms": [{
            "id": "living", "name": "Living",
            "polygon": [[0, 0], [10, 0], [10, 8], [0, 8]],
        }],
        "walls": [{"rect": [0, 0, 10, 0]}],
        "doors": [{"opening": [2, 0, 3, 0]}],
    }
    spec = prepare_spec(raw)

    assert spec.plot.width == 12.192
    assert spec.plot.depth == 18.288
    assert spec.plot.units == "m"
    assert max(p[0] for p in spec.rooms[0].polygon) == 3.048
    assert max(p[1] for p in spec.rooms[0].polygon) == 2.4384

    again = prepare_spec(spec.model_dump(mode="json"))
    assert again.plot.width == 12.192
    assert again.plot.depth == 18.288
    assert max(p[0] for p in again.rooms[0].polygon) == 3.048


def test_pixel_plan_keeps_aspect_ratio_and_every_polygon_vertex():
    raw = {
        "rooms": [
            {
                "id": "living", "name": "LIVING",
                "polygon": [[0, 0], [600, 0], [600, 300], [900, 300], [900, 600], [0, 600]],
            },
            {
                "id": "kitchen", "name": "KITCHEN",
                "polygon": [[900, 0], [1200, 0], [1200, 600], [900, 600]],
            },
        ],
    }
    result = normalize_vision_spec(raw, {
        "plot_width": 12, "plot_depth": 9, "plot_units": "m",
    })

    assert [r["name"] for r in result["rooms"]] == ["LIVING", "KITCHEN"]
    assert result["rooms"][0]["polygon"] == [
        [0.0, 1.5], [6.0, 1.5], [6.0, 4.5], [9.0, 4.5], [9.0, 7.5], [0.0, 7.5],
    ]
    assert result["rooms"][1]["polygon"] == [
        [9.0, 1.5], [12.0, 1.5], [12.0, 7.5], [9.0, 7.5],
    ]
    assert result["plot"] == {"width": 12.0, "depth": 9.0, "units": "m"}


def test_unit_label_without_user_dimensions_does_not_shrink_metre_plot():
    raw = {
        "plot": {"width": 12, "depth": 9, "units": "m"},
        "rooms": [{
            "id": "living", "name": "Living",
            "polygon": [[0, 0], [5, 0], [5, 4], [0, 4]],
        }],
    }
    result = normalize_vision_spec(raw, {"plot_units": "ft"})
    assert result["plot"] == {"width": 12.0, "depth": 9.0, "units": "m"}
    assert result["rooms"][0]["polygon"][1] == [5.0, 0.0]


def test_one_existing_wall_does_not_suppress_room_partitions():
    raw = {
        "walls": [{"rect": [0, 0, 8, 0.2]}],
        "rooms": [
            {"id": "living", "name": "Living", "polygon": [[0, 0.2], [4, 0.2], [4, 4], [0, 4]]},
            {"id": "kitchen", "name": "Kitchen", "polygon": [[4, 0.2], [8, 0.2], [8, 4], [4, 4]]},
        ],
    }
    spec = prepare_spec(raw)
    rects = _rects(spec)

    assert any(
        abs(rect[0] - 3.88) < 0.05 and abs(rect[2] - 4.12) < 0.05 and rect[3] - rect[1] >= 3.75
        for rect in rects
    ), rects
    # The existing north wall is reused rather than duplicated.
    assert sum(1 for rect in rects if abs((rect[1] + rect[3]) / 2 - 0.1) < 0.16 and rect[2] - rect[0] > 7) == 1
    assert validate_spec(spec) == []


def test_missing_openings_are_generated_on_real_walls():
    spec = prepare_spec({
        "rooms": [{"id": "living", "name": "Living", "polygon": [[0, 0], [5, 0], [5, 4], [0, 4]]}],
    })
    assert spec.doors and spec.windows
    assert validate_spec(spec) == []


def test_room_on_footprint_boundary_is_not_reported_as_outside():
    spec = prepare_spec({
        "building": {"footprint": [[0, 0], [4, 0], [4, 3], [0, 3]]},
        "rooms": [{"id": "living", "name": "Living", "polygon": [[0, 0], [4, 0], [4, 3], [0, 3]]}],
    })
    assert validate_spec(spec) == []


def test_reversed_ai_wall_rects_are_canonicalised():
    spec = prepare_spec({
        "walls": [{"rect": [4, 3, 0, 3]}, {"rect": [4, 0, 4, 3]}],
    })
    assert all(w.rect[0] <= w.rect[2] and w.rect[1] <= w.rect[3] for w in spec.walls)


def test_truncated_json_is_repaired_before_validation():
    import json

    from backend.ai.json_utils import repair_truncated_json

    truncated = ('{"plot": {"width": 12, "depth": 9, "units": "m"}, '
                 '"rooms": [{"id": "living", "name": "Living", '
                 '"polygon": [[0, 0], [5, 0], [5, 4], [0, 4]]}')
    repaired = repair_truncated_json(truncated)
    assert repaired is not None
    assert json.loads(repaired)["plot"]["width"] == 12
