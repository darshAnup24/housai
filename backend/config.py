"""Environment configuration for the VIZU backend.

Keys are read from backend/.env (preferred) and the repository-root .env, or
from the process environment. Values already set in the environment win.
.env files are gitignored; secrets are never sent to the browser.
"""

from __future__ import annotations

import os
from pathlib import Path

BACKEND_DIR = Path(__file__).resolve().parent
REPO_ROOT = BACKEND_DIR.parent
ENV_FILES = (BACKEND_DIR / ".env", REPO_ROOT / ".env")

_loaded = False


def load_env(*, force: bool = False) -> None:
    """Load simple KEY=value pairs from .env files once (no extra dependency)."""
    global _loaded
    if _loaded and not force:
        return
    for path in ENV_FILES:
        if not path.is_file():
            continue
        for raw in path.read_text(encoding="utf-8").splitlines():
            line = raw.strip()
            if not line or line.startswith("#") or "=" not in line:
                continue
            key, value = line.split("=", 1)
            key, value = key.strip(), value.strip().strip('"').strip("'")
            if key and (key not in os.environ or os.environ[key] == ""):
                os.environ[key] = value
    _loaded = True


def _split_keys(raw: str | None) -> list[str]:
    """Parse a comma- or newline-separated list of API keys."""
    if not raw:
        return []
    return [part for part in (item.strip() for item in raw.replace("\n", ",").split(",")) if part]


def api_keys(primary_var: str, list_var: str) -> list[str]:
    """Return unique keys from the list variable first, then the legacy single key."""
    load_env()
    keys = _split_keys(os.getenv(list_var)) + _split_keys(os.getenv(primary_var))
    seen: set[str] = set()
    unique: list[str] = []
    for key in keys:
        if key not in seen:
            seen.add(key)
            unique.append(key)
    return unique


def groq_api_keys() -> list[str]:
    """All configured Groq keys, in the order they should be tried."""
    return api_keys("GROQ_API_KEY", "GROQ_API_KEYS")


def gemini_api_keys() -> list[str]:
    """All configured Gemini keys, in the order they should be tried."""
    return api_keys("GEMINI_API_KEY", "GEMINI_API_KEYS")


def _provider_labels(prefix: str, count: int) -> list[str]:
    return [prefix if index == 0 else f"{prefix}-{index + 1}" for index in range(count)]


def configured_providers() -> list[str]:
    """Return provider labels whose keys are available, in fallback order."""
    return (
        _provider_labels("groq", len(groq_api_keys()))
        + _provider_labels("gemini", len(gemini_api_keys()))
    )


def redacted_status() -> dict:
    """Provider names only — safe to expose on /health; never includes keys."""
    return {"configured": configured_providers(), "order": ["groq", "gemini"]}
