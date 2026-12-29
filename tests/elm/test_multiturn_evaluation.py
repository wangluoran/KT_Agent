from pathlib import Path
from types import SimpleNamespace
import json

from scripts.build_education_memory_multiturn import build
from scripts import eval_education_memory_multiturn as evaluation
from scripts.validate_education_memory_multiturn import read


def test_real_elm_ingests_only_visible_sessions_and_maps_sources(tmp_path):
    build(tmp_path / "data")
    trajectory = read(tmp_path / "data/dev.trajectories.jsonl")[0]
    annotations = read(tmp_path / "data/dev.event_annotations.jsonl")[0]["events"]
    svc = evaluation.ELMService(root=tmp_path / "memory", enabled=True)
    ids = {}
    first = trajectory["checkpoints"][0]
    for s in trajectory["sessions"][:first["session_count"]]:
        evaluation.ingest(svc, trajectory, s, annotations, ids)
    context, bundle = evaluation.elm_memory(svc, trajectory, first, ids)
    assert len(svc.store.read(trajectory["student_id"])) == 3
    assert not svc.beliefs(trajectory["student_id"])
    visible = {m["id"] for s in trajectory["sessions"][:first["session_count"]] for m in s["messages"]}
    assert {mid for mids in ids.values() for mid in mids} <= visible
    assert not any(e["payload"].get("correct") is False for e in svc.store.read(trajectory["student_id"]))


def test_model_prompt_does_not_contain_reference_or_future_fields():
    messages = evaluation.response_messages("折射", "继续", "input")
    payload = json.loads(messages[1]["content"])
    assert set(payload) == {"current_course", "student_request", "available_memory"}


def test_judge_invalid_schema_is_not_a_zero_score(monkeypatch, tmp_path):
    monkeypatch.setattr(evaluation, "cached_chat", lambda *args: ('{"reason":"bad schema"}', 0, False))
    judged = evaluation.grade(None, tmp_path, {}, "question", "answer", [])
    assert not judged["schema_valid"]
    manifest = {"arms": ["elm"]}
    rows = [{"arm": "elm", "context_chars": 20, "answer_schema_valid": True, "judge": judged}]
    result = evaluation.report(tmp_path, rows, manifest)
    assert result["elm"]["scored"] == 0
    assert result["elm"]["invalid_judge_schema"] == 1
    assert "historical_fact_accuracy" not in result["elm"]
