# -*- coding: utf-8 -*-

"""
mygeotab.serializers
~~~~~~~~~~~~~~~~~~~~

JSON serialization and deserialization helper objects for the MyGeotab API.
"""

from __future__ import annotations

import json
import re
from typing import Any

import arrow

from . import dates

use_rapidjson = False
try:
    import rapidjson

    DATETIME_MODE = rapidjson.DM_SHIFT_TO_UTC | rapidjson.DM_ISO8601

    use_rapidjson = True
except ImportError:
    pass

DATETIME_REGEX = re.compile(r"^\d{4}\-\d{2}\-\d{2}")


def json_serialize(obj: Any) -> str:
    if use_rapidjson:
        return rapidjson.dumps(obj, default=object_serializer)  # type: ignore[no-any-return]
    return json.dumps(obj, default=object_serializer, separators=(",", ":"))


def json_deserialize(json_str: str) -> Any:
    if use_rapidjson:
        return rapidjson.loads(json_str, datetime_mode=DATETIME_MODE)
    return json.loads(json_str, object_hook=object_deserializer)


def object_serializer(obj: Any) -> Any:
    """Helper to serialize a field into a compatible MyGeotab object.

    :param obj: The object.
    """
    if hasattr(obj, "isoformat"):
        return dates.format_iso_datetime(obj)
    else:
        # Let the base class default method raise the TypeError
        return json.JSONEncoder.default(obj)  # type: ignore[call-arg]


def object_deserializer(obj: dict[str, Any]) -> dict[str, Any]:
    """Helper to deserialize a raw result dict into a proper dict.

    :param obj: The dict.
    """
    for key, val in obj.items():
        if isinstance(val, str) and DATETIME_REGEX.search(val):
            try:
                obj[key] = dates.localize_datetime(arrow.get(val).datetime)
            except (ValueError, arrow.parser.ParserError):
                obj[key] = val
    return obj
