"""Groq AI provider — primary provider for VIZU.

Uses the Groq OpenAI-compatible Chat Completions API with JSON mode. Text
responses are validated against HouseSpec here; vision responses are normalised
by the provider chain before validation because they may contain pixel geometry.
The chain falls back to Gemini if Groq is unavailable or returns invalid data.
API keys are only read from the environment, never from requests.
"""

from __future__ import annotations

import asyncio
import base64
import json
import os
from typing import Any

from groq import AsyncGroq
from pydantic import ValidationError

from backend.ai.base_provider import BaseAIProvider
from backend.ai.json_utils import repair_truncated_json
from backend.ai.prompts import (
    MODIFY_SPEC_SYSTEM, TEXT_TO_SPEC_SYSTEM, VISION_TO_SPEC_SYSTEM, vision_context_note,
)
from backend.config import groq_api_keys, load_env
from backend.validation.schemas import HouseSpec

DEFAULT_MODEL = "openai/gpt-oss-120b"
DEFAULT_VISION_MODEL = "qwen/qwen3.8-27b"


class GroqProvider(BaseAIProvider):
    """Groq-backed implementation of BaseAIProvider (text and image input)."""

    def __init__(self, api_key: str | None = None, model: str | None = None,
                 vision_model: str | None = None, name: str | None = None):
        load_env()
        self.api_key = api_key or (groq_api_keys() or [None])[0]
        if not self.api_key:
            raise RuntimeError("GROQ_API_KEYS / GROQ_API_KEY environment variable is required")
        self.name = name or "groq"
        self.model = model or os.getenv("GROQ_MODEL") or DEFAULT_MODEL
        self.vision_model = vision_model or os.getenv("GROQ_VISION_MODEL") or DEFAULT_VISION_MODEL
        self._client = AsyncGroq(api_key=self.api_key, max_retries=1)

    async def generate_spec(self, text: str, context: dict[str, Any] | None = None) -> dict[str, Any]:
        context = context or {}
        style = context.get("architectural_style", "generic")
        return await self._json_completion(
            TEXT_TO_SPEC_SYSTEM,
            f"Architectural style preference: {style}\n\nUser description:\n{text}\n\nOutput JSON:",
        )

    async def interpret_plan(self, image_bytes: bytes, mime_type: str,
                             context: dict[str, Any] | None = None) -> dict[str, Any]:
        if len(image_bytes) > 20 * 1024 * 1024:
            raise ValueError("Floor-plan image exceeds Groq's 20 MB image limit")
        context = context or {}
        context_note = vision_context_note(context)
        b64 = base64.b64encode(image_bytes).decode("ascii")
        content = [
            {"type": "text", "text": VISION_TO_SPEC_SYSTEM + "\n\n" + context_note + "\nInterpret this floor plan and output compact JSON:"},
            {"type": "image_url", "image_url": {"url": f"data:{mime_type};base64,{b64}"}},
        ]
        # Vision output is normalised (pixel→metre, wrapped envelopes) by the
        # provider chain, so raw HouseSpec validation would reject valid plans.
        return await self._json_completion(None, content, model=self.vision_model,
                                           max_tokens=1800, validate=False)

    async def modify_spec(self, spec: dict[str, Any], instruction: str) -> dict[str, Any]:
        return await self._json_completion(
            MODIFY_SPEC_SYSTEM,
            f"Existing specification:\n{json.dumps(spec)}\n\nModification instruction:\n{instruction}\n\nOutput JSON:",
        )

    async def _json_completion(self, system: str | None, user: Any, *, model: str | None = None,
                               max_tokens: int = 16384, validate: bool = True) -> dict[str, Any]:
        messages: list[dict[str, Any]] = []
        if system:
            messages.append({"role": "system", "content": system})
        messages.append({"role": "user", "content": user})

        last_error: Exception | None = None
        for attempt in range(2):
            try:
                completion = await self._client.chat.completions.create(
                    model=model or self.model,
                    messages=messages,
                    temperature=0.2,
                    max_completion_tokens=max_tokens,
                    response_format={"type": "json_object"},
                )
                text = (completion.choices[0].message.content or "").strip()
                if text.startswith("```"):
                    text = text.split("```", 2)[1].removeprefix("json").strip()
                text = repair_truncated_json(text) or text
                data = json.loads(text)
                if not isinstance(data, dict):
                    raise ValueError("Groq returned JSON that is not an object")
                if validate:
                    HouseSpec.model_validate(data)
                return data
            except (json.JSONDecodeError, ValueError, ValidationError, TypeError) as exc:
                last_error = exc
                if attempt == 0:
                    await asyncio.sleep(0.5)
        raise RuntimeError(f"Groq did not return a valid house spec: {last_error}")

    async def close(self) -> None:
        await self._client.close()
