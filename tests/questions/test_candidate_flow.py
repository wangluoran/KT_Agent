"""Q4：候选发布到题库（不调用 LLM）。"""
from __future__ import annotations

import json

import kt.question_gen as qg_mod
from kt.question_gen import QuestionGenerator
from kt.questions.pipeline import make_candidate
from kt.questions.quality import evidence


class FakeBank:
    def __init__(self):
        self.items = []

    def import_batch(self, items):
        self.items.extend(items)
        return {"added": len(items)}


class FakeAgent:
    def __init__(self):
        self.bank = FakeBank()


def candidate():
    return make_candidate({
        "id": "cand-1", "text": "关于凸透镜成像的题",
        "options": ["甲", "乙", "丙", "丁"], "answer": "A",
        "concepts": ["凸透镜成像的规律"], "difficulty": 0.4,
    }, generator="test", prompt_version="t")


def test_publish_moves_candidate_to_bank(tmp_path, monkeypatch):
    monkeypatch.setattr(qg_mod, "CAND_DIR", tmp_path / "candidates")
    qg_mod.CAND_DIR.mkdir()
    c = candidate()
    c["quality_review"] = evidence(c, {"answer": "A", "unique": True, "sufficient": True,
        "reasoning": "测试夹具，独立解题的审核结果。"}, {
        "correct": True, "explanation_consistent": True, "diagram_consistent": True,
        "goal_aligned": True, "level_appropriate": True,
        "concepts_used": c["concepts"], "issues": []})
    (qg_mod.CAND_DIR / "one.json").write_text(
        json.dumps({"version": 1, "questions": [c]}, ensure_ascii=False), "utf-8")
    agent = FakeAgent()
    gen = QuestionGenerator(agent)
    r = gen.publish_candidate(c["id"], actor="t1")
    assert r["ok"] is True and r["added"] == 1
    assert agent.bank.items[0]["status"] == "published"
    saved = json.loads((qg_mod.CAND_DIR / "one.json").read_text("utf-8"))
    assert saved["questions"][0]["status"] == "published"


def test_invalid_candidate_cannot_publish(tmp_path, monkeypatch):
    monkeypatch.setattr(qg_mod, "CAND_DIR", tmp_path / "candidates")
    qg_mod.CAND_DIR.mkdir()
    bad = candidate()
    bad["options"] = ["甲", "甲", "丙", "丁"]
    bad["validation"] = {"ok": False, "issues": ["options_duplicate"]}
    (qg_mod.CAND_DIR / "bad.json").write_text(
        json.dumps({"version": 1, "questions": [bad]}, ensure_ascii=False), "utf-8")
    gen = QuestionGenerator(FakeAgent())
    r = gen.publish_candidate(bad["id"])
    assert r["ok"] is False
