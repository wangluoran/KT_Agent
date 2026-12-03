"""M3/M4/M6 集成：事实抽取、巩固、检索 Bundle、治理。"""
from __future__ import annotations

from kt.elm import facts as facts_mod
from kt.elm.service import ELMService

TS = 1_700_000_000
CONCEPT = "凸透镜成像的规律"


def seed(tmp_path, sid="stu"):
    svc = ELMService(root=tmp_path, enabled=True)
    for i, opt in enumerate(["B", "B", "B"]):
        svc.write(sid, "answer", {
            "concepts": [CONCEPT], "correct": False, "item": f"q{i}",
            "family": CONCEPT, "response": opt, "hints_used": 0,
            "item_version": f"v{i}", "misconception_id": "lens.object_image_relation",
            "misconception_text": "混淆物距与像的正倒关系",
        }, session="s1", ts=TS + i * 60)
    svc.write(sid, "hint", {"concepts": [CONCEPT], "level": 2}, session="s1", ts=TS + 200)
    svc.write(sid, "answer", {
        "concepts": [CONCEPT], "correct": True, "item": "q4",
        "family": CONCEPT, "hints_used": 2,
    }, session="s1", ts=TS + 240)
    return svc


# ── facts ──
def test_fact_merge_similar_texts():
    a = facts_mod.make_fact("misconception", CONCEPT, "把像的正倒与物距混淆", ts=TS)
    b = facts_mod.make_fact("misconception", CONCEPT, "把像的正倒和物距混淆了", ts=TS + 10)
    facts, action = facts_mod.merge([a], b, now=TS + 10)
    assert action == "merged"
    assert len(facts) == 1
    assert facts[0]["count"] == 2
    assert facts[0]["status"] == "confirmed"


def test_fact_ttl_and_retire():
    f = facts_mod.make_fact("misconception", CONCEPT, "x", ts=TS, ttl_days=1)
    assert len(facts_mod.active([f], now=TS + 3600)) == 1
    assert len(facts_mod.active([f], now=TS + 3 * 86400)) == 0
    f["status"] = "retired"
    assert facts_mod.active([f], now=TS) == []


# ── consolidate ──
def test_consolidate_extracts_episode_and_facts(tmp_path):
    svc = seed(tmp_path)
    report = svc.consolidate("stu", now=TS + 300)
    assert report["changed"] is True
    assert report["episodes"] == 1
    assert report["facts_added"] >= 2  # 错因 + 提示策略
    facts = svc.facts("stu", now=TS + 300)
    kinds = {f["kind"] for f in facts}
    assert "misconception" in kinds and "strategy" in kinds
    episodes = svc.episodes("stu")
    assert len(episodes) == 1
    assert "作答 4 题" in episodes[0]["summary"]


def test_consolidate_is_idempotent(tmp_path):
    svc = seed(tmp_path)
    svc.consolidate("stu", now=TS + 300)
    before = len(svc.facts("stu", now=TS + 300))
    report = svc.consolidate("stu", now=TS + 400)
    assert report["changed"] is False
    assert len(svc.facts("stu", now=TS + 400)) == before


def test_graph_has_expected_edges(tmp_path):
    svc = seed(tmp_path)
    svc.consolidate("stu", now=TS + 300)
    graph = svc.consolidator.load_graph("stu")
    rels = {e["rel"] for e in graph["edges"]}
    assert "covers" in rels
    assert "explains" in rels
    assert len(graph["nodes"]) >= 3


# ── retrieve ──
def test_bundle_contains_belief_fact_episode(tmp_path):
    svc = seed(tmp_path)
    svc.consolidate("stu", now=TS + 300)
    b = svc.bundle("stu", {"concepts": [CONCEPT]}, consumer="tutor", now=TS + 3600)
    assert b["beliefs"] and b["facts"] and b["episodes"]
    assert b["token_estimate"] > 0
    assert b["citations"]
    assert "不得直接给出选项答案" in b["constraints"]


def test_bundle_is_deterministic_and_budgeted(tmp_path):
    svc = seed(tmp_path)
    svc.consolidate("stu", now=TS + 300)
    b1 = svc.bundle("stu", {"concepts": [CONCEPT]}, consumer="coach", now=TS + 3600)
    b2 = svc.bundle("stu", {"concepts": [CONCEPT]}, consumer="coach", now=TS + 3600)
    assert b1 == b2
    assert b1["token_estimate"] <= 200


def test_teacher_view_excludes_private_facts(tmp_path):
    svc = seed(tmp_path)
    svc.consolidate("stu", now=TS + 300)
    student = svc.bundle("stu", {"concepts": [CONCEPT]}, viewer="student", now=TS + 3600)
    teacher = svc.bundle("stu", {"concepts": [CONCEPT]}, viewer="teacher", now=TS + 3600)
    assert student["facts"]
    assert teacher["facts"] == []


# ── governance ──
def test_forget_fact_removes_from_bundle(tmp_path):
    svc = seed(tmp_path)
    svc.consolidate("stu", now=TS + 300)
    target = svc.facts("stu", now=TS + 300)[0]["id"]
    res = svc.forget("stu", target, actor="student")
    assert res["ok"] is True
    b = svc.bundle("stu", {"concepts": [CONCEPT]}, now=TS + 3600)
    assert target not in [f["id"] for f in b["facts"]]
    assert any(a["action"] == "forget_fact" for a in svc.audit("stu"))


def test_export_strips_provenance(tmp_path):
    svc = seed(tmp_path)
    svc.consolidate("stu", now=TS + 300)
    data = svc.export("stu")
    assert data["facts"]
    assert all("provenance" not in f for f in data["facts"])
    assert all("provenance" not in e for e in data["episodes"])


# ── service ──
def test_write_idempotent(tmp_path):
    svc = ELMService(root=tmp_path, enabled=True)
    payload = {"concepts": [CONCEPT], "correct": True, "item": "q1"}
    a = svc.write("stu", "answer", payload, session="s", ts=TS, idem="once")
    b = svc.write("stu", "answer", payload, session="s", ts=TS, idem="once")
    assert a["id"] == b["id"]
    assert svc.summary("stu", now=TS + 10)["events"] == 1


def test_summary_and_verify(tmp_path):
    svc = seed(tmp_path)
    s = svc.summary("stu", now=TS + 3600)
    assert s["events"] == 5
    assert s["beliefs"] == 1
    assert s["chain_ok"] is True
    v = svc.verify("stu")
    assert v["deterministic"] is True
    assert v["snapshot_matches"] is True
