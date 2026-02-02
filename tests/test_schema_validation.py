from datetime import datetime, timezone

import pytest

from data_mapping_agent.schema import MappingOutput, Transform, validate_mapping_output


def test_confidence_out_of_range() -> None:
    payload = {
        "version": "0.1",
        "source_file": "source.csv",
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "mappings": [
            {
                "source_column": "Age",
                "target_id": "age",
                "target_label": "Age",
                "confidence": 1.5,
                "transform": {"type": "none", "params": {}},
                "rationale": "Bad confidence",
            }
        ],
        "unmapped": [],
        "warnings": [],
    }

    with pytest.raises(Exception):
        validate_mapping_output(payload)
