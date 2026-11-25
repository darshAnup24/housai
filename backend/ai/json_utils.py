"""Recover JSON from models that stopped at their output-token limit."""

from __future__ import annotations

import json


def repair_truncated_json(text: str) -> str | None:
    """Return a parseable prefix when a JSON response was cut off mid-object."""
    try:
        json.loads(text)
        return text
    except (json.JSONDecodeError, TypeError):
        pass

    cleaned = text.strip()
    if not cleaned:
        return None

    # Drop an unfinished string value, then close whatever containers remain.
    in_string = False
    escaped = False
    for index, char in enumerate(cleaned):
        if escaped:
            escaped = False
        elif char == "\\" and in_string:
            escaped = True
        elif char == '"':
            in_string = not in_string
    if in_string:
        quote = cleaned.rfind('"')
        if quote <= 0:
            return None
        cleaned = cleaned[:quote]
    cleaned = cleaned.rstrip().rstrip(",")

    stack: list[str] = []
    in_string = False
    escaped = False
    for char in cleaned:
        if escaped:
            escaped = False
            continue
        if char == "\\" and in_string:
            escaped = True
            continue
        if char == '"':
            in_string = not in_string
            continue
        if in_string:
            continue
        if char in "{[":
            stack.append(char)
        elif char in "}]":
            if stack:
                stack.pop()
    repaired = cleaned + "".join("}" if item == "{" else "]" for item in reversed(stack))
    try:
        json.loads(repaired)
    except json.JSONDecodeError:
        return None
    return repaired
