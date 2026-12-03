"""Q3 集成：作答更新概念复习，计划优先返回到期复习。"""
from __future__ import annotations

import pathlib

from kt.review import scheduler as rs
from kt.study import StudyService


class FakeElm:
    def write(self, *a, **k):
        return []

    def beliefs(self, sid, kind=None):
        return {"concept:A": {"kind": "concept", "subject": "A", "mu": 0.4,
                              "status": "attempted", "omega": 0.5,
                              "attempts": 2, "updated": 1}}

    def reactivate_misconceptions(self, sid, subject, now=None):
        return 1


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


def test_answer_schedules_and_plan_prefers_due(tmp_path, monkeypatch):
    import kt.study as study_mod
    monkeypatch.setattr(study_mod, "student_dir", lambda sid: pathlib.Path(tmp_path) / sid)
    monkeypatch.setattr(rs, "student_dir", lambda sid: pathlib.Path(tmp_path) / sid)

    q = {"id": "q1", "text": "关于 A 的题", "options": ["甲", "乙", "丙", "丁"],
         "answer": "A", "concepts": ["A"], "difficulty": 0.3}
    svc = StudyService(FakeAgent([q]))
    svc.elm = FakeElm()

    out = svc.answer("s1", "q1", "A")
    assert out["ok"] and out["is_review"] is False
    assert "A" in rs.load("s1")["concepts"]

    # 把到期时间改到过去，模拟第二天
    doc = rs.load("s1")
    doc["concepts"]["A"]["due"] = 1
    rs.save("s1", doc)

    plan = svc.plan("s1", size=1)
    assert plan["items"][0]["reason"] == "review"
    assert plan["items"][0]["is_review"] is True
    assert plan["items"][0]["target_concept"] == "A"

    out2 = svc.answer("s1", "q1", "A")
    assert out2["is_review"] is True


class FakeElmFirst(FakeElm):
    def beliefs(self, sid, kind=None):
        return {"concept:A": {"kind": "concept", "subject": "A", "mu": 0.3,
                              "status": "attempted", "omega": 0.4,
                              "attempts": 1, "updated": 1}}


def test_first_answer_does_not_create_review(tmp_path, monkeypatch):
    import kt.study as study_mod
    monkeypatch.setattr(study_mod, "student_dir", lambda sid: pathlib.Path(tmp_path) / sid)
    monkeypatch.setattr(rs, "student_dir", lambda sid: pathlib.Path(tmp_path) / sid)

    q = {"id": "q1", "text": "关于 A 的题", "options": ["甲", "乙", "丙", "丁"],
         "answer": "A", "concepts": ["A"], "difficulty": 0.3}
    svc = StudyService(FakeAgent([q]))
    svc.elm = FakeElmFirst()
    out = svc.answer("s1", "q1", "A")
    assert out["is_review"] is False
    due = svc.review_due("s1")
    assert due["due_count"] == 0
    assert due["source"] == "concept"
