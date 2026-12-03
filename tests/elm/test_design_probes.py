"""设计规则探针：防“一次蒙对”，以及错因纠正后的淘汰时机。"""
from __future__ import annotations

from kt.elm import belief as B
from kt.elm.service import ELMService
from kt.elm.schema import make_event

TS = 1_700_000_000
C = "凸透镜成像的规律"


def _ev(t, payload, ts):
    return make_event("probe", t, payload, session="s", ts=ts)


def test_one_lucky_correct_is_not_independent():
    b = B.empty("concept", C)
    b = B.apply_event(b, _ev("answer", {"concepts": [C], "correct": True, "item": "q1",
                                         "family": C, "hints_used": 0}, TS))
    assert b["independent"] == 1
    assert b["status"] == "attempted"  # 一次蒙对不升级
    b = B.apply_event(b, _ev("answer", {"concepts": [C], "correct": True, "item": "q2",
                                         "family": C, "hints_used": 0}, TS + 60))
    assert b["status"] == "independent"


def test_review_without_independent_base_is_not_retained():
    b = B.empty("concept", C)
    b = B.apply_event(b, _ev("review", {"concepts": [C], "correct": True, "item": "q1",
                                        "is_review": True, "hints_used": 0}, TS))
    assert b["status"] != "retained"


def test_corrected_misconception_retires_after_sustained_success(tmp_path):
    svc = ELMService(root=tmp_path, enabled=True)
    # 两个不同题目提供同一个有来源的语义错因 → 错因事实
    for i in range(2):
        svc.write("probe", "answer", {"concepts": [C], "correct": False, "item": f"w{i}",
                                      "family": C, "response": "B", "hints_used": 0,
                                      "item_version": f"v{i}",
                                      "misconception_id": "lens.object_image_relation",
                                      "misconception_text": "混淆物距与像的正倒关系"},
                  session="s", ts=TS + i)
    svc.consolidate("probe", now=TS + 10)
    facts = svc.facts("probe", now=TS + 10)
    assert facts and facts[0]["kind"] == "misconception"

    # 六次独立做对后再整理；此时 μ 越过 0.75，按设计才停用
    for i in range(6):
        svc.write("probe", "answer", {"concepts": [C], "correct": True, "item": f"c{i}",
                                      "family": C, "hints_used": 0},
                  session="s2", ts=TS + 100 + i * 60)
    svc.consolidate("probe", now=TS + 500)
    active = [f for f in svc.facts("probe", now=TS + 500) if f["kind"] == "misconception"]
    assert not active, "纠正后错因事实仍可被检索"
    all_facts = __import__("kt.elm.facts", fromlist=["FactStore"]).FactStore(tmp_path).load("probe")
    dormant = [f for f in all_facts if f["kind"] == "misconception"]
    assert dormant and dormant[0]["status"] == "dormant"
