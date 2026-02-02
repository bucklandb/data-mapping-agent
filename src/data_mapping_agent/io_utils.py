"""IO utilities for CSV handling and atomic writes."""

from __future__ import annotations

import csv
import json
import os
import string
import tempfile
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence, Tuple

from .exceptions import CsvReadError, OutputWriteError

DELIMITERS = [",", "\t", ";"]


@dataclass
class CsvReadResult:
    rows: List[Dict[str, str]]
    headers: List[str]
    delimiter: str
    encoding: str
    warnings: List[str]


def detect_delimiter(sample: str) -> str:
    counts = {delimiter: sample.count(delimiter) for delimiter in DELIMITERS}
    return max(counts, key=counts.get)


def normalize_key(value: str) -> str:
    table = str.maketrans("", "", string.punctuation)
    return " ".join(value.lower().translate(table).split())


def _decode_bytes(raw: bytes) -> Tuple[str, str, List[str]]:
    warnings: List[str] = []
    try:
        return raw.decode("utf-8"), "utf-8", warnings
    except UnicodeDecodeError:
        warnings.append("UTF-8 decoding failed; falling back to latin-1.")
        return raw.decode("latin-1"), "latin-1", warnings


def read_csv(
    path: str | Path,
    delimiter: Optional[str] = None,
    sample_rows: int = 200,
) -> CsvReadResult:
    file_path = Path(path)
    if not file_path.exists():
        raise CsvReadError(f"CSV not found: {file_path}")
    if file_path.stat().st_size == 0:
        raise CsvReadError(f"CSV is empty: {file_path}")

    raw_bytes = file_path.read_bytes()
    text, encoding, warnings = _decode_bytes(raw_bytes)
    lines = text.splitlines()
    sample_text = "\n".join(lines[: sample_rows + 1])
    used_delimiter = delimiter or detect_delimiter(sample_text)
    if delimiter is None:
        warnings.append(f"Detected delimiter '{used_delimiter}'.")

    reader = csv.DictReader(lines, delimiter=used_delimiter)
    if reader.fieldnames is None:
        raise CsvReadError(f"CSV missing headers: {file_path}")

    headers = list(reader.fieldnames)
    if len(headers) == 0:
        raise CsvReadError(f"CSV missing headers: {file_path}")

    duplicates = {h for h in headers if headers.count(h) > 1}
    if duplicates:
        raise CsvReadError(
            f"Duplicate headers detected ({', '.join(sorted(duplicates))}); "
            "please fix the CSV or supply unique headers."
        )

    rows: List[Dict[str, str]] = []
    for row in reader:
        if row is None:
            continue
        normalized = {}
        for header, value in row.items():
            if header is None:
                continue
            normalized[header] = "" if value is None else str(value)
        rows.append(normalized)

    if len(rows) == 0:
        raise CsvReadError(f"CSV contains headers but no rows: {file_path}")

    return CsvReadResult(
        rows=rows,
        headers=headers,
        delimiter=used_delimiter,
        encoding=encoding,
        warnings=warnings,
    )


def _disambiguate_headers(headers: Sequence[str]) -> List[str]:
    return list(headers)


def ensure_parent_dir(path: Path) -> None:
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
    except OSError as exc:
        raise OutputWriteError(
            f"Unable to create output directory {path.parent}: {exc}") from exc


def atomic_write_json(path: Path, payload: Dict[str, Any]) -> None:
    ensure_parent_dir(path)
    try:
        with tempfile.NamedTemporaryFile(
            mode="w", delete=False, dir=str(path.parent), encoding="utf-8"
        ) as tmp:
            json.dump(payload, tmp, indent=2, sort_keys=True)
            tmp.flush()
            os.fsync(tmp.fileno())
            temp_name = tmp.name
        os.replace(temp_name, path)
    except OSError as exc:
        raise OutputWriteError(f"Failed to write {path}: {exc}") from exc


def atomic_write_text(path: Path, content: str) -> None:
    ensure_parent_dir(path)
    try:
        with tempfile.NamedTemporaryFile(
            mode="w", delete=False, dir=str(path.parent), encoding="utf-8"
        ) as tmp:
            tmp.write(content)
            tmp.flush()
            os.fsync(tmp.fileno())
            temp_name = tmp.name
        os.replace(temp_name, path)
    except OSError as exc:
        raise OutputWriteError(f"Failed to write {path}: {exc}") from exc


def write_debug_artifact(debug_dir: Optional[Path], filename: str, content: str) -> None:
    if debug_dir is None:
        return
    ensure_parent_dir(debug_dir / filename)
    (debug_dir / filename).write_text(content, encoding="utf-8")
