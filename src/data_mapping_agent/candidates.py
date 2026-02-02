"""Candidate generation using deterministic similarity scoring."""

from __future__ import annotations

import re
from dataclasses import dataclass
from difflib import SequenceMatcher
from pathlib import Path
from typing import Dict, List, Optional, Sequence, Tuple

from .exceptions import CandidateGenerationError, TargetTermsError
from .io_utils import normalize_key, read_csv

EXPECTED_TYPES = {
    "string",
    "integer",
    "float",
    "boolean",
    "date",
    "datetime",
    "category",
}


@dataclass(frozen=True)
class TargetTerm:
    term_id: str
    label: str
    description: str
    synonyms: List[str]
    expected_type: Optional[str]

    @property
    def search_text(self) -> str:
        parts = [self.label, *self.synonyms]
        return " ".join(parts)


def load_target_terms(path: str | Path, delimiter: Optional[str] = None) -> List[TargetTerm]:
    result = read_csv(path, delimiter=delimiter)
    required = {"id", "label"}
    lower_headers = {h.lower(): h for h in result.headers}
    if not required.issubset(lower_headers.keys()):
        missing = required - set(lower_headers.keys())
        raise TargetTermsError(
            f"Target terms CSV missing required columns: {', '.join(missing)}")

    def get_value(row: Dict[str, str], name: str) -> str:
        original = lower_headers.get(name)
        return "" if original is None else row.get(original, "")

    seen_ids: set[str] = set()
    terms: List[TargetTerm] = []
    for row in result.rows:
        term_id = get_value(row, "id").strip()
        label = get_value(row, "label").strip()
        if not term_id or not label:
            raise TargetTermsError(
                "Target terms must include non-empty id and label values.")
        if term_id in seen_ids:
            raise TargetTermsError(
                f"Duplicate target term id detected: {term_id}")
        seen_ids.add(term_id)

        description = get_value(row, "description").strip()
        synonym_raw = get_value(row, "synonyms").strip()
        synonyms = [s.strip() for s in synonym_raw.split("|") if s.strip()]
        expected = get_value(row, "expected_type").strip().lower() or None
        if expected is not None and expected not in EXPECTED_TYPES:
            raise TargetTermsError(
                f"Invalid expected_type '{expected}' for target term {term_id}"
            )
        terms.append(
            TargetTerm(
                term_id=term_id,
                label=label,
                description=description,
                synonyms=synonyms,
                expected_type=expected,
            )
        )
    return terms


def _tokenize(text: str) -> List[str]:
    return [t for t in re.split(r"\W+", text.lower()) if t]


def _similarity(a: str, b: str) -> float:
    if not a or not b:
        return 0.0
    ratio = SequenceMatcher(None, a, b).ratio()
    tokens_a = set(_tokenize(a))
    tokens_b = set(_tokenize(b))
    if not tokens_a or not tokens_b:
        jaccard = 0.0
    else:
        jaccard = len(tokens_a & tokens_b) / len(tokens_a | tokens_b)
    return 0.7 * ratio + 0.3 * jaccard


def generate_candidates(
    profiles: Dict[str, Dict[str, object]],
    target_terms: Sequence[TargetTerm],
    max_candidates: int = 25,
) -> Dict[str, List[Dict[str, object]]]:
    if max_candidates <= 0:
        raise CandidateGenerationError("max_candidates must be positive")

    candidates: Dict[str, List[Dict[str, object]]] = {}
    for column, meta in profiles.items():
        column_name = str(column)
        normalized = str(meta.get("normalized_key", ""))
        inferred_type = str(meta.get("inferred_type", "string"))
        scored: List[Tuple[float, TargetTerm]] = []
        for term in target_terms:
            base_score = _similarity(
                normalized, normalize_key(term.search_text)
            )
            boost = 0.0
            if term.expected_type and term.expected_type == inferred_type:
                boost = 0.05
            scored.append((min(base_score + boost, 1.0), term))

        scored.sort(key=lambda item: item[0], reverse=True)
        top = scored[:max_candidates]
        candidates[column_name] = [
            {
                "id": term.term_id,
                "label": term.label,
                "description": term.description,
                "expected_type": term.expected_type,
                "score": round(score, 4),
            }
            for score, term in top
        ]
    return candidates
