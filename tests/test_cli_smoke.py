from pathlib import Path

from data_mapping_agent.cli import run


def test_cli_map_off(tmp_path: Path) -> None:
    out = tmp_path / "mapping.json"
    report = tmp_path / "report.md"
    exit_code = run(
        [
            "map",
            "--source",
            "examples/source.csv",
            "--targets",
            "examples/target_terms.csv",
            "--out",
            str(out),
            "--report",
            str(report),
            "--llm",
            "off",
        ]
    )
    assert exit_code == 0
    assert out.exists()
    assert report.exists()
