"""Turns what Dify passes a tool into the API's path, query string and JSON body.

Dify forms and agents hand over strings, numbers and booleans, so the richer API fields arrive as text:
lists as JSON arrays or comma-separated, objects as JSON or `A=B` pairs, and nullable numbers as a number or `none`.
An empty value means "not given": the API keeps its default, or on an update the current setting.
"""

from __future__ import annotations

import json
import re
from typing import Any
from urllib.parse import quote

from .operations import Operation

NONE_WORDS = {"none", "null", "off", "no limit", "unlimited", "direct"}
TRUE_WORDS = {"true", "yes", "1", "on"}
FALSE_WORDS = {"false", "no", "0", "off"}
UUID = re.compile(r"^[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}$")


class ParameterError(Exception):
    """A tool argument the plugin can't send, worded so the model or person can fix it."""


def _empty(value: Any) -> bool:
    return value is None or (isinstance(value, str) and not value.strip())


def _number(name: str, value: Any) -> float:
    if isinstance(value, bool):
        raise ParameterError(f"{name} must be a number.")
    if isinstance(value, int | float):
        return value
    try:
        return float(str(value).strip())
    except ValueError:
        raise ParameterError(f"{name} must be a number, not {value!r}.") from None


def _integer(name: str, value: Any) -> int:
    number = _number(name, value)
    if float(number) != int(number):
        raise ParameterError(f"{name} must be a whole number, not {value!r}.")
    return int(number)


def _boolean(name: str, value: Any) -> bool:
    if isinstance(value, bool):
        return value
    word = str(value).strip().lower()
    if word in TRUE_WORDS:
        return True
    if word in FALSE_WORDS:
        return False
    raise ParameterError(f"{name} must be true or false, not {value!r}.")


def _json(name: str, text: str, kind: type) -> Any:
    try:
        parsed = json.loads(text)
    except ValueError:
        raise ParameterError(f"{name} is not valid JSON: {text[:80]!r}.") from None
    if not isinstance(parsed, kind):
        raise ParameterError(f"{name} must be a JSON {'array' if kind is list else 'object'}.")
    return parsed


def _list(name: str, value: Any) -> list[Any]:
    if isinstance(value, list):
        return value
    text = str(value).strip()
    if text.startswith("["):
        return _json(name, text, list)
    return [part.strip() for part in re.split(r"[,\n]", text) if part.strip()]


def _object(name: str, value: Any) -> dict[str, Any]:
    if isinstance(value, dict):
        return value
    text = str(value).strip()
    if text.startswith("{"):
        return _json(name, text, dict)
    pairs: dict[str, Any] = {}
    for part in re.split(r"[,\n]", text):
        if not part.strip():
            continue
        if "=" not in part:
            raise ParameterError(f"{name} takes a JSON object or pairs like XAUUSD=GOLD, not {part.strip()!r}.")
        key, _, mapped = part.partition("=")
        pairs[key.strip()] = mapped.strip()
    return pairs


def convert(name: str, kind: str, value: Any) -> Any:
    """``value`` as the API expects it for a field of ``kind`` (see scripts/generate.py ``kind_of``)."""
    if kind in ("nullable_number", "nullable_integer"):
        if isinstance(value, str) and value.strip().lower() in NONE_WORDS:
            return None
        return _integer(name, value) if kind == "nullable_integer" else _number(name, value)
    if kind == "number":
        return _number(name, value)
    if kind == "integer":
        return _integer(name, value)
    if kind == "boolean":
        return _boolean(name, value)
    if kind == "integer_list":
        return [_integer(name, item) for item in _list(name, value)]
    if kind == "string_list":
        return [str(item) for item in _list(name, value)]
    if kind == "object_list":
        items = _list(name, value) if not isinstance(value, str) else _json(name, str(value).strip(), list)
        if not all(isinstance(item, dict) for item in items):
            raise ParameterError(f"{name} must be a JSON array of objects.")
        return items
    if kind == "object":
        return _object(name, value)
    return str(value).strip() if isinstance(value, str) else value


def split(operation: Operation, arguments: dict[str, Any]) -> tuple[str, dict[str, str], dict[str, Any] | None]:
    """The request path, query string and body for ``operation`` called with ``arguments``."""
    path_values: dict[str, str] = {}
    query: dict[str, str] = {}
    body: dict[str, Any] = {}
    for name in operation.path_params:
        value = arguments.get(name)
        if _empty(value):
            raise ParameterError(f"{name} is required.")
        value = str(value).strip()
        if not UUID.match(value):
            raise ParameterError(f"{name} must be an ID like 6f1c2d4e-8a9b-4c3d-9e2f-1a2b3c4d5e6f, not {value!r}.")
        path_values[name] = quote(value, safe="")
    for name in operation.query_params:
        value = arguments.get(name)
        if _empty(value):
            continue
        converted = convert(name, operation.fields[name], value)
        query[name] = "true" if converted is True else "false" if converted is False else str(converted)
    for name in operation.body_fields:
        if name not in arguments:
            continue
        value = arguments[name]
        if _empty(value):
            # Not given, also for a nullable field: clearing one takes an explicit none, so a value an agent left
            # out never turns into "no limit" or "direct connection".
            continue
        body[name] = convert(name, operation.fields[name], value)
    path = operation.path.format(**path_values)
    return path, query, body if operation.has_body else None
