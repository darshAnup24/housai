"""Offline tests for the multi-key Groq-first / Gemini-fallback provider chain."""

from __future__ import annotations

import asyncio
import json

from backend.ai.base_provider import BaseAIProvider
from backend.ai.gemini import _gemini_compatible_schema
from backend.ai.prompts import vision_context_note
from backend.ai.provider import ProviderChain, get_provider, reset_provider
from backend.config import groq_api_keys, redacted_status
from backend.validation.schemas import HouseSpec

VALID_SPEC = {
    "rooms": [
        {"id": "living", "name": "Living room",
         "polygon": [[0, 0], [4, 0], [4, 4], [0, 4]]}
    ]
}

# Typical vision-model output before normalisation: a "house" wrapper with
# pixel-coordinate wall segments rather than metre polygons.
NESTED_VISION_SPEC = {
    "house": {
        "metadata": {"source": "image", "confidence": 0.8, "unresolved_dimensions": []},
        "dimensions": {"overall_width": 1000, "overall_height": 800},
        "rooms": [
            {
                "id": "living", "name": "LIVING",
                "walls": [
                    {"start": [50, 50], "end": [500, 50]},
                    {"start": [500, 50], "end": [500, 400]},
                    {"start": [500, 400], "end": [50, 400]},
                    {"start": [50, 400], "end": [50, 50]},
                ],
            },
            {
                "id": "kitchen", "name": "KITCHEN",
                "walls": [
                    {"start": [500, 50], "end": [950, 50]},
                    {"start": [950, 50], "end": [950, 400]},
                    {"start": [950, 400], "end": [500, 400]},
                    {"start": [500, 400], "end": [500, 50]},
                ],
            },
        ],
    }
}


class FakeProvider(BaseAIProvider):
    def __init__(self, name: str, result=None, error: Exception | None = None):
        self.name = name
        self.result = result if result is not None else VALID_SPEC
        self.error = error
        self.calls: list[str] = []

    async def _call(self, method: str):
        self.calls.append(method)
        if self.error:
            raise self.error
        return self.result

    async def generate_spec(self, text, context=None):
        return await self._call("generate_spec")

    async def interpret_plan(self, image_bytes, mime_type, context=None):
        return await self._call("interpret_plan")

    async def modify_spec(self, spec, instruction):
        return await self._call("modify_spec")


def test_primary_provider_is_called_first():
    groq, gemini = FakeProvider("groq"), FakeProvider("gemini")
    result = asyncio.run(ProviderChain([groq, gemini]).generate_spec("a house"))
    assert result == VALID_SPEC
    assert groq.calls == ["generate_spec"]
    assert gemini.calls == []


def test_fallback_used_when_primary_raises():
    groq = FakeProvider("groq", error=RuntimeError("rate limited"))
    gemini = FakeProvider("gemini")
    result = asyncio.run(ProviderChain([groq, gemini]).generate_spec("a house"))
    assert result == VALID_SPEC
    assert gemini.calls == ["generate_spec"]


def test_invalid_primary_result_falls_back():
    groq = FakeProvider("groq", result={"rooms": [
        {"id": "bad", "name": "Bad", "polygon": [[0, 0]]}  # polygon needs >= 3 points
    ]})
    gemini = FakeProvider("gemini")
    result = asyncio.run(ProviderChain([groq, gemini]).modify_spec({}, "add a room"))
    assert result == VALID_SPEC
    assert gemini.calls == ["modify_spec"]


def test_nested_pixel_vision_output_becomes_distinct_rooms():
    chain = ProviderChain([FakeProvider("groq", result=NESTED_VISION_SPEC)])
    result = asyncio.run(chain.interpret_plan(
        b"png", "image/png",
        context={"plot_width": 12, "plot_depth": 9, "plot_units": "m"},
    ))
    assert len(result["rooms"]) == 2
    assert [r["name"] for r in result["rooms"]] == ["LIVING", "KITCHEN"]
    assert all(len(r["polygon"]) == 4 for r in result["rooms"])
    assert result["plot"] == {"width": 12.0, "depth": 9.0, "units": "m"}
    assert result["metadata"]["source"] == "plan"


def test_vision_cross_check_prefers_geometrically_richer_plan():
    low = FakeProvider("groq", result={
        "plot": {"width": 12, "depth": 9, "units": "m"},
        "metadata": {"source": "plan", "confidence": 0.99, "unresolved_dimensions": []},
        "rooms": [{"id": "living", "name": "Living", "polygon": [[0, 0], [12, 0], [12, 9], [0, 9]]}],
    })
    high = FakeProvider("gemini", result={
        "plot": {"width": 12, "depth": 9, "units": "m"},
        "metadata": {"source": "plan", "confidence": 0.8, "unresolved_dimensions": []},
        "rooms": [
            {"id": "living", "name": "Living", "polygon": [[0, 0], [6, 0], [6, 5], [0, 5]]},
            {"id": "kitchen", "name": "Kitchen", "polygon": [[6, 0], [12, 0], [12, 5], [6, 5]]},
            {"id": "bed1", "name": "Bed 1", "polygon": [[0, 5], [4, 5], [4, 9], [0, 9]]},
            {"id": "bed2", "name": "Bed 2", "polygon": [[4, 5], [8, 5], [8, 9], [4, 9]]},
            {"id": "bath", "name": "Bath", "polygon": [[8, 5], [10, 5], [10, 9], [8, 9]]},
            {"id": "courtyard", "name": "Courtyard", "polygon": [[10, 5], [12, 5], [12, 9], [10, 9]], "outdoor": True},
        ],
    })
    result = asyncio.run(ProviderChain([low, high]).interpret_plan(
        b"png", "image/png", context={"plot_width": 12, "plot_depth": 9, "plot_units": "m"}
    ))
    assert len(result["rooms"]) == 6
    assert low.calls == ["interpret_plan"] and high.calls == ["interpret_plan"]
    assert any("disagreed" in note for note in result["metadata"]["unresolved_dimensions"])


def test_single_provider_family_is_not_called_twice_for_verification():
    first = FakeProvider("groq", result=VALID_SPEC)
    second = FakeProvider("groq-2", result=VALID_SPEC)
    asyncio.run(ProviderChain([first, second]).interpret_plan(b"png", "image/png"))
    assert first.calls == ["interpret_plan"]
    assert second.calls == []


def test_vision_retries_another_key_in_the_same_family_on_failure():
    failed = FakeProvider("groq", error=RuntimeError("rate limited"))
    backup = FakeProvider("groq-2", result=VALID_SPEC)
    gemini = FakeProvider("gemini", error=RuntimeError("quota"))
    result = asyncio.run(ProviderChain([failed, backup, gemini]).interpret_plan(
        b"png", "image/png"
    ))
    assert [room["name"] for room in result["rooms"]] == ["Living room"]
    assert failed.calls == ["interpret_plan"]
    assert backup.calls == ["interpret_plan"]
    assert gemini.calls == ["interpret_plan"]  # cross-check still attempted


def test_empty_vision_result_falls_back_to_next_provider():
    groq = FakeProvider("groq", result={"metadata": {"source": "image"}})
    gemini = FakeProvider("gemini")
    result = asyncio.run(ProviderChain([groq, gemini]).interpret_plan(b"png", "image/png"))
    assert [r["name"] for r in result["rooms"]] == ["Living room"]
    assert result["metadata"]["source"] == "plan"
    assert gemini.calls == ["interpret_plan"]


def test_all_providers_failing_reports_both_errors():
    chain = ProviderChain([
        FakeProvider("groq", error=RuntimeError("offline")),
        FakeProvider("gemini", error=RuntimeError("quota")),
    ])
    try:
        asyncio.run(chain.interpret_plan(b"png", "image/png"))
    except RuntimeError as exc:
        assert "groq" in str(exc).lower() and "gemini" in str(exc).lower()
    else:
        raise AssertionError("expected a RuntimeError when all providers fail")


def test_gemini_schema_is_developer_api_compatible():
    schema = _gemini_compatible_schema(HouseSpec.model_json_schema())
    encoded = json.dumps(schema)
    assert "additionalProperties" not in encoded
    assert "exclusiveMinimum" not in encoded
    assert "$defs" not in encoded
    assert "plot" in schema["properties"]
    assert "rooms" in schema["properties"]


def test_vision_prompt_marks_ocr_as_unverified_evidence():
    note = vision_context_note({
        "plot_width": 12, "plot_depth": 9, "plot_units": "m",
        "ocr_hints": {
            "labels": ["KITCHEN"],
            "dimensions": [{"text": "12 ft", "metres": 3.658}],
        },
        "image_analysis": {"faint": True},
        "pdf_page": 2,
    })
    assert "KITCHEN" in note and "12 ft" in note
    assert "unverified" in note.lower()
    assert "faint" in note and "page 2" in note
    assert "trust the plan" in note


def test_ocr_supported_layout_beats_a_larger_unsupported_one():
    hints = {"labels": ["KITCHEN", "VERANDAH"], "confidence": 92, "needs_review": False}
    unsupported = FakeProvider("groq", result={
        "plot": {"width": 12, "depth": 9, "units": "m"},
        "metadata": {"source": "plan", "confidence": 0.9},
        "rooms": [
            {"id": "study", "name": "Study", "polygon": [[0, 0], [3, 0], [3, 3], [0, 3]]},
            {"id": "store", "name": "Store", "polygon": [[3, 0], [6, 0], [6, 3], [3, 3]]},
            {"id": "pooja", "name": "Pooja", "polygon": [[6, 0], [12, 0], [12, 4.5], [6, 4.5]]},
            {"id": "terrace", "name": "Terrace", "polygon": [[0, 3], [6, 3], [6, 9], [0, 9]]},
        ],
    })
    supported = FakeProvider("gemini", result={
        "plot": {"width": 12, "depth": 9, "units": "m"},
        "metadata": {"source": "plan", "confidence": 0.7},
        "rooms": [
            {"id": "kitchen", "name": "KITCHEN", "polygon": [[0, 0], [6, 0], [6, 5], [0, 5]]},
            {"id": "verandah", "name": "VERANDAH", "polygon": [[6, 0], [12, 0], [12, 9], [6, 9]], "outdoor": True},
        ],
    })
    result = asyncio.run(ProviderChain([unsupported, supported]).interpret_plan(
        b"png", "image/png",
        context={"plot_width": 12, "plot_depth": 9, "plot_units": "m", "ocr_hints": hints},
    ))
    assert [room["name"] for room in result["rooms"]] == ["KITCHEN", "VERANDAH"]
    assert result["metadata"]["vision_evidence"]["ocr"]["labels"] == ["KITCHEN", "VERANDAH"]


def test_low_confidence_plan_is_flagged_for_review():
    weak = FakeProvider("groq", result={
        "plot": {"width": 12, "depth": 9, "units": "m"},
        "metadata": {"source": "plan", "confidence": 0.3,
                     "unresolved_dimensions": ["dimensions estimated from the uploaded plan"]},
        "rooms": [{"id": "living", "name": "Living",
                   "polygon": [[0, 0], [6, 0], [6, 5], [0, 5]]}],
    })
    result = asyncio.run(ProviderChain([weak]).interpret_plan(b"png", "image/png"))
    metadata = result["metadata"]
    assert metadata["needs_review"] is True
    assert metadata["vision_evidence"]["reviewed"] is False
    assert any("confidence" in reason or "scale" in reason
               for reason in metadata["vision_evidence"]["review_reasons"])


def test_weak_ocr_evidence_can_request_a_third_provider():
    third = FakeProvider("groq-2", result={
        "plot": {"width": 12, "depth": 9, "units": "m"},
        "rooms": [{"id": "kitchen", "name": "Kitchen",
                   "polygon": [[0, 0], [6, 0], [6, 5], [0, 5]]}],
    })
    chain = ProviderChain([
        FakeProvider("groq", result=VALID_SPEC),
        FakeProvider("gemini", result=VALID_SPEC),
        third,
    ])
    asyncio.run(chain.interpret_plan(
        b"png", "image/png",
        context={"ocr_hints": {"labels": [], "confidence": 0, "needs_review": True}},
    ))
    assert third.calls == ["interpret_plan"]


def test_groq_keys_are_parsed_in_order_and_deduplicated(monkeypatch):
    monkeypatch.setenv("GROQ_API_KEYS", "key-a, key-b\nkey-c,key-a")
    monkeypatch.setenv("GROQ_API_KEY", "key-b")
    assert groq_api_keys() == ["key-a", "key-b", "key-c"]


def test_chain_builds_one_provider_per_key_then_gemini(monkeypatch):
    monkeypatch.setenv("GROQ_API_KEYS", "groq-a,groq-b,groq-c")
    monkeypatch.setenv("GROQ_API_KEY", "groq-a")
    monkeypatch.setenv("GEMINI_API_KEYS", "gemini-a")
    monkeypatch.setenv("GEMINI_API_KEY", "gemini-a")
    try:
        reset_provider()
        assert get_provider().names == ["groq", "groq-2", "groq-3", "gemini"]
        assert redacted_status()["configured"] == ["groq", "groq-2", "groq-3", "gemini"]
        assert all("groq-a" not in value for value in redacted_status().values())
    finally:
        monkeypatch.undo()
        reset_provider()
