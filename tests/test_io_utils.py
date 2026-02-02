from pathlib import Path

import pytest

from data_mapping_agent.io_utils import read_csv
from data_mapping_agent.cli import run


def test_duplicate_headers_fail(tmp_path: Path) -> None:
    source = tmp_path / "dup.csv"
    source.write_text("ID,ID\n1,2\n", encoding="utf-8")
    out = tmp_path / "profile.json"
    exit_code = run(["profile", "--source", str(source), "--out", str(out)])
    assert exit_code == 2


def test_encoding_fallback_warns(tmp_path: Path) -> None:
    source = tmp_path / "latin.csv"
    # write latin-1 bytes (ñ)
    source.write_bytes("col\nni\u00f1o\n".encode("latin-1"))
    result = read_csv(source)
    assert result.encoding == "latin-1"
    assert any("latin-1" in warning for warning in result.warnings)


def test_unwritable_output_dir(tmp_path: Path) -> None:
    source = tmp_path / "source.csv"
    source.write_text("col\n1\n", encoding="utf-8")
    out_dir = tmp_path / "nope"
    out_dir.mkdir()
    out_dir.chmod(0o400)
    out = out_dir / "profile.json"
    exit_code = run(["profile", "--source", str(source), "--out", str(out)])
    assert exit_code == 2
