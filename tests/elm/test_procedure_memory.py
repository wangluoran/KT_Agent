import json
import pytest
from kt.elm.service import ELMService

TS = 1780000000
C = "光的折射"


def attempt(svc, n, correct=True, reviewed=True, used=(), strategy="normal", scope="private", context="unspecified", subskill=""):
    when = TS + n * 10
    action = svc.write("s", "tutor_turn", {"concepts": [C], "role": "teacher",
        "text": "先画法线再比较夹角"}, session=f"s{n}", ts=when, scope=scope)
    answer = svc.write("s", "answer", {"concepts": [C], "subskills": [subskill] if subskill else [], "item": f"item{n}",
        "item_version": "1", "item_reviewed": reviewed, "correct": correct,
        "hints_used": 0, "assessment_source": "teacher" if reviewed else "guided_tutor_ai"},
        session=f"s{n}", ts=when+1, scope=scope)
    recorded = svc.record_teaching_attempt("s", concept=C, trigger="混淆折射角和界面夹角",
        subskill=subskill,
        steps=["先画法线再比较夹角"], outcome_event_id=answer["id"],
        evidence_ids=[action["id"]], strategy_key=strategy,
        conditions=["角度定义混淆"], failure_boundaries=["未验证其他知识点"],
        used_procedure_ids=used, context_key=context, session=f"s{n}", ts=when+2)
    return action, answer, recorded


def test_extract_contrast_and_retrieve_are_evidence_backed(tmp_path):
    svc = ELMService(tmp_path)
    attempt(svc, 1, False, strategy="definitions")
    attempt(svc, 2)
    svc.reflect_teaching("s", now=TS+30)
    rows = svc.procedure_memory.retrieve("s", "折射角法线", concept=C, now=TS+40)
    assert len(rows) == 1
    row = rows[0]
    assert row["successes"] == 1 and row["contrast_attempt_ids"]
    assert row["evidence_type"] == "observed_association_not_causal"
    assert not svc.procedure_memory.retrieve("s", "折射角", concept=C, viewer="teacher", now=TS+40)


def test_ai_grade_never_becomes_verified_success(tmp_path):
    svc = ELMService(tmp_path)
    attempt(svc, 1, reviewed=False)
    svc.reflect_teaching("s", now=TS+20)
    row = svc.teaching_procedures("s")[0]
    assert row["status"] == "candidate" and row["verified_outcomes"] == 0
    assert svc.procedure_memory.retrieve("s", "折射角", concept=C, now=TS+30) == []


def test_feedback_replay_utility_downgrade_and_forget(tmp_path):
    svc = ELMService(tmp_path)
    attempt(svc, 1)
    svc.reflect_teaching("s", now=TS+20)
    pid = svc.teaching_procedures("s")[0]["id"]
    for n in (3, 4, 5):
        attempt(svc, n, False, used=[pid], strategy="later")
    row = svc.teaching_procedures("s")[0]
    assert row["successes"] == 1 and row["failures"] == 3
    assert row["status"] == "dormant" and row["utility"] == pytest.approx(2/6, abs=0.0001)
    assert svc.forget("s", pid)["ok"]
    assert not any(p["id"] == pid for p in svc.teaching_procedures("s"))
    svc.reflect_teaching("s", now=TS+100)
    assert not any(p["id"] == pid for p in svc.teaching_procedures("s"))


def test_retract_outcome_removes_verification(tmp_path):
    svc = ELMService(tmp_path)
    _, answer, _ = attempt(svc, 1)
    svc.reflect_teaching("s", now=TS+20)
    svc.write("s", "evidence_retract", {"event_id": answer["id"]}, ts=TS+30)
    assert svc.teaching_procedures("s")[0]["status"] == "candidate"
    assert svc.procedure_memory.retrieve("s", C, now=TS+40) == []


def test_reflection_rejects_invented_evidence_and_new_steps(tmp_path):
    svc = ELMService(tmp_path)
    _, _, recorded = attempt(svc, 1)
    for ids, steps in [(["fake"], ["先画法线再比较夹角"]), ([recorded["id"]], ["直接公布答案"])]:
        llm = lambda messages: json.dumps({"units": [{"attempt_ids": ids, "steps": steps}]})
        with pytest.raises(ValueError):
            svc.reflect_teaching("s", llm=llm, now=TS+20)
    assert svc.teaching_procedures("s") == []


def test_duplicate_recording_reflection_does_not_inflate_results(tmp_path):
    svc = ELMService(tmp_path)
    a = attempt(svc, 1)
    b = attempt(svc, 1)
    assert a[2]["id"] == b[2]["id"]
    svc.reflect_teaching("s", now=TS+20)
    original = svc.teaching_procedures("s")
    svc.reflect_teaching("s", now=TS+30)
    assert svc.teaching_procedures("s") == original


def test_foreign_and_invented_action_evidence_rejected(tmp_path):
    svc = ELMService(tmp_path)
    _, answer, _ = attempt(svc, 1)
    with pytest.raises(ValueError):
        svc.record_teaching_attempt("other", concept=C, trigger="x", steps=["x"],
            evidence_ids=[], outcome_event_id=answer["id"])
    with pytest.raises(ValueError):
        svc.record_teaching_attempt("s", concept=C, trigger="x", steps=["未发生的步骤"],
            evidence_ids=[], outcome_event_id=answer["id"])


def test_valid_llm_reflection_integrates_and_new_context_cannot_see_future(tmp_path):
    svc = ELMService(tmp_path)
    _, _, recorded = attempt(svc, 1)
    llm = lambda messages: json.dumps({"units": [{"attempt_ids": [recorded["id"]],
        "steps": ["先画法线再比较夹角"], "conditions": ["先确认错误来自角度基准"],
        "failure_boundaries": ["不能推断全部学生都适用"]}]}, ensure_ascii=False)
    svc.reflect_teaching("s", llm=llm, now=TS+20)
    assert svc.teaching_procedures("s")[0]["status"] == "active"
    assert svc.procedure_memory.retrieve("s", C, now=TS) == []
    assert svc.procedure_memory.retrieve("s", C, now=TS+15) == []  # reflection occurred later


def test_forgetting_source_episode_suppresses_derived_procedure(tmp_path):
    svc = ELMService(tmp_path)
    attempt(svc, 1)
    svc.consolidate("s", now=TS+15)
    episode = next(ep for ep in svc.episodes("s") if ep["session"] == "s1")
    svc.reflect_teaching("s", now=TS+20)
    assert svc.teaching_procedures("s")
    svc.forget("s", episode["id"])
    assert svc.teaching_procedures("s") == []


def test_same_label_different_steps_do_not_merge_and_duplicate_outcomes_count_once(tmp_path):
    svc = ELMService(tmp_path)
    action, assessment, _ = attempt(svc, 1)
    svc.record_teaching_attempt("s", concept=C, trigger="同一结果的另一个上下文描述",
        steps=["先画法线再比较夹角"], outcome_event_id=assessment["id"],
        evidence_ids=[action["id"]], strategy_key="normal", ts=TS+12)
    svc.reflect_teaching("s", now=TS+20)
    assert svc.teaching_procedures("s")[0]["successes"] == 1


def test_guided_ai_result_becomes_provisional_experience(tmp_path):
    from tests.elm.test_guided_tutor import tutor
    flow, svc, _ = tutor(tmp_path)
    cid = flow.start("stu", "折射问题", C, now=TS)["cycle_id"]
    flow.respond("stu", cid, "a", now=TS+1)
    flow.respond("stu", cid, "b", now=TS+2)
    transfer = flow.respond("stu", cid, "c", now=TS+3)
    flow.transfer("stu", cid, transfer["transfer_prompt"], "d", now=TS+4)
    flow.complete("stu", cid, now=TS+5)
    attempts = svc.procedure_memory.attempts("stu")
    assert attempts and attempts[0]["status"] == "provisional"
    assert svc.teaching_procedures("stu")[0]["status"] == "candidate"


def test_failure_in_new_context_does_not_erase_original_context_success(tmp_path):
    svc = ELMService(tmp_path)
    attempt(svc, 1, context="angle_definition")
    svc.reflect_teaching("s", now=TS+20)
    pid = svc.teaching_procedures("s")[0]["id"]
    for n in (3, 4, 5):
        attempt(svc, n, False, used=[pid], context="direction_reasoning")
    procedure = svc.teaching_procedures("s")[0]
    assert procedure["status"] == "active"
    assert procedure["context_statistics"]["angle_definition"]["status"] == "active"
    assert procedure["context_statistics"]["direction_reasoning"]["status"] == "dormant"
    got = svc.procedure_memory.retrieve("s", "折射", concept=C, now=TS+60, context_key="angle_definition")
    assert got[0]["successes"] == 1 and got[0]["failures"] == 0
    assert got[0]["evidence_strength"] == "single_success"
    assert not svc.procedure_memory.retrieve("s", "折射", concept=C, now=TS+60, context_key="direction_reasoning")
    assert not svc.procedure_memory.retrieve("s", "折射", concept=C, now=TS+60, context_key="unobserved")


def test_declared_usage_without_matching_action_is_rejected(tmp_path):
    svc = ELMService(tmp_path)
    attempt(svc, 1)
    svc.reflect_teaching("s", now=TS+20)
    pid = svc.teaching_procedures("s")[0]["id"]
    action = svc.write("s", "tutor_turn", {"text": "仅重复定义"}, ts=TS+30, session="other")
    outcome = svc.write("s", "answer", {"concepts": [C], "correct": False}, ts=TS+31, session="other")
    with pytest.raises(ValueError, match="steps must match"):
        svc.record_teaching_attempt("s", concept=C, trigger="复习", steps=["仅重复定义"],
            evidence_ids=[action["id"]], outcome_event_id=outcome["id"], used_procedure_ids=[pid], ts=TS+32)


def test_single_success_is_not_rendered_as_strong_evidence(tmp_path):
    from kt.elm.retrieve import render_bundle
    svc = ELMService(tmp_path)
    attempt(svc, 1)
    svc.reflect_teaching("s", now=TS+20)
    bundle = svc.bundle("s", {"concepts": [C]}, now=TS+30)
    assert bundle["procedures"][0]["evidence_strength"] == "single_success"
    assert "仅一次已核验成功" in render_bundle(bundle)


def test_teaching_procedures_are_scoped_to_the_authored_subskill(tmp_path):
    svc = ELMService(tmp_path)
    attempt(svc, 1, strategy="normal", subskill="量折射角")
    attempt(svc, 2, strategy="normal", subskill="判断偏折方向")
    svc.reflect_teaching("s", now=TS+30)

    rows = svc.teaching_procedures("s")
    assert len(rows) == 2
    assert {row["subskill"] for row in rows} == {"量折射角", "判断偏折方向"}
    scoped = svc.procedure_memory.retrieve("s", "折射 法线", concept=C,
        subskill="量折射角", now=TS+40)
    assert len(scoped) == 1 and scoped[0]["subskill"] == "量折射角"
