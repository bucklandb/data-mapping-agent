"""Report generation for mapping outputs."""

from __future__ import annotations

from datetime import datetime
from typing import List

from .schema import MappingOutput


def render_report(output: MappingOutput, command: str) -> str:
    total_columns = len(output.mappings) + len(output.unmapped)
    warnings = output.warnings

    lines: List[str] = ["# Mapping Report", ""]
    lines.append("## Summary")
    lines.append(f"- Total columns: {total_columns}")
    lines.append(f"- Mapped: {len(output.mappings)}")
    lines.append(f"- Unmapped: {len(output.unmapped)}")
    lines.append(f"- Warnings: {len(warnings)}")
    lines.append("")

    lines.append("## Unmapped Columns")
    if output.unmapped:
        for entry in output.unmapped:
            lines.append(f"- {entry.source_column}: {entry.reason}")
    else:
        lines.append("- None")
    lines.append("")

    lines.append("## Warnings")
    if warnings:
        for warning in warnings:
            lines.append(f"- {warning}")
    else:
        lines.append("- None")
    lines.append("")

    lines.append("## Runtime Metadata")
    lines.append(f"- Timestamp: {output.generated_at.isoformat()}")
    lines.append(f"- Tool version: {output.version}")
    lines.append(f"- Command: `{command}`")
    lines.append("")
    return "\n".join(lines)
