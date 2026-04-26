from __future__ import annotations

import json
import math
from typing import Any


def sanitize_json_value(value: Any) -> Any:
    if isinstance(value, float):
        if math.isfinite(value):
            return value
        if math.isnan(value):
            return "NaN"
        return "Infinity" if value > 0 else "-Infinity"
    if isinstance(value, dict):
        return {key: sanitize_json_value(item) for key, item in value.items()}
    if isinstance(value, list):
        return [sanitize_json_value(item) for item in value]
    if isinstance(value, tuple):
        return [sanitize_json_value(item) for item in value]
    return value


def dumps_json(payload: Any) -> str:
    return json.dumps(sanitize_json_value(payload), ensure_ascii=False, allow_nan=False)


def dump_json(payload: Any, fp) -> None:
    json.dump(sanitize_json_value(payload), fp, ensure_ascii=False, allow_nan=False)
