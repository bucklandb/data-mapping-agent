"""Command-line interface for data-mapping-agent."""

from __future__ import annotations

import argparse
import json
import sys
import traceback
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional

from .candidates import generate_candidates, load_target_terms
from .exceptions import (
    CandidateGenerationError,
    CsvReadError,
    DataMappingError,
    LlmResponseError,
    OutputWriteError,
    SchemaValidationError,
    TargetTermsError,
)
from .io_utils import atomic_write_json, atomic_write_text, read_csv
from .llm import build_client_from_env, call_llm_for_choice
from .profile import profile_columns
from .report import render_report
from .schema import MappingEntry, MappingOutput, Transform, validate_mapping_output
from .validate import validate_warnings

EXIT_SUCCESS = 0
EXIT_INPUT_ERROR = 2
EXIT_LLM_ERROR = 3
EXIT_INTERNAL_ERROR = 4


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="dma", description="Data Mapping Agent"
    )
    parser.add_argument(
        "--verbose", action="store_true", help="Enable verbose logging"
    )

    subparsers = parser.add_subparsers(dest="command", required=True)

    profile_parser = subparsers.add_parser(
        "profile", help="Profile source CSV"
    )
    profile_parser.add_argument("--source", required=True)
    profile_parser.add_argument("--out", required=True)
    profile_parser.add_argument("--sample-rows", type=int, default=200)
    profile_parser.add_argument("--delimiter")

    candidates_parser = subparsers.add_parser(
        "candidates", help="Generate candidates"
    )
    candidates_parser.add_argument("--source", required=True)
    candidates_parser.add_argument("--targets", required=True)
    candidates_parser.add_argument("--out", required=True)
    candidates_parser.add_argument("--max-candidates", type=int, default=25)
    candidates_parser.add_argument("--sample-rows", type=int, default=200)
    candidates_parser.add_argument("--delimiter")

    map_parser = subparsers.add_parser(
        "map", help="Map source columns to targets"
    )
    map_parser.add_argument("--source", required=True)
    map_parser.add_argument("--targets", required=True)
    map_parser.add_argument("--out", required=True)
    map_parser.add_argument("--report", required=True)
    map_parser.add_argument("--max-candidates", type=int, default=25)
    map_parser.add_argument("--sample-rows", type=int, default=200)
    map_parser.add_argument("--delimiter")
    map_parser.add_argument("--llm", choices=["on", "off"], default="on")
    map_parser.add_argument("--debug-dir")
    map_parser.add_argument("--fail-on-collision", action="store_true")

    return parser


def _slice_rows(rows: List[Dict[str, str]], sample_rows: int) -> List[Dict[str, str]]:
    if sample_rows <= 0:
        raise CsvReadError("sample_rows must be positive")
    return rows[:sample_rows]


def run_profile(args: argparse.Namespace) -> Dict[str, Any]:
    result = read_csv(
        args.source, delimiter=args.delimiter, sample_rows=args.sample_rows
    )
    sampled_rows = _slice_rows(result.rows, args.sample_rows)
    profile_result = profile_columns(
        result.__class__(
            rows=sampled_rows,
            headers=result.headers,
            delimiter=result.delimiter,
            encoding=result.encoding,
            warnings=result.warnings,
        )
    )
    payload = {
        "source_file": args.source,
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "profiles": profile_result,
        "warnings": result.warnings,
    }
    atomic_write_json(Path(args.out), payload)
    return payload


def run_candidates(args: argparse.Namespace) -> Dict[str, Any]:
    result = read_csv(
        args.source, delimiter=args.delimiter, sample_rows=args.sample_rows
    )
    sampled_rows = _slice_rows(result.rows, args.sample_rows)
    profiles = profile_columns(
        result.__class__(
            rows=sampled_rows,
            headers=result.headers,
            delimiter=result.delimiter,
            encoding=result.encoding,
            warnings=result.warnings,
        )
    )
    terms = load_target_terms(args.targets, delimiter=args.delimiter)
    candidates = generate_candidates(
        profiles, terms, max_candidates=args.max_candidates
    )
    payload = {
        "source_file": args.source,
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "candidates": candidates,
        "warnings": result.warnings,
    }
    atomic_write_json(Path(args.out), payload)
    return payload


def _deterministic_choice(candidates: List[Dict[str, Any]]) -> Optional[Dict[str, Any]]:
    if not candidates:
        return None
    return max(candidates, key=lambda item: float(item.get("score", 0.0)))


def run_map(args: argparse.Namespace) -> MappingOutput:
    result = read_csv(
        args.source, delimiter=args.delimiter, sample_rows=args.sample_rows
    )
    sampled_rows = _slice_rows(result.rows, args.sample_rows)
    profiles = profile_columns(
        result.__class__(
            rows=sampled_rows,
            headers=result.headers,
            delimiter=result.delimiter,
            encoding=result.encoding,
            warnings=result.warnings,
        )
    )
    terms = load_target_terms(args.targets, delimiter=args.delimiter)
    candidates = generate_candidates(
        profiles, terms, max_candidates=args.max_candidates
    )

    debug_dir = Path(args.debug_dir) if args.debug_dir else None
    if debug_dir:
        atomic_write_json(debug_dir / "profile.json", {"profiles": profiles})
        atomic_write_json(
            debug_dir / "candidates.json", {"candidates": candidates}
        )

    mappings: List[MappingEntry] = []
    unmapped: List[Dict[str, str]] = []
    target_lookup = {term.term_id: term for term in terms}
    inferred_types = {
        col: str(meta.get("inferred_type", "string")) for col, meta in profiles.items()
    }
    target_types = {term.term_id: term.expected_type for term in terms}

    client = None
    if args.llm == "on":
        client = build_client_from_env()

    for column, meta in profiles.items():
        column_candidates = candidates.get(column, [])
        if args.llm == "off":
            choice = _deterministic_choice(column_candidates)
            if choice is None:
                unmapped.append(
                    {"source_column": column, "reason": "No candidates found"}
                )
                continue
            mappings.append(
                MappingEntry(
                    source_column=column,
                    target_id=choice["id"],
                    target_label=choice["label"],
                    confidence=float(choice.get("score", 0.0)),
                    transform=Transform(type="none", params={}),
                    rationale="LLM disabled; selected top candidate by similarity.",
                )
            )
            continue

        if client is None:
            raise LlmResponseError("LLM client is not initialized")

        llm_choice = call_llm_for_choice(
            client,
            column,
            inferred_types[column],
            list(meta.get("sample_values", [])),
            column_candidates,
            debug_dir=str(debug_dir) if debug_dir else None,
        )
        if llm_choice.target_id is None:
            unmapped.append(
                {"source_column": column, "reason": llm_choice.rationale}
            )
            continue

        if llm_choice.target_id not in {c["id"] for c in column_candidates}:
            raise LlmResponseError(
                f"LLM selected target_id {llm_choice.target_id} not in candidates for {column}"
            )

        target_term = target_lookup[llm_choice.target_id]
        mappings.append(
            MappingEntry(
                source_column=column,
                target_id=llm_choice.target_id,
                target_label=target_term.label,
                confidence=llm_choice.confidence,
                transform=Transform(type="none", params={}),
                rationale=llm_choice.rationale,
            )
        )

    output = MappingOutput(
        version="0.1",
        source_file=args.source,
        generated_at=datetime.now(timezone.utc),
        mappings=mappings,
        unmapped=[
            {"source_column": u["source_column"], "reason": u["reason"]}
            for u in unmapped
        ],
        warnings=[],
    )

    warnings = list(result.warnings)
    try:
        warnings.extend(
            validate_warnings(
                output,
                inferred_types,
                target_types,
                fail_on_collision=args.fail_on_collision,
            )
        )
    except ValueError as exc:
        raise SchemaValidationError(str(exc)) from exc

    output.warnings = warnings
    try:
        validated = validate_mapping_output(
            json.loads(output.model_dump_json()))
    except Exception as exc:  # noqa: BLE001
        if args.llm == "on":
            raise LlmResponseError(
                f"Mapping schema validation failed: {exc}") from exc
        raise SchemaValidationError(
            f"Mapping schema validation failed: {exc}") from exc
    atomic_write_json(Path(args.out), json.loads(validated.model_dump_json()))

    report = render_report(validated, " ".join(sys.argv))
    atomic_write_text(Path(args.report), report)

    if debug_dir:
        atomic_write_json(
            debug_dir / "mapping.json", json.loads(validated.model_dump_json())
        )

    return validated


def run(argv: Optional[List[str]] = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    try:
        if args.command == "profile":
            run_profile(args)
        elif args.command == "candidates":
            run_candidates(args)
        elif args.command == "map":
            run_map(args)
        else:
            raise DataMappingError(f"Unknown command: {args.command}")
        return EXIT_SUCCESS
    except LlmResponseError as exc:
        _handle_error(exc, EXIT_LLM_ERROR, args.verbose)
        return EXIT_LLM_ERROR
    except (CsvReadError, TargetTermsError, CandidateGenerationError, OutputWriteError) as exc:
        _handle_error(exc, EXIT_INPUT_ERROR, args.verbose)
        return EXIT_INPUT_ERROR
    except SchemaValidationError as exc:
        _handle_error(exc, EXIT_INPUT_ERROR, args.verbose)
        return EXIT_INPUT_ERROR
    except DataMappingError as exc:
        _handle_error(exc, EXIT_INTERNAL_ERROR, args.verbose)
        return EXIT_INTERNAL_ERROR
    except Exception as exc:  # noqa: BLE001
        _handle_error(exc, EXIT_INTERNAL_ERROR, args.verbose)
        return EXIT_INTERNAL_ERROR


def _handle_error(exc: Exception, exit_code: int, verbose: bool) -> None:
    message = f"Error (exit {exit_code}): {exc}"
    print(message, file=sys.stderr)
    if verbose:
        traceback.print_exc()
    else:
        print(
            "Hint: rerun with --verbose or use --debug-dir for artifacts.", file=sys.stderr)


def main() -> None:
    sys.exit(run())


if __name__ == "__main__":
    main()
