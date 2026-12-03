"""KG2：学生叠加层、地图/节点/路径/下一步。"""
from __future__ import annotations

import json

from kt.graph import build_graph
from kt.graph.overlay import build_overlay
from kt.graph.query import map_payload, next_concepts, node_payload, prereq_path
from kt.graph.store import GraphStore


def graph():
    courses = {"concepts": [
        {"name": "A", "module": "M1", "prereqs": []},
        {"name": "B", "module": "M1", "prereqs": ["A"]},
        {"name": "C", "module": "M2", "prereqs": ["B"]},
    ]}
    questions = [
        {"id": "q1", "text": "Q1", "concepts": ["A", "B"], "difficulty": 0.3},
        {"id": "q2", "text": "Q2", "concepts": ["A"], "difficulty": 0.5},
        {"id": "q3", "text": "Q3", "concepts": ["C"], "difficulty": 0.7},
    ]
    return build_graph(courses, questions)


def beliefs(a_status="unstable", a_mu=0.3):
    return {"concept:A": {"kind": "concept", "subject": "A", "mu": a_mu,
                          "status": a_status, "omega": 0.5, "updated": 100}}


def test_overlay_unseen_and_misconception():
    g = graph()
    ov = build_overlay(g, beliefs(), [{"kind": "misconception", "subject": "A",
                                       "text": "错因", "status": "confirmed"}])
    assert ov["concept:A"]["status"] == "unstable"
    assert ov["concept:A"]["active_misconceptions"] == 1
    assert ov["concept:A"]["reason"]
    assert ov["concept:B"]["status"] == "unseen"
    assert ov["concept:B"]["m"] is None


def test_map_filters_module_and_edges():
    g = graph()
    ov = build_overlay(g, beliefs(), [])
    m = map_payload(g, ov, module="M1")
    ids = {n["id"] for n in m["nodes"]}
    assert ids == {"concept:A", "concept:B"}
    assert all(e["source"] in ids and e["target"] in ids for e in m["edges"])
    assert "concept:A" in m["overlay"] and "concept:C" not in m["overlay"]


def test_next_respects_prerequisites():
    g = graph()
    ov = build_overlay(g, beliefs(a_status="unstable"), [])
    items = next_concepts(g, ov, limit=3)
    assert items[0]["label"] == "A"
    assert all(i["label"] != "C" for i in items)
    # A 掌握后，B 才可进入
    ov2 = build_overlay(g, beliefs(a_status="independent"), [])
    labels = [i["label"] for i in next_concepts(g, ov2, limit=3)]
    assert "B" in labels and "C" not in labels


def test_prereq_path():
    g = graph()
    res = prereq_path(g, "A", "C")
    assert res["ok"] is True
    assert res["path"] == ["A", "B", "C"]
    assert prereq_path(g, "C", "A")["ok"] is False


def test_node_payload_concept_and_question():
    g = graph()
    ov = build_overlay(g, beliefs(), [])
    a = node_payload(g, "concept:A", ov)
    assert [s["label"] for s in a["successors"]] == ["B"]
    assert len(a["questions"]) == 2
    q = node_payload(g, "question:q1", ov)
    assert {c["label"] for c in q["concepts"]} == {"A", "B"}


def test_graph_store_reads_latest(tmp_path):
    g = graph()
    d = tmp_path / "graph"
    d.mkdir()
    (d / "kg-test.json").write_text(json.dumps(g, ensure_ascii=False), "utf-8")
    (d / "latest.json").write_text(json.dumps({"file": "kg-test.json"}), "utf-8")
    store = GraphStore(d)
    loaded = store.load()
    assert loaded["hash"] == g["hash"]
    assert store.version() == g["version"]
