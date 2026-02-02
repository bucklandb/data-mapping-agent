"""Validation helpers for mappings."""

from __future__ import annotations

from collections import Counter
from typing import Dict, List, Sequence

from .schema import MappingOutput


def validate_warnings(
    output: MappingOutput,
    inferred_types: Dict[str, str],
    target_types: Dict[str, str | None],
    fail_on_collision: bool = False,
) -> List[str]:
    warnings: List[str] = []

    target_ids = [mapping.target_id for mapping in output.mappings]
    collisions = [target_id for target_id,
                  count in Counter(target_ids).items() if count > 1]
    if collisions:
        warnings.append(f"Target collisions detected: {', '.join(collisions)}")
        if fail_on_collision:
            raise ValueError("Duplicate target_id mappings detected")

    for mapping in output.mappings:
        expected = target_types.get(mapping.target_id)
        inferred = inferred_types.get(mapping.source_column)
        if expected and inferred and expected != inferred:
            warnings.append(
                f"Type mismatch: {mapping.source_column} inferred {inferred} vs expected {expected}"
            )
        if mapping.confidence < 0.5:
            warnings.append(
                f"Low confidence ({mapping.confidence:.2f}) for {mapping.source_column}"
            )
    return warnings
