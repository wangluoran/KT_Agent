from __future__ import annotations

import concurrent.futures
import threading

from kt.elm import belief as belief_mod
from kt.elm import extract
from kt.elm.service import ELMService, answer_evidence
from kt.elm.store import EventStore
from kt.elm.schema import make_event

TS = 1_710_000_000
CONCEPT = "光的折射"


def test_event_sequence_and_hash_are_serialized_across_store_instances(tmp_path):
    stores = [EventStore(tmp_path) for _ in range(4)]
    barrier = threading.Barrier(4)
    def writer(i):
        barrier.wait()
        store = stores[i % len(stores)]
        for j in range(20):
            store.append("student", make_event("student", "answer", {
                "concepts": [CONCEPT], "correct": bool(j % 2), "item": f"{i}-{j}"},
                ts=TS + i * 100 + j, session=f"s{i}"))
    with concurrent.futures.ThreadPoolExecutor(max_workers=4) as pool:
        list(pool.map(writer, range(4)))
    check = EventStore(tmp_path)
    rows = check.read("student")
    assert len(rows) == 80
    assert [row["seq"] for row in rows] == list(range(1, 81))
    assert check.verify_chain("student")["ok"]


def test_same_letter_on_different_questions_does_not_create_misconception():
    events = []
    for i in range(3):
        event = make_event("s", "answer", {"concepts": [CONCEPT], "correct": False,
            "item": f"q{i}", "item_version": f"v{i}", "response": "B"},
            ts=TS + i, session="s")
        event.update(seq=i + 1)
        events.append(event)
    ep = {"ended": TS + 3, "concepts": [CONCEPT]}
    candidates = extract.candidates_from_episode(ep, events, now=TS + 3)
    assert not [f for f in candidates if f["kind"] == "misconception"]


def test_explicit_misconception_needs_two_distinct_versioned_items():
    events = []
    for i, item in enumerate(("q1", "q2")):
        event = make_event("s", "answer", {"concepts": [CONCEPT], "correct": False,
            "item": item, "item_version": f"v{i}", "misconception_id": "refraction.normal",
            "misconception_text": "把入射角误认为光线与界面的夹角"}, ts=TS + i, session="s")
        event.update(seq=i + 1)
        events.append(event)
    ep = {"ended": TS + 3, "concepts": [CONCEPT]}
    facts = [f for f in extract.candidates_from_episode(ep, events, now=TS + 3)
             if f["kind"] == "misconception"]
    assert len(facts) == 1
    assert facts[0]["misconception_id"] == "refraction.normal"
    assert len(facts[0]["provenance"]) == 2


def test_new_answer_in_an_already_consolidated_session_adds_only_new_evidence(tmp_path):
    svc = ELMService(root=tmp_path)
    for i in range(2):
        svc.write("s", "answer", {"concepts": [CONCEPT], "correct": False,
            "item": f"q{i}", "item_version": f"v{i}", "misconception_id": "refraction.normal",
            "misconception_text": "把入射角误认为光线与界面的夹角"}, session="same", ts=TS + i)
    svc.consolidate("s", now=TS + 10)
    fact = next(f for f in svc.facts("s", now=TS + 10) if f["kind"] == "misconception")
    assert fact["count"] == 2
    svc.consolidate("s", now=TS + 11)
    same = next(f for f in svc.facts("s", now=TS + 11) if f["kind"] == "misconception")
    assert same["count"] == 2
    svc.write("s", "answer", {"concepts": [CONCEPT], "correct": False,
        "item": "q3", "item_version": "v3", "misconception_id": "refraction.normal",
        "misconception_text": "把入射角误认为光线与界面的夹角"}, session="same", ts=TS + 12)
    svc.consolidate("s", now=TS + 13)
    updated = next(f for f in svc.facts("s", now=TS + 13) if f["kind"] == "misconception")
    assert updated["count"] == 3
    assert len(updated["provenance"]) == 3


def test_event_write_recovers_stale_snapshot_and_logs_without_answer_text(tmp_path, monkeypatch):
    svc = ELMService(root=tmp_path)
    original = svc.belief_store.update
    calls = []
    def fail_once(*args, **kwargs):
        calls.append(1)
        if len(calls) == 1:
            raise OSError("snapshot offline")
        return original(*args, **kwargs)
    monkeypatch.setattr(svc.belief_store, "update", fail_once)
    event = svc.write("s", "answer", {"concepts": [CONCEPT], "correct": True,
                     "item": "q1", "response": "PRIVATE ANSWER TEXT"}, ts=TS)
    assert svc.beliefs("s", "concept")[f"concept::{CONCEPT}"]["success"] > 0
    failure = svc.summary("s")["last_write_failure"]
    assert failure["phase"] == "snapshot_recovered"
    assert "PRIVATE ANSWER TEXT" not in str(failure)
    assert event["type"] == "answer"


def test_event_append_failure_has_private_diagnostic(tmp_path, monkeypatch):
    svc = ELMService(root=tmp_path)
    monkeypatch.setattr(svc.store, "append", lambda *a, **k: (_ for _ in ()).throw(OSError("disk")))
    try:
        svc.write("s", "answer", {"concepts": [CONCEPT], "correct": False,
                 "item": "q1", "response": "PRIVATE"}, ts=TS)
    except OSError:
        pass
    else:
        raise AssertionError("append failure must propagate")
    summary = svc.summary("s")
    assert summary["events"] == 0
    assert summary["write_failures"] == 1
    assert summary["last_write_failure"]["phase"] == "append"
    assert "PRIVATE" not in str(summary["last_write_failure"])


def test_retraction_replays_beliefs_from_only_valid_item_versions(tmp_path):
    svc = ELMService(root=tmp_path)
    svc.write("s", "answer", {"concepts": [CONCEPT], "correct": False,
        "item": "q1", "item_version": "old-version", "response": "B"}, ts=TS)
    svc.write("s", "answer", {"concepts": [CONCEPT], "correct": True,
        "item": "q2", "item_version": "valid-version"}, ts=TS + 1)
    before = svc.beliefs("s", "concept")[f"concept::{CONCEPT}"]
    assert before["failure"] > 0
    result = svc.retract_item_evidence("s", "q1", "new-version", "teacher corrected item")
    after = svc.beliefs("s", "concept")[f"concept::{CONCEPT}"]
    assert result["retracted"] == 1
    assert after["failure"] == 0
    assert len(svc.store.effective_events("s")) == 1
    assert svc.store.verify_chain("s")["ok"]
    assert svc.verify("s")["snapshot_matches"]
    assert svc.retract_item_evidence("s", "q1", "new-version", "repeat") ["retracted"] == 0


def test_retraction_does_not_guess_versions_for_legacy_answers(tmp_path):
    svc = ELMService(root=tmp_path)
    svc.write("s", "answer", {"concepts": [CONCEPT], "correct": False,
        "item": "legacy-q", "response": "B"}, ts=TS)
    result = svc.retract_item_evidence("s", "legacy-q", "v2", "question corrected")
    assert result["retracted"] == 0
    assert result["legacy_unversioned"] == 1
    assert len(svc.store.effective_events("s")) == 1


def test_forgotten_fact_is_scrubbed_and_not_recreated_on_consolidation_or_rebuild(tmp_path):
    svc = ELMService(root=tmp_path)
    for i in range(2):
        svc.write("s", "answer", {"concepts": [CONCEPT], "correct": False,
            "item": f"q{i}", "item_version": f"v{i}", "response": "B",
            "misconception_id": "refraction.normal", "misconception_text": "混淆入射角定义"},
            session="s1", ts=TS + i)
    svc.consolidate("s", now=TS + 10)
    fact = next(f for f in svc.facts("s", now=TS + 10) if f["kind"] == "misconception")
    fid, signature = fact["id"], fact["text"]
    assert svc.forget("s", fid)["ok"]
    stored = next(f for f in svc.fact_store.load("s") if f["id"] == fid)
    assert stored["text"] == ""
    assert not svc.bundle("s", {"concepts": [CONCEPT]}, now=TS + 20)["facts"]
    svc.write("s", "answer", {"concepts": [CONCEPT], "correct": False,
        "item": "q3", "item_version": "v3", "misconception_id": "refraction.normal",
        "misconception_text": "混淆入射角定义"}, session="s1", ts=TS + 30)
    svc.consolidate("s", now=TS + 40)
    svc.rebuild("s")
    assert not [f for f in svc.facts("s", now=TS + 50) if f["text"] == signature]


def test_forgotten_episode_remains_redacted_after_consolidation_and_rebuild(tmp_path):
    svc = ELMService(root=tmp_path)
    svc.write("s", "answer", {"concepts": [CONCEPT], "correct": False, "item": "q1"},
              session="same-session", ts=TS)
    svc.consolidate("s", now=TS + 1)
    episode = svc.episodes("s")[0]
    eid = episode["id"]
    assert svc.forget("s", eid)["ok"]
    svc.write("s", "answer", {"concepts": [CONCEPT], "correct": True, "item": "q2"},
              session="same-session", ts=TS + 2)
    svc.consolidate("s", now=TS + 3)
    svc.rebuild("s")
    assert svc.episodes("s") == []
    stored = next(e for e in svc.episode_store.load("s") if e["id"] == eid)
    assert stored["redacted"] and stored["summary"] == ""


def test_fact_merge_only_counts_new_provenance_once():
    from kt.elm.facts import make_fact, merge
    a = make_fact("misconception", CONCEPT, "混淆入射角", ts=TS, provenance=["e1"])
    rows, action = merge([a], make_fact("misconception", CONCEPT, "混淆入射角", ts=TS,
                                        provenance=["e1"]), now=TS + 1)
    assert action == "ignored" and rows[0]["count"] == 1
    rows, action = merge(rows, make_fact("misconception", CONCEPT, "混淆入射角", ts=TS,
                                         provenance=["e2"]), now=TS + 2)
    assert action == "merged" and rows[0]["count"] == 2


def test_answer_evidence_fingerprints_selected_option_and_explicit_error_mapping():
    item = {"id": "q1", "text": "题干", "options": ["甲", "乙", "丙", "丁"], "answer": "A",
            "concepts": [CONCEPT], "option_misconceptions": {
                "B": {"id": "refraction.normal", "text": "混淆入射角定义"}}}
    evidence = answer_evidence(item, "B")
    assert evidence["selected_option_id"] == "B"
    assert evidence["selected_option_text"] == "乙"
    assert evidence["misconception_id"] == "refraction.normal"
    assert evidence["item_version"]
    assert "misconception_id" not in answer_evidence(item, "C")


def test_memory_query_resolves_exact_known_concepts_not_whole_message(tmp_path):
    svc = ELMService(root=tmp_path)
    svc.write("s", "answer", {"concepts": [CONCEPT], "correct": False, "item": "q"}, ts=TS)
    assert svc.resolve_concepts("s", f"我不懂{CONCEPT}的法线") == [CONCEPT]
    assert svc.resolve_concepts("s", "我不懂这一题") == []
    assert svc.resolve_concepts("s", "任何内容", explicit=["浮力"]) == ["浮力"]
