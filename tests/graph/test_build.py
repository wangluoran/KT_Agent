"""KG1：概念图构建、DAG 校验、布局与确定性。"""
from __future__ import annotations

import json
from pathlib import Path

from kt.graph import build_graph, compute_layout, validate_graph

ROOT = Path(__file__).resolve().parents[2]


def courses():
    return {"concepts": [
        {"name": "A", "module": "M1", "prereqs": []},
        {"name": "B", "module": "M1", "prereqs": ["A"]},
        {"name": "C", "module": "M2", "prereqs": ["B"]},
    ]}


def questions():
    return [
        {"id": "q1", "text": "Q1", "concepts": ["A", "B"], "difficulty": 0.3},
        {"id": "q2", "text": "Q2", "concepts": ["A", "B"], "difficulty": 0.5},
        {"id": "q3", "text": "Q3", "concepts": ["C"], "difficulty": 0.7},
    ]


def test_build_basic_counts_and_edges():
    g = build_graph(courses(), questions(), include_questions=False)
    assert g["stats"]["concepts"] == 3
    assert g["stats"]["course_concepts"] == 3
    assert g["stats"]["roots"] == 1
    assert g["stats"]["edge_rels"]["prereq_of"] == 2
    assert g["stats"]["edge_rels"].get("assesses", 0) == 0
    # A/B 共现两次，达到阈值
    assert g["stats"]["edge_rels"]["related_to"] == 1
    assert g["validation"]["ok"] is True
    g2 = build_graph(courses(), questions())
    assert g2["stats"]["edge_rels"]["assesses"] == 5


def test_cycle_is_rejected():
    bad = {"concepts": [
        {"name": "A", "module": "M", "prereqs": ["B"]},
        {"name": "B", "module": "M", "prereqs": ["A"]},
    ]}
    g = build_graph(bad, [], include_questions=False)
    v = validate_graph(g)
    assert v["ok"] is False
    assert v["cycles"]
    assert any(i["kind"] == "prereq_cycle" for i in v["issues"])


def test_unknown_prereq_reports_issue():
    bad = {"concepts": [{"name": "A", "module": "M", "prereqs": ["不存在"]}]}
    g = build_graph(bad, [], include_questions=False)
    assert any(i["kind"] == "unknown_prereq" for i in g["issues"])


def test_deterministic_hash():
    a = build_graph(courses(), questions())
    b = build_graph(courses(), questions())
    assert a["hash"] == b["hash"]
    assert a["nodes"] == b["nodes"]


def test_layout_levels_and_lanes():
    g = build_graph(courses(), questions())
    layout = compute_layout(g)
    nodes = layout["nodes"]
    assert nodes["concept:A"]["level"] == 0
    assert nodes["concept:B"]["level"] == 1
    assert nodes["concept:C"]["level"] == 2
    assert nodes["concept:A"]["lane"] != nodes["concept:C"]["lane"]


def test_real_data_builds_cleanly():
    courses_data = json.loads((ROOT / "data" / "content" / "courses.json").read_text("utf-8"))
    bank = json.loads((ROOT / "data" / "content" / "bank" / "questions.json").read_text("utf-8"))
    g = build_graph(courses_data, bank)
    assert g["stats"]["course_concepts"] == 70
    assert g["validation"]["prereq_edges"] == 49
    assert g["stats"]["course_roots"] == 21
    assert g["validation"]["cycles"] == []
    assert g["validation"]["mapping_rate"] <= 1.0
    assert g["stats"]["mapping_rate"] >= 0.95
    assert g["stats"]["concepts"] >= 70


def test_cross_chapter_links():
    courses = {"concepts": [
        {"name": "A", "module": "M1", "prereqs": []},
        {"name": "B", "module": "M2", "prereqs": []},
    ]}
    g = build_graph(courses, [], include_questions=False,
                    cross_links=[{"a": "A", "b": "B", "reason": "综合", "weight": 1.5}])
    assert g["stats"]["cross_chapter_edges"] == 1
    edge = [e for e in g["edges"] if e["rel"] == "related_to"][0]
    assert edge["cross_chapter"] is True
