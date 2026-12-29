import json
import pytest
from scripts.build_education_memory_multiturn import build
from scripts.validate_education_memory_multiturn import validate, read


def test_dataset_splits_visible_evidence_and_counts(tmp_path):
    result = build(tmp_path / "data")
    assert result["trajectories"] == 36
    assert result["checkpoints"] == 144
    assert validate(tmp_path / "data")["structural_validation"] == "passed"
    with pytest.raises(FileExistsError):
        build(tmp_path / "data")


def test_validation_rejects_modified_inputs(tmp_path):
    build(tmp_path / "data")
    path = tmp_path / "data/dev.inputs.jsonl"
    with path.open("a", encoding="utf-8") as stream:
        stream.write('{}\n')
    with pytest.raises(AssertionError):
        validate(tmp_path / "data")


def test_length_and_state_progression_are_explicit(tmp_path):
    build(tmp_path / "data")
    rows = read(tmp_path / "data/dev.trajectories.jsonl")
    counts = {t["difficulty"]: sum(len(s["messages"]) for s in t["sessions"])
              for t in rows if t["variant"] == 1 and t["concept"] == "光的折射"}
    assert counts["short"] < counts["medium"] < counts["long"]
    for t in rows:
        assert len(t["checkpoints"]) == 4
        assert len({p["session_count"] for p in t["checkpoints"]}) == 4
