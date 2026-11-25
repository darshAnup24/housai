"""Abstract AI provider interface."""

from __future__ import annotations

from abc import ABC, abstractmethod
from typing import Any


class BaseAIProvider(ABC):
    """Interface for AI providers that turn natural language or images into house specs."""

    @abstractmethod
    async def generate_spec(self, text: str, context: dict[str, Any] | None = None) -> dict[str, Any]:
        """Convert a natural-language house description into a structured house specification."""

    @abstractmethod
    async def interpret_plan(self, image_bytes: bytes, mime_type: str,
                             context: dict[str, Any] | None = None) -> dict[str, Any]:
        """Interpret an uploaded floor-plan image/PDF into a structured house specification."""

    @abstractmethod
    async def modify_spec(self, spec: dict[str, Any], instruction: str) -> dict[str, Any]:
        """Apply a natural-language modification instruction to an existing house specification."""
