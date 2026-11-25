"""Shared AI provider factory: every Groq key in order, then Gemini keys.

Both providers implement the same BaseAIProvider contract. The chain retries the
next key when one is unavailable, rate-limited or returns an invalid spec, so a
single quota or provider outage does not block house generation. Floor-plan
results are cross-checked against a second provider family when available: the
geometrically sounder spec wins instead of the first JSON blob. No API key is
sent to, or logged by, the browser; health reports labels only.
"""

from __future__ import annotations

import re
from copy import deepcopy
from typing import Any

from backend.ai.base_provider import BaseAIProvider
from backend.ai.gemini import GeminiProvider
from backend.ai.groq import GroqProvider
from backend.config import gemini_api_keys, groq_api_keys, load_env, redacted_status
from backend.geometry.defaults import normalize_vision_spec
from backend.geometry.validator import validate_spec
from backend.validation.schemas import HouseSpec

load_env()

_chain: ProviderChain | None = None
_construction_errors: list[str] = []


def _family(provider: BaseAIProvider) -> str:
    """Provider family, ignoring numbered keys (groq-2 → groq)."""
    name = getattr(provider, "name", None) or type(provider).__name__.removesuffix("Provider").lower()
    return str(name).lower().split("-", 1)[0]


def _name_set(spec: HouseSpec) -> set[str]:
    return {
        re.sub(r"[^a-z0-9]+", " ", room.name.lower()).strip() or room.id.lower()
        for room in spec.rooms
    }


def _tokens(value: Any) -> list[str]:
    return [token for token in re.findall(r"[a-z0-9]+", str(value).lower()) if token]


def _polygon_area(polygon: list[list[float]]) -> float:
    if len(polygon) < 3:
        return 0.0
    twice = sum(
        polygon[i][0] * polygon[(i + 1) % len(polygon)][1]
        - polygon[(i + 1) % len(polygon)][0] * polygon[i][1]
        for i in range(len(polygon))
    )
    return abs(twice) / 2.0


def _ocr_support(spec: HouseSpec, hints: dict[str, Any]) -> tuple[int, int]:
    """Count OCR labels visibly supported by at least one proposed room."""
    labels = [str(label) for label in (hints.get("labels") or []) if str(label).strip()]
    if not labels:
        return 0, 0
    aliases = {
        "bed": "bedroom", "rms": "rooms", "kit": "kitchen", "kitch": "kitchen",
        "toi": "toilet", "wc": "toilet", "veranda": "verandah", "lv": "living",
        "liv": "living", "dyng": "dining", "drw": "drawing",
    }
    room_tokens = [
        set(_tokens(room.name)) | set(_tokens(room.id))
        for room in spec.rooms
    ]
    supported = 0
    for label in labels:
        tokens = {aliases.get(token, token) for token in _tokens(label)}
        tokens = {token for token in tokens if len(token) >= 3}
        if any(tokens & room_set for room_set in room_tokens):
            supported += 1
    return supported, len(labels)


def _aligned_walls(spec: HouseSpec) -> int:
    """Count walls that follow a real room edge rather than floating in space."""
    room_edges: list[tuple[str, float, float, float]] = []
    for room in spec.rooms:
        for index, point in enumerate(room.polygon):
            end = room.polygon[(index + 1) % len(room.polygon)]
            x1, y1 = float(point[0]), float(point[1])
            x2, y2 = float(end[0]), float(end[1])
            if abs(y1 - y2) <= abs(x1 - x2):
                room_edges.append(("h", (y1 + y2) / 2.0, min(x1, x2), max(x1, x2)))
            else:
                room_edges.append(("v", (x1 + x2) / 2.0, min(y1, y2), max(y1, y2)))

    aligned = 0
    for wall in spec.walls:
        x1, y1, x2, y2 = (float(value) for value in wall.rect)
        horizontal = abs(y2 - y1) <= abs(x2 - x1)
        axis = "h" if horizontal else "v"
        line = (y1 + y2) / 2.0 if horizontal else (x1 + x2) / 2.0
        start, end = (min(x1, x2), max(x1, x2)) if horizontal else (min(y1, y2), max(y1, y2))
        for edge_axis, edge_line, edge_start, edge_end in room_edges:
            overlap = min(end, edge_end) - max(start, edge_start)
            if edge_axis == axis and abs(line - edge_line) <= 0.35 and overlap >= 0.4:
                aligned += 1
                break
    return aligned


def _spec_quality(spec: HouseSpec, context: dict[str, Any] | None = None) -> float:
    """Score vision candidates against local, deterministic evidence.

    Room count alone used to win, which rewarded hallucinated extra rooms. This
    score rewards plausible coverage, real wall alignment and local OCR support,
    while penalising validator warnings or rooms outside the user's plot.
    """
    context = context or {}
    problems = validate_spec(spec)
    score = -12.0 * min(len(problems), 8)
    score += min(len(spec.rooms), 20) * 4.0

    if spec.walls:
        score += 6.0
        score += min(_aligned_walls(spec), 8) * 1.5
    if spec.doors:
        score += 2.0
    if spec.windows:
        score += 2.0

    if spec.plot:
        plot_area = float(spec.plot.width) * float(spec.plot.depth)
        area = sum(_polygon_area(room.polygon) for room in spec.rooms)
        ratio = area / max(plot_area, 1e-6)
        if ratio < 0.12 or ratio > 1.5:
            score -= 18.0
        elif ratio < 0.25 or ratio > 1.15:
            score -= 7.0
        else:
            score += 10.0
        outside = sum(
            1 for room in spec.rooms for x, y in room.polygon
            if x < -0.05 or y < -0.05
            or x > float(spec.plot.width) + 0.05 or y > float(spec.plot.depth) + 0.05
        )
        score -= min(outside, 10) * 4.0

    hints = context.get("ocr_hints") if isinstance(context.get("ocr_hints"), dict) else {}
    supported, total = _ocr_support(spec, hints)
    score += min(supported, 8) * 6.0
    if total:
        score -= min(total - supported, 4) * 4.0
        if float(hints.get("confidence") or 0) >= 50 and total >= 2 and len(spec.rooms) > total + 3:
            score -= 10.0

    score += float(spec.metadata.confidence or 0) * 3.0
    return round(score, 3)


def _agreement(specs: list[HouseSpec]) -> float:
    if len(specs) < 2:
        return 1.0
    primary = _name_set(specs[0])
    return max(
        (len(primary & _name_set(other)) / max(1, len(primary | _name_set(other)))
         for other in specs[1:]),
        default=0.0,
    )


def _review_reasons(spec: HouseSpec, candidates: list[HouseSpec],
                    context: dict[str, Any] | None = None) -> list[str]:
    """Explain why a plan should be confirmed instead of silently trusted."""
    context = context or {}
    reasons: list[str] = []
    hints = context.get("ocr_hints") if isinstance(context.get("ocr_hints"), dict) else {}
    labels = list(hints.get("labels") or [])
    supported, total = _ocr_support(spec, hints)
    if hints.get("needs_review") and not total:
        reasons.append("no local OCR label was readable; check the room names")
    elif total and supported * 2 < total:
        reasons.append("local OCR labels did not match the detected rooms")

    unresolved = " ".join(str(note) for note in spec.metadata.unresolved_dimensions)
    if not (context.get("plot_width") and context.get("plot_depth")) and "dimensions estimated" in unresolved:
        reasons.append("plot scale was estimated from the drawing")

    analysis = context.get("image_analysis") if isinstance(context.get("image_analysis"), dict) else {}
    source = analysis.get("source") if isinstance(analysis.get("source"), dict) else {}
    if analysis.get("faint") or source.get("faint"):
        reasons.append("the original drawing was faint")
    if context.get("pdf_page") and int(context["pdf_page"]) > 1:
        reasons.append(f"page {context['pdf_page']} of the PDF was selected")

    if len(candidates) > 1 and _agreement(candidates) < 0.7:
        reasons.append("vision providers disagreed on room names")
    if float(spec.metadata.confidence or 0) < 0.6:
        reasons.append("vision confidence was low")
    return reasons


class ProviderChain(BaseAIProvider):
    """Try each configured provider in order until one returns a valid spec."""

    def __init__(self, providers: list[BaseAIProvider]):
        self.providers = providers

    @property
    def names(self) -> list[str]:
        return [getattr(p, "name", None) or type(p).__name__.removesuffix("Provider").lower()
                for p in self.providers]

    async def _call(self, method: str, *args: Any,
                    prepare: Any | None = None, **kwargs: Any) -> dict[str, Any]:
        failures: list[str] = []
        for provider in self.providers:
            try:
                result = await getattr(provider, method)(*args, **kwargs)
                if prepare is not None:
                    result = prepare(result)
                spec = HouseSpec.model_validate(result)
                if not spec.rooms and not spec.walls:
                    raise ValueError("spec contains no rooms or walls")
                return result
            except Exception as exc:  # noqa: BLE001 - try the next provider
                label = getattr(provider, "name", None) or type(provider).__name__
                failures.append(f"{label}: {exc}")
        raise RuntimeError("All AI providers failed: " + " | ".join(failures))

    async def generate_spec(self, text: str, context: dict[str, Any] | None = None) -> dict[str, Any]:
        return await self._call("generate_spec", text, context)

    def _vision_order(self) -> list[BaseAIProvider]:
        """Try one provider from each family first, then remaining keys."""
        ordered: list[BaseAIProvider] = []
        seen: set[str] = set()
        for provider in self.providers:
            family = _family(provider)
            if family not in seen:
                ordered.append(provider)
                seen.add(family)
        ordered.extend(provider for provider in self.providers if provider not in ordered)
        return ordered

    async def interpret_plan(self, image_bytes: bytes, mime_type: str,
                             context: dict[str, Any] | None = None) -> dict[str, Any]:
        context = context or {}
        failures: list[str] = []
        candidates: list[tuple[BaseAIProvider, dict[str, Any], HouseSpec]] = []
        families = {_family(provider) for provider in self.providers}
        order = self._vision_order()

        async def attempt(provider: BaseAIProvider) -> None:
            raw = await provider.interpret_plan(image_bytes, mime_type, context)
            normalised = normalize_vision_spec(raw, context)
            spec = HouseSpec.model_validate(normalised)
            if not spec.rooms and not spec.walls:
                raise ValueError("spec contains no rooms or walls")
            candidates.append((provider, normalised, spec))

        # One Groq-family and one Gemini-family result are enough for normal
        # plans. A close score or weak OCR evidence earns one extra opinion.
        # Keys inside a family still fall back on failure: the first healthy
        # key wins, so a rate-limited primary never blocks the family.
        called: set[BaseAIProvider] = set()
        handled_families: set[str] = set()
        for provider in order:
            family = _family(provider)
            if family in handled_families:
                continue
            handled_families.add(family)
            for family_provider in (item for item in order if _family(item) == family):
                called.add(family_provider)
                try:
                    await attempt(family_provider)
                    break
                except Exception as exc:  # noqa: BLE001 - try the next key
                    label = getattr(family_provider, "name", None) or type(family_provider).__name__
                    failures.append(f"{label}: {exc}")

        if candidates and len(families) >= 2 and len(order) > 2:
            scores = sorted((_spec_quality(spec, context) for _, _, spec in candidates), reverse=True)
            close_scores = len(scores) >= 2 and (scores[0] - scores[1]) < 12.0
            hints = context.get("ocr_hints") if isinstance(context.get("ocr_hints"), dict) else {}
            weak_ocr = bool(hints.get("needs_review")) or not hints.get("labels")
            if close_scores or weak_ocr:
                for provider in order:
                    if provider in called:
                        continue
                    try:
                        await attempt(provider)
                        break
                    except Exception as exc:  # noqa: BLE001 - keep the existing candidates
                        label = getattr(provider, "name", None) or type(provider).__name__
                        failures.append(f"{label}: {exc}")

        if not candidates:
            raise RuntimeError("All AI providers failed: " + " | ".join(failures))

        ranked = sorted(
            candidates,
            key=lambda item: _spec_quality(item[2], context),
            reverse=True,
        )
        best_provider, best_result, best_spec = ranked[0]
        result = deepcopy(best_result)
        all_specs = [spec for _, _, spec in ranked]
        other_specs = [spec for provider, _, spec in ranked if provider is not best_provider]
        metadata = result.setdefault("metadata", {})

        if len(candidates) > 1:
            agreement = _agreement(all_specs)
            unresolved = list(metadata.get("unresolved_dimensions") or [])
            if agreement >= 0.8:
                metadata["confidence"] = min(
                    1.0, max(float(metadata.get("confidence") or 0), 0.9)
                )
            else:
                note = "vision providers disagreed on the room layout; review the uploaded plan"
                if note not in unresolved:
                    unresolved.append(note)
                metadata["unresolved_dimensions"] = unresolved
            metadata["agreement"] = round(agreement, 3)

        reasons = _review_reasons(best_spec, all_specs, context)
        hints = context.get("ocr_hints") if isinstance(context.get("ocr_hints"), dict) else {}
        analysis = context.get("image_analysis") if isinstance(context.get("image_analysis"), dict) else {}
        metadata["needs_review"] = bool(reasons)
        metadata["vision_evidence"] = {
            "ocr": deepcopy(hints),
            "image_analysis": deepcopy(analysis),
            "pdf_page": context.get("pdf_page"),
            "providers": [getattr(provider, "name", _family(provider)) for provider, _, _ in ranked],
            "candidate_count": len(candidates),
            "selected_score": _spec_quality(best_spec, context),
            "review_reasons": reasons,
            "reviewed": False,
        }
        return result

    async def modify_spec(self, spec: dict[str, Any], instruction: str) -> dict[str, Any]:
        return await self._call("modify_spec", spec, instruction)


def reset_provider() -> None:
    """Rebuild the chain (used by tests and after changing environment keys)."""
    global _chain, _construction_errors
    load_env(force=True)
    _chain = None
    _construction_errors = []


def get_provider() -> ProviderChain:
    """Return the cached provider chain, constructing it on first use."""
    global _chain, _construction_errors
    if _chain is not None:
        return _chain

    providers: list[BaseAIProvider] = []
    errors: list[str] = []
    for index, key in enumerate(groq_api_keys()):
        label = "groq" if index == 0 else f"groq-{index + 1}"
        try:
            providers.append(GroqProvider(api_key=key, name=label))
        except Exception as exc:  # noqa: BLE001 - try the next key/provider
            errors.append(f"{label}: {exc}")
    for index, key in enumerate(gemini_api_keys()):
        label = "gemini" if index == 0 else f"gemini-{index + 1}"
        try:
            providers.append(GeminiProvider(api_key=key, name=label))
        except Exception as exc:  # noqa: BLE001 - try the next key/provider
            errors.append(f"{label}: {exc}")

    if not providers:
        raise RuntimeError(
            "No AI provider configured. Set GROQ_API_KEYS / GROQ_API_KEY (primary) "
            "or GEMINI_API_KEYS / GEMINI_API_KEY (fallback)."
            + (" Details: " + " | ".join(errors) if errors else "")
        )
    _chain, _construction_errors = ProviderChain(providers), errors
    return _chain


def provider_status() -> dict[str, Any]:
    """Health information: provider names only, never keys or key values."""
    status = redacted_status()
    try:
        status["active"] = get_provider().names
    except Exception as exc:  # noqa: BLE001 - health must not fail when no key is set
        status["active"] = []
        status["error"] = str(exc)
    if _construction_errors:
        status["constructionErrors"] = _construction_errors
    return status
