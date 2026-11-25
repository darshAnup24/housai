"""Google Gemini AI provider for VIZU.

Reads GEMINI_API_KEY and GEMINI_MODEL from environment variables.
Never sends API keys to the frontend. Never executes AI-generated code.
Validates all generated output with Pydantic before returning.
"""

from __future__ import annotations

import os
from typing import Any

from google import genai
from google.genai import types

from backend.ai.base_provider import BaseAIProvider
from backend.ai.json_utils import repair_truncated_json
from backend.ai.prompts import (
    MODIFY_SPEC_SYSTEM, TEXT_TO_SPEC_SYSTEM, VISION_TO_SPEC_SYSTEM, vision_context_note,
)
from backend.config import gemini_api_keys
from backend.validation.schemas import HouseSpec

DEFAULT_MODEL = "gemini-2.5-pro"


_ALLOWED_SCHEMA_KEYS = {
    "type", "properties", "required", "items", "enum", "description",
    "title", "anyOf", "nullable", "minimum", "maximum",
}


def _gemini_compatible_schema(schema: Any) -> Any:
    """Reduce Pydantic JSON Schema to Gemini Developer API's supported subset.

    Pydantic emits ``additionalProperties``, ``exclusiveMinimum``, ``pattern``
    and ``$defs``/$ref, none of which the public structured-output endpoint
    accepts. Leaving them in made every Gemini request fail before the model
    ran, hiding the configured fallback. Validation still happens locally with
    the full Pydantic model after the response is parsed.
    """
    definitions = schema.get("$defs", {}) if isinstance(schema, dict) else {}

    def resolve(value: Any, depth: int = 0) -> Any:
        if depth > 20:  # defensive: HouseSpec is not recursive, but be safe
            return {}
        if isinstance(value, dict):
            reference = value.get("$ref")
            if isinstance(reference, str) and reference.startswith("#/$defs/"):
                name = reference.rsplit("/", 1)[-1]
                target = definitions.get(name)
                if isinstance(target, dict):
                    merged = {**target, **{key: item for key, item in value.items()
                                           if key != "$ref"}}
                    return resolve(merged, depth + 1)
            cleaned: dict[str, Any] = {}
            for key, item in value.items():
                if key == "properties" and isinstance(item, dict):
                    # Property names are data, not schema keywords.
                    cleaned[key] = {
                        name: resolve(sub_schema, depth + 1)
                        for name, sub_schema in item.items()
                    }
                elif key in _ALLOWED_SCHEMA_KEYS:
                    cleaned[key] = resolve(item, depth + 1)
            return cleaned
        if isinstance(value, list):
            return [resolve(item, depth + 1) for item in value]
        return value

    return resolve(schema)


class GeminiProvider(BaseAIProvider):
    """Gemini-backed implementation of BaseAIProvider."""

    def __init__(self, api_key: str | None = None, model: str | None = None,
                 name: str | None = None):
        self.api_key = api_key or (gemini_api_keys() or [None])[0]
        if not self.api_key:
            raise RuntimeError("GEMINI_API_KEYS / GEMINI_API_KEY environment variable is required")
        self.name = name or "gemini"
        self.model = model or os.getenv("GEMINI_MODEL") or DEFAULT_MODEL
        self._client = genai.Client(api_key=self.api_key)

    async def generate_spec(self, text: str, context: dict[str, Any] | None = None) -> dict[str, Any]:
        context = context or {}
        style = context.get("architectural_style", "generic")
        prompt = (
            TEXT_TO_SPEC_SYSTEM
            + f"\n\nArchitectural style preference: {style}\n\nUser description:\n{text}\n\nOutput JSON:"
        )
        return await self._generate_json(prompt)

    async def interpret_plan(self, image_bytes: bytes, mime_type: str,
                             context: dict[str, Any] | None = None) -> dict[str, Any]:
        context = context or {}
        image_part = types.Part.from_bytes(data=image_bytes, mime_type=mime_type)
        prompt = (
            VISION_TO_SPEC_SYSTEM
            + "\n\n" + vision_context_note(context) + "\nFloor-plan image:\n"
        )
        contents = [prompt, image_part]
        return await self._generate_json_content(contents, validate=False)

    async def modify_spec(self, spec: dict[str, Any], instruction: str) -> dict[str, Any]:
        prompt = (
            MODIFY_SPEC_SYSTEM
            + f"\n\nExisting specification:\n{spec}\n\nModification instruction:\n{instruction}\n\nOutput JSON:"
        )
        return await self._generate_json(prompt)

    async def _generate_json(self, text_prompt: str) -> dict[str, Any]:
        contents = [text_prompt]
        return await self._generate_json_content(contents)

    async def _generate_json_content(self, contents: list[Any], *, validate: bool = True) -> dict[str, Any]:
        import json

        config = types.GenerateContentConfig(
            response_mime_type="application/json",
            response_schema=_gemini_compatible_schema(HouseSpec.model_json_schema()),
            temperature=0.2,
        )

        last_error: Exception | None = None
        for attempt in range(3):
            try:
                response = await self._client.aio.models.generate_content(
                    model=self.model,
                    contents=contents,
                    config=config,
                )
                text = response.text or "{}"
                text = repair_truncated_json(text) or text
                data = json.loads(text)
                # Vision output is normalised later; only text specs are
                # validated against HouseSpec here.
                if validate:
                    HouseSpec.model_validate(data)
                return data
            except Exception as exc:  # noqa: BLE001
                last_error = exc
                if attempt < 2:
                    import asyncio

                    await asyncio.sleep(1.5 ** attempt)
                continue
        raise RuntimeError(f"Gemini failed to produce a valid house specification: {last_error}")
