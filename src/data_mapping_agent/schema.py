"""Pydantic schema definitions for mapping outputs."""

from __future__ import annotations

from datetime import datetime
from typing import Dict, List, Literal

from pydantic import BaseModel, Field, field_validator

TransformType = Literal["cast", "date_parse",
                        "regex_extract", "normalize", "none"]


class Transform(BaseModel):
    type: TransformType
    params: Dict[str, object] = Field(default_factory=dict)


class MappingEntry(BaseModel):
    source_column: str
    target_id: str
    target_label: str
    confidence: float
    transform: Transform
    rationale: str

    @field_validator("confidence")
    @classmethod
    def validate_confidence(cls, value: float) -> float:
        if not 0.0 <= value <= 1.0:
            raise ValueError("confidence must be within [0,1]")
        return value


class UnmappedEntry(BaseModel):
    source_column: str
    reason: str


class MappingOutput(BaseModel):
    version: str = "0.1"
    source_file: str
    generated_at: datetime
    mappings: List[MappingEntry]
    unmapped: List[UnmappedEntry]
    warnings: List[str]


def validate_mapping_output(payload: Dict[str, object]) -> MappingOutput:
    return MappingOutput.model_validate(payload)
