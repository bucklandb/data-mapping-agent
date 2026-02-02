from pathlib import Path

from data_mapping_agent.candidates import generate_candidates, load_target_terms
from data_mapping_agent.io_utils import read_csv
from data_mapping_agent.profile import profile_columns


def test_candidates_deterministic(tmp_path: Path) -> None:
    source = tmp_path / "source.csv"
    source.write_text("Name,Height\nAlice,170\nBob,180\n", encoding="utf-8")
    targets = tmp_path / "targets.csv"
    targets.write_text(
        "id,label,description,synonyms,expected_type\n"
        "name,Name,Person name,Full Name,string\n"
        "height,Height,Height in cm,Stature,float\n",
        encoding="utf-8",
    )

    result = read_csv(source)
    profiles = profile_columns(result)
    terms = load_target_terms(targets)
    candidates = generate_candidates(profiles, terms, max_candidates=2)

    assert "Name" in candidates
    assert candidates["Name"][0]["id"] == "name"
