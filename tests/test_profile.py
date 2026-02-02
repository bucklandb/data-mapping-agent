import json
from pathlib import Path

import pytest

from data_mapping_agent.cli import run


def test_empty_csv_exit_code(tmp_path: Path) -> None:
    empty = tmp_path / "empty.csv"
    empty.write_text("", encoding="utf-8")
    out = tmp_path / "profile.json"

    exit_code = run(["profile", "--source", str(empty), "--out", str(out)])
    assert exit_code == 2


def test_profile_generates_json(tmp_path: Path) -> None:
    source = tmp_path / "source.csv"
    source.write_text("col1,col2\n1,foo\n2,bar\n", encoding="utf-8")
    out = tmp_path / "profile.json"

    exit_code = run(["profile", "--source", str(source), "--out", str(out)])
    assert exit_code == 0
    payload = json.loads(out.read_text(encoding="utf-8"))
    assert "profiles" in payload
