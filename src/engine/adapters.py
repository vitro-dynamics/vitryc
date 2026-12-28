"""Validate the local JSON format before constructing normalized evidence."""

import json
from typing import Any


def _fields(obj, *expected):
    if not isinstance(obj, dict) or set(obj) != set(expected):
        raise ValueError("Expected exactly these fields: " + ", ".join(expected))


def _id(value):
    if not isinstance(value, str) or not value.strip() or value != value.strip():
        raise ValueError("Identifiers must be nonblank strings without outer whitespace")
    return value


def _int(value):
    if type(value) is not int or value < 0:
        raise ValueError("Times and amounts must be nonnegative integers")
    return value


def _unique(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError("Repeated JSON key: " + key)
        result[key] = value
    return result


def document(text: str) -> Any:
    return json.loads(text, object_pairs_hook=_unique)


def policy_input(text):
    obj = document(text)
    _fields(obj, "rules", "evidence")
    return obj
