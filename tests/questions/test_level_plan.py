"""关卡出题：全概念题池 + 生成池跨层复用。"""
from __future__ import annotations

import pathlib

from kt.study import StudyService


class Bank:
    def __init__(self, items):
        self.items = items

    def list(self):
        return self.items

    def get(self, pid):
        return next((q for q in self.items if q["id"] == pid), None)


class Agent:
    def __init__(self, items):
        self.bank = Bank(items)

    def record_interaction(self, *a, **k):
        return None


class QGen:
    def __init__(self, items):
        self.items = items

    def pool_all(self, concept, module=""):
        return list(self.items)

    def ensure_async(self, *a, **k):
        return False

    def top_up(self, *a, **k):
        self.refreshed = getattr(self, "refreshed", 0) + 1
        return 0


def item(qid, diff):
    return {"id": qid, "text": f"题 {qid}", "options": ["甲", "乙", "丙", "丁"],
            "answer": "A", "concepts": ["A"], "difficulty": diff}


def test_level_mode_uses_all_concept_questions(tmp_path, monkeypatch):
    import kt.study as study_mod
    monkeypatch.setattr(study_mod, "student_dir", lambda sid: pathlib.Path(tmp_path) / sid)
    bank = [item("b1", 0.2), item("b2", 0.5)]
    gen = [item("g1", 0.3), item("g2", 0.6), item("g3", 0.7), item("g4", 0.4)]
    svc = StudyService(Agent(bank), QGen(gen))
    out = svc.plan("s", size=6, concept="A", level=2, module="M")
    ids = [x["problem_id"] for x in out["items"]]
    assert len(ids) == 6
    assert len(set(ids)) == 6
    assert {"b1", "b2", "g1", "g2", "g3", "g4"} == set(ids)


def test_refresh_triggers_top_up(tmp_path, monkeypatch):
    import kt.study as study_mod
    monkeypatch.setattr(study_mod, "student_dir", lambda sid: pathlib.Path(tmp_path) / sid)
    qg = QGen([item("g1", 0.3)])
    svc = StudyService(Agent([item("b1", 0.2)]), qg)
    svc.plan("s", size=4, concept="A", level=2, module="M", refresh=True)
    assert getattr(qg, "refreshed", 0) == 1
