"""Q2/Q3 集成：每日计划走 ELM + 图谱，返回理由。"""
from __future__ import annotations

import pathlib

from kt.graph import build_graph
from kt.study import StudyService


class FakeElm:
    def beliefs(self, sid, kind=None):
        return {"concept:A": {"kind": "concept", "subject": "A", "mu": 0.2,
                              "status": "unstable", "omega": 0.5, "updated": 1}}

    def facts(self, sid, now=None):
        return []

    def episodes(self, sid):
        return []


class FakeBank:
    def __init__(self, items):
        self.items = items

    def list(self):
        return self.items

    def get(self, pid):
        return next((q for q in self.items if q["id"] == pid), None)


class FakeAgent:
    def __init__(self, items):
        self.bank = FakeBank(items)

    def record_interaction(self, *a, **k):
        return None


class FakeGraph:
    def __init__(self, g):
        self.g = g

    def load(self):
        return self.g


def test_daily_plan_uses_elm_and_graph(tmp_path, monkeypatch):
    import kt.study as study_mod
    monkeypatch.setattr(study_mod, "student_dir", lambda sid: pathlib.Path(tmp_path) / sid)

    g = build_graph({"concepts": [
        {"name": "A", "module": "M", "prereqs": []},
        {"name": "B", "module": "M", "prereqs": ["A"]},
    ]}, [], include_questions=False)
    q = {"id": "q1", "text": "关于 A 的题", "options": ["甲", "乙", "丙", "丁"],
         "answer": "A", "concepts": ["A"], "difficulty": 0.3}
    svc = StudyService(FakeAgent([q]))
    svc.elm = FakeElm()
    svc.graph_store = FakeGraph(g)

    out = svc.plan("s1", size=2)
    assert out["planner"]["source"] == "elm+graph"
    assert out["items"][0]["planner_reason"]
    assert out["items"][0]["problem_id"] == "q1"
    assert out["items"][0]["reason"] in {"unstable", "misconception", "weak_concept", "prerequisite"}


def test_question_flag_off_uses_legacy(tmp_path, monkeypatch):
    import kt.study as study_mod
    monkeypatch.setattr(study_mod, "student_dir", lambda sid: pathlib.Path(tmp_path) / sid)
    monkeypatch.setattr(study_mod, "QUESTION_V2", False)
    g = build_graph({"concepts": [{"name": "A", "module": "M", "prereqs": []}]},
                    [], include_questions=False)
    q = {"id": "q1", "text": "关于 A 的题", "options": ["甲", "乙", "丙", "丁"],
         "answer": "A", "concepts": ["A"], "difficulty": 0.3}
    svc = StudyService(FakeAgent([q]))
    svc.elm = FakeElm()
    svc.graph_store = FakeGraph(g)
    out = svc.plan("s1", size=2)
    assert "planner" not in out
