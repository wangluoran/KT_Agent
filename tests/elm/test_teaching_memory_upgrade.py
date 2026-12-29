from kt.elm.service import ELMService
from kt.elm.retrieve import render_bundle
from kt.elm import io_utils

TS = 1780000000
C = "光的折射"


def answer(svc, item, when, correct=False, mid="angle", session=None):
    return svc.write("student", "answer", {"concepts": [C], "item": item,
        "item_version": "v1", "correct": correct, "hints_used": 0,
        **({"misconception_id": mid, "misconception_text": "混淆法线与界面夹角"} if not correct else {})},
        session=session or item, ts=when)


def test_non_answer_dialogue_survives_and_query_retrieves_it(tmp_path):
    svc = ELMService(tmp_path)
    e = svc.write("student", "tutor_turn", {"role": "student", "text": "我看过光的折射视频，但还没做题。"},
                  session="intro", ts=TS)
    bundle = svc.bundle("student", {"concepts": [C], "query": "上次看视频后我做过题吗"}, now=TS + 1)
    assert bundle["episodes"]
    assert "视频" in render_bundle(bundle)
    assert any(e["id"] in ep["provenance"] for ep in bundle["episodes"])
    assert "只浏览" not in render_bundle(bundle)
    assert not svc.beliefs("student")  # No mastery invented from conversation.


def test_cross_session_facts_are_idempotent_and_retraction_removes_support(tmp_path):
    svc = ELMService(tmp_path)
    e = answer(svc, "q1", TS)
    svc.consolidate("student", now=TS + 1)
    assert not [f for f in svc.facts("student", TS + 1) if f["kind"] == "misconception"]
    answer(svc, "q2", TS + 2)
    svc.consolidate("student", now=TS + 3)
    fact = next(f for f in svc.facts("student", TS + 3) if f["kind"] == "misconception")
    assert fact["count"] == 2 and len(fact["support_sessions"]) == 2
    before = svc.fact_store.load("student")
    svc.consolidate("student", now=TS + 4)
    assert svc.fact_store.load("student") == before
    svc.write("student", "evidence_retract", {"event_id": e["id"]}, session="correction", ts=TS + 5)
    svc.consolidate("student", now=TS + 6)
    assert not [f for f in svc.facts("student", TS + 6) if f["kind"] == "misconception"]
    assert svc.store.verify_chain("student")["ok"]


def test_correction_keeps_history_but_does_not_claim_permanent_mastery(tmp_path):
    svc = ELMService(tmp_path)
    answer(svc, "q1", TS)
    answer(svc, "q2", TS + 1)
    for i in range(3):
        answer(svc, f"success{i}", TS + 2 + i, correct=True)
    bundle = svc.bundle("student", {"concepts": [C]}, now=TS + 6)
    fact = next(f for f in svc.fact_store.load("student") if f["kind"] == "misconception")
    assert fact["status"] == "dormant" and fact["evidence_state"] == "improving"
    assert len(fact["counterevidence"]) == 3
    assert "改善证据" in render_bundle(bundle)
    assert bundle["beliefs"][0]["epistemic_type"] == "derived_estimate"
    answer(svc, "qnew", TS + 7)
    svc.consolidate("student", now=TS + 8)
    assert next(f for f in svc.facts("student", TS + 8) if f["kind"] == "misconception")["evidence_state"] == "needs_check"


def test_self_report_is_not_preference_or_independent_success(tmp_path):
    svc = ELMService(tmp_path)
    svc.write("student", "self_report", {"concept": C, "belief": "confident", "text": "这章我全懂了"}, session="self", ts=TS)
    b = svc.bundle("student", {"concepts": [C]}, now=TS + 1)
    assert b["facts"][0]["kind"] == "self_assessment"
    assert "未独立验证" in render_bundle(b)
    assert svc.beliefs("student")[f"concept::{C}"]["independent"] == 0
    assert svc.beliefs("student")[f"concept::{C}"]["success"] == 0


def test_private_dialogue_never_becomes_teacher_visible(tmp_path):
    svc = ELMService(tmp_path)
    svc.write("student", "tutor_turn", {"concepts": [C], "role": "student", "text": "我看过折射视频"},
              scope="private", session="mixed", ts=TS)
    svc.write("student", "answer", {"concepts": [C], "correct": True, "item": "q1"},
              scope="teacher", session="mixed", ts=TS + 1)
    assert svc.bundle("student", {"concepts": [C]}, now=TS + 2)["episodes"]
    assert not svc.bundle("student", {"concepts": [C]}, viewer="teacher", now=TS + 2)["episodes"]


def test_old_derived_data_is_rebuilt_without_changing_ledger(tmp_path):
    svc = ELMService(tmp_path)
    svc.write("student", "tutor_turn", {"concepts": [C], "text": "学生：折射这题还没分析完"}, session="s", ts=TS)
    svc.consolidate("student", now=TS + 1)
    before = svc.store.events_path("student").read_bytes()
    meta = svc.consolidator.load_meta("student")
    meta.pop("memory_version")
    svc.consolidator.save_meta("student", meta)
    svc.episode_store.save("student", [])
    bundle = svc.bundle("student", {"concepts": [C], "query": "继续上次的题"}, now=TS + 2)
    assert "待继续" in render_bundle(bundle)
    assert before == svc.store.events_path("student").read_bytes()
    assert svc.consolidator.load_meta("student")["memory_version"] == 2


def test_intent_promotes_pending_work_over_other_same_concept_episodes(tmp_path):
    svc = ELMService(tmp_path)
    svc.write("student", "tutor_turn", {"role": "teacher", "concepts": [C], "text": "玻璃第二个界面怎么画？"}, session="p", ts=TS)
    svc.write("student", "tutor_turn", {"role": "teacher", "concepts": [C], "text": "这道题还没分析完，下次继续"}, session="p", ts=TS + 1)
    answer(svc, "other", TS + 5, True)
    bundle = svc.bundle("student", {"concepts": [C], "query": "继续上次没讲完的题"}, now=TS + 10)
    assert any(ep["pending_task"] and "玻璃" in ep["text"] for ep in bundle["episodes"])
    assert bundle["episodes"][0]["pending_task"]
