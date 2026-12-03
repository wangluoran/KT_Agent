"""Q1：题目规范化、校验、去重、答案均衡。"""
from __future__ import annotations

from kt.questions import (
    answer_distribution,
    audit_items,
    balance_batch,
    find_duplicates,
    normalize_item,
    validate_item,
)


def item(**kw):
    base = {
        "id": "q1", "text": "物体做匀速直线运动时，合力为多少？",
        "options": ["零", "重力", "摩擦力", "支持力"], "answer": "A",
        "difficulty": 0.4, "concepts": ["二力平衡"],
    }
    base.update(kw)
    return base


def test_answer_normalization_letter_and_text():
    assert normalize_item(item(answer="A"))["answer"] == "A"
    assert normalize_item(item(answer="零"))["answer"] == "A"
    assert normalize_item(item(answer="A. 零"))["answer"] == "A"


def test_validate_rejects_bad_items():
    assert validate_item(item(options=["零", "零", "摩擦力", "支持力"]))["issues"] == ["options_duplicate"]
    assert "answer_not_in_options" in validate_item(item(answer="Z"))["issues"]
    assert "banned_option" in validate_item(item(options=["以上都对", "B", "C", "D"]))["issues"]
    assert validate_item(item())["ok"] is True


def test_dedupe_exact_and_near():
    a = item(id="a", text="物体做匀速直线运动时合力为零")
    b = item(id="b", text="物体做匀速直线运动时，合力为零。")
    c = item(id="c", text="物体做匀速直线运动时合力为零，这个说法正确吗")
    exact = find_duplicates([a, b], threshold=0.9)
    assert any(p["kind"] == "exact" for p in exact)
    near = find_duplicates([a, c], threshold=0.8)
    assert near and near[0]["kind"] == "near"


def test_balance_batch_distribution():
    items = [item(id=f"q{i}", answer="A") for i in range(20)]
    balanced = balance_batch(items)
    dist = answer_distribution(balanced)
    assert dist == {"A": 5, "B": 5, "C": 5, "D": 5}


def test_audit_reports_issues():
    report = audit_items([item(), item(id="q2", options=["零", "零", "C", "D"])])
    assert report["count"] == 2
    assert report["invalid"] >= 1
    assert "options_duplicate" in report["failure_counts"]
