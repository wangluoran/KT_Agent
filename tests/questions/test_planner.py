"""Q2：ELM 目标选择与题目选择。"""
from __future__ import annotations

from kt.graph import build_graph
from kt.questions.planner import build_targets, plan_daily, select_items


class FakeElm:
    def __init__(self, beliefs=None, facts=None, episodes=None):
        self._b = beliefs or {}
        self._f = facts or []
        self._e = episodes or []

    def beliefs(self, sid, kind=None):
        return self._b

    def facts(self, sid, now=None):
        return self._f

    def episodes(self, sid):
        return self._e


def graph():
    courses = {"concepts": [
        {"name": "A", "module": "M1", "prereqs": []},
        {"name": "B", "module": "M1", "prereqs": ["A"]},
        {"name": "C", "module": "M2", "prereqs": ["B"]},
    ]}
    return build_graph(courses, [], include_questions=False)


def belief(name, status="attempted", mu=0.2, updated=100):
    return {f"concept:{name}": {"kind": "concept", "subject": name, "mu": mu,
                                 "status": status, "omega": 0.6, "updated": updated}}


def item(qid, concept, difficulty=0.35, status="published", family=None):
    return {"id": qid, "text": f"关于{concept}的题", "options": ["甲", "乙", "丙", "丁"],
            "answer": "A", "concepts": [concept], "difficulty": difficulty,
            "status": status, "family_id": family or f"{concept}-family"}


def test_targets_respect_prerequisites():
    g = graph()
    elm = FakeElm(beliefs=belief("A", "unstable", 0.2))
    targets = build_targets(elm, "s1", g, limit=5)
    names = {t["concept"] for t in targets}
    assert "A" in names
    assert "B" not in names and "C" not in names
    assert targets[0]["reason_code"] == "unstable"


def test_target_after_prereq_mastered():
    g = graph()
    elm = FakeElm(beliefs=belief("A", "independent", 0.85))
    names = {t["concept"] for t in build_targets(elm, "s1", g, limit=5)}
    assert "B" in names and "C" not in names


def test_misconception_reason():
    g = graph()
    elm = FakeElm(
        beliefs=belief("A", "attempted", 0.4),
        facts=[{"kind": "misconception", "subject": "A", "text": "把支持力画在物体上", "status": "confirmed"}],
    )
    t = build_targets(elm, "s1", g, limit=3)[0]
    assert t["reason_code"] == "misconception"
    assert "错因" in t["reason"]


def test_select_items_skips_invalid_and_candidate():
    g = graph()
    elm = FakeElm(beliefs=belief("A", "unstable", 0.2))
    targets = build_targets(elm, "s1", g, limit=3)
    items = [
        item("ok", "A"),
        item("bad", "A", status="candidate"),
        {"id": "dup", "text": "选项重复", "options": ["甲", "甲", "丙", "丁"],
         "answer": "A", "concepts": ["A"], "difficulty": 0.4, "status": "published"},
    ]
    picks = select_items(targets, items, limit=5)
    assert [p["item"]["id"] for p in picks] == ["ok"]
    assert picks[0]["reason_code"] == "unstable"


def test_select_diversity_one_family():
    g = graph()
    elm = FakeElm(beliefs=belief("A", "unstable", 0.2))
    targets = build_targets(elm, "s1", g, limit=3)
    items = [item("a1", "A", family="same"), item("a2", "A", family="same"),
             item("a3", "A", family="other")]
    picks = select_items(targets, items, limit=5)
    assert [p["item"]["id"] for p in picks] == ["a1", "a3"]


def test_plan_daily_returns_targets_and_picks():
    g = graph()
    elm = FakeElm(beliefs=belief("A", "unstable", 0.2))
    plan = plan_daily(elm, "s1", g, [item("a1", "A")], limit=4)
    assert plan["targets"] and plan["picks"]
    assert plan["picks"][0]["target_concept"] == "A"


def test_integration_target_requires_both_concepts():
    g = build_graph({"concepts": [
        {"name": "A", "module": "M1", "prereqs": []},
        {"name": "B", "module": "M2", "prereqs": []},
    ]}, [], include_questions=False,
        cross_links=[{"a": "A", "b": "B", "reason": "综合", "weight": 1.5}])
    elm = FakeElm(beliefs={**belief("A", "independent", 0.9), **belief("B", "independent", 0.9)})
    targets = build_targets(elm, "s1", g, limit=5)
    assert any(t["reason_code"] == "integration" for t in targets)
    cand = {"id": "both", "text": "综合题", "options": ["甲", "乙", "丙", "丁"],
            "answer": "A", "concepts": ["A", "B"], "difficulty": 0.8,
            "status": "published"}
    picks = select_items(targets, [cand])
    assert picks and picks[0]["reason_code"] == "integration"


def test_kt_band_preferred():
    g = graph()
    elm = FakeElm(beliefs=belief("A", "unstable", 0.2))
    targets = build_targets(elm, "s1", g, limit=3)
    items = [item("high", "A", 0.4), item("band", "A", 0.6)]
    picks = select_items(targets, items, kt_probs={"high": 0.95, "band": 0.68})
    assert picks[0]["item"]["id"] == "band"
    assert picks[0]["p_correct"] == 0.68
