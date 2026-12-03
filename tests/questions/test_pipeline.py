"""Q4：候选流水线状态与元数据。"""
from __future__ import annotations

from kt.questions.pipeline import ensure_metadata, is_visible, make_candidate, publish, verify
from kt.questions.quality import evidence


def raw(**kw):
    base = {"id": "q1", "text": "物体做匀速直线运动时合力为多少？",
            "options": ["零", "重力", "摩擦力", "支持力"], "answer": "A",
            "concepts": ["二力平衡"], "difficulty": 0.4}
    base.update(kw)
    return base


def test_candidate_defaults_and_metadata():
    c = make_candidate(raw(), model="m", prompt_version="p1")
    assert c["status"] == "candidate"
    assert c["family_id"] == "二力平衡"
    assert c["context_id"] == "q1"
    assert c["validation"]["ok"] is True
    assert is_visible(c) is False


def test_invalid_candidate_not_verified():
    c = make_candidate(raw(options=["零", "零", "丙", "丁"]))
    assert verify(c)["status"] == "candidate"


def test_publish_requires_validation():
    c = make_candidate(raw())
    assert verify(c)["status"] == "candidate"
    c["quality_review"] = evidence(c, {"answer": "A", "unique": True, "sufficient": True,
        "reasoning": "匀速直线运动，物体处于平衡状态。"}, {
        "correct": True, "explanation_consistent": True, "diagram_consistent": True,
        "goal_aligned": True, "level_appropriate": True, "concepts_used": ["二力平衡"], "issues": []})
    v = verify(c)
    assert v["status"] == "verified"
    p = publish(v, reviewer="t1")
    assert p["status"] == "published"
    assert p["provenance"]["reviewed_by"] == "t1"
    assert is_visible(p) is True


def test_legacy_missing_status_is_visible():
    assert ensure_metadata({"id": "legacy", "concepts": ["A"]}, default_status="published")["status"] == "published"
    assert is_visible({"id": "legacy", "concepts": ["A"]}) is True
