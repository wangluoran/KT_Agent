"""题目池：跨难度层合并，避免每层只有 0~2 道。"""
from __future__ import annotations

from kt.question_gen import QuestionGenerator, qslug
from kt.questions.quality import evidence


class Agent:
    def _client(self):
        return None


def q(qid, level):
    item = {"id": qid, "text": f"L{level} 题", "options": ["甲", "乙", "丙", "丁"],
            "answer": "A", "concepts": ["A"], "difficulty": 0.25 * level,
            "level": level}
    item["quality_review"] = evidence(item, {"answer": "A", "unique": True, "sufficient": True,
        "reasoning": "测试夹具，独立解题审核结果。"}, {
        "correct": True, "explanation_consistent": True, "diagram_consistent": True,
        "goal_aligned": True, "level_appropriate": True, "concepts_used": ["A"], "issues": []})
    return item


def test_pool_all_merges_levels(tmp_path, monkeypatch):
    import kt.question_gen as qg
    monkeypatch.setattr(qg, "QGEN_DIR", tmp_path / "questions")
    gen = QuestionGenerator(Agent())
    for lv in (1, 3):
        slug = qslug("M", "A", lv)
        gen._save(slug, "A", "M", lv, [q(f"gq-{slug}-0", lv)])
    assert len(gen.pool("A", "M", 1)) == 1
    assert len(gen.pool("A", "M", 2)) == 0
    assert len(gen.pool_all("A", "M")) == 2
