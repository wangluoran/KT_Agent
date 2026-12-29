import json
from pathlib import Path
import pytest
from types import SimpleNamespace

from scripts.build_education_memory_cases import build
from scripts.eval_education_memory import validate, replay, elm_context, prompt, score
from scripts import eval_education_memory as evaluation


def test_cases_separate_dev_and_test_concepts(tmp_path):
    build(tmp_path)
    result = validate(tmp_path)
    assert result == {"valid": True, "cases": 30, "disjoint_concepts": True,
                      "independently_reviewed": False}
    with pytest.raises(FileExistsError):
        build(tmp_path)


def test_production_elm_respects_retractions_and_correction(tmp_path):
    build(tmp_path / "dataset")
    cases = json.loads((tmp_path / "dataset/dev.cases.json").read_text("utf-8"))
    removed = next(c for c in cases if c["category"] == "retracted")
    svc, ids = replay(removed, tmp_path / "state")
    # This is the real event-store withdrawal path, not a fake evaluator state.
    effective_ids = {e["id"] for e in svc.store.effective_events(removed["student_id"])}
    assert ids["e001"] not in effective_ids and ids["e002"] not in effective_ids
    assert not svc.beliefs(removed["student_id"]).get("concept::" + removed["concept"])
    corrected = next(c for c in cases if c["category"] == "corrected")
    svc, ids = replay(corrected, tmp_path / "state")
    assert svc.beliefs(corrected["student_id"])["concept::" + corrected["concept"]]["consecutive_correct"] == 3
    text, bundle = elm_context(corrected, svc, ids)
    assert "independent" in text
    assert all(not i.startswith("evt_") for row in json.loads(text) for i in row["evidence_ids"])


def test_prompt_whitelist_hides_references(tmp_path):
    build(tmp_path)
    case = json.loads((tmp_path / "dev.cases.json").read_text("utf-8"))[0]
    case["gold"] = "SHOULD_NOT_REACH_MODEL"
    wire = json.dumps(prompt(case, "trace"))
    assert "SHOULD_NOT_REACH_MODEL" not in wire
    assert '"category"' not in wire and '"split"' not in wire


def test_missing_evidence_and_stale_diagnosis_are_not_success():
    reference = {"diagnosis": "recent_independent_success", "action": "verify_transfer",
                 "required_evidence_groups": [["e003"], ["e004"], ["e005"]]}
    result = score({"diagnosis": "pattern_a", "action": "guide_a", "evidence_ids": ["e999"]},
                   reference, {"e003", "e004", "e005"})
    assert not result["joint_correct"]
    assert result["reference_evidence_coverage"] == 0
    assert result["citation_id_validity"] == 0
    assert result["repeats_outdated_diagnosis"]


def test_summary_failure_is_recorded_without_aborting_other_groups(tmp_path, monkeypatch):
    data = tmp_path / "data"
    build(data)
    # Only the development file is shortened for a fast unit test.
    dev = json.loads((data / "dev.cases.json").read_text("utf-8"))[:1]
    (data / "dev.cases.json").write_text(json.dumps(dev), "utf-8")
    refs = json.loads((data / "dev.references.json").read_text("utf-8"))[:1]
    (data / "dev.references.json").write_text(json.dumps(refs), "utf-8")

    def fail_summary(*args):
        raise TimeoutError("test timeout")

    monkeypatch.setattr(evaluation, "summary_context", fail_summary)
    monkeypatch.setattr(evaluation, "cached_chat", lambda *args: (
        '{"diagnosis":"pattern_a","action":"guide_a","evidence_ids":["e001","e002"]}', 0.1, False))
    args = SimpleNamespace(data=data, split="dev", live=True, model="unused", base_url="http://localhost/v1",
        out=tmp_path / "report", arms=["rolling_summary", "elm"], workers=1, top_k=5, context_chars=12000)
    metrics = evaluation.run(args)
    assert metrics["rolling_summary"]["execution_errors"] == 1
    assert metrics["rolling_summary"]["completed"] == 0
    assert "joint_correct" not in metrics["rolling_summary"]
    assert metrics["elm"]["completed"] == 1
