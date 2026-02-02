"""Column profiling utilities."""

from __future__ import annotations

from datetime import datetime
from typing import Dict, List

from dateutil.parser import parse as date_parse

from .io_utils import CsvReadResult, normalize_key


def _infer_type(values: List[str]) -> str:
    cleaned = [v for v in values if v != "" and v is not None]
    if not cleaned:
        return "string"

    def is_int(value: str) -> bool:
        try:
            int(value)
            return True
        except ValueError:
            return False

    def is_float(value: str) -> bool:
        try:
            float(value)
            return True
        except ValueError:
            return False

    def is_bool(value: str) -> bool:
        return value.strip().lower() in {"true", "false", "yes", "no", "0", "1"}

    def is_date(value: str) -> bool:
        try:
            parsed = date_parse(value)
            return parsed.time() == datetime.min.time()
        except (ValueError, OverflowError):
            return False

    def is_datetime(value: str) -> bool:
        try:
            date_parse(value)
            return True
        except (ValueError, OverflowError):
            return False

    if all(is_int(v) for v in cleaned):
        return "integer"
    if all(is_float(v) for v in cleaned):
        return "float"
    if all(is_bool(v) for v in cleaned):
        return "boolean"
    if all(is_date(v) for v in cleaned):
        return "date"
    if all(is_datetime(v) for v in cleaned):
        return "datetime"

    unique_values = len(set(cleaned))
    if unique_values <= max(5, len(cleaned) // 5):
        return "category"

    return "string"


def profile_columns(result: CsvReadResult, sample_limit: int = 10) -> Dict[str, Dict[str, object]]:
    profiles: Dict[str, Dict[str, object]] = {}
    for header in result.headers:
        values = [row.get(header, "") for row in result.rows]
        null_count = sum(1 for v in values if v == "" or v is None)
        unique_count = len(set(v for v in values if v != "" and v is not None))
        total = len(values)
        inferred = _infer_type(values)
        sample_values = [
            v for v in values if v != "" and v is not None
        ][:sample_limit]

        profiles[header] = {
            "normalized_key": normalize_key(header),
            "inferred_type": inferred,
            "null_percentage": round(null_count / total, 4),
            "unique_percentage": round(unique_count / total, 4),
            "sample_values": sample_values,
        }
    return profiles
