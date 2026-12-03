"""M1/M2：事件账本、哈希链、信念推导与重放确定性。"""
from __future__ import annotations

import json

import pytest

from kt.elm import belief as B
from kt.elm.belief_store import BeliefStore
from kt.elm.replay import rebuild, verify
from kt.elm.schema import SchemaError, make_event, verify_event
from kt.elm.store import EventStore

TS = 1_700_000_000


def ev(sid="stu1", type="answer", payload=None, ts=TS, session="s1", **kw):
    return make_event(sid, type, payload or {}, ts=ts, session=session, **kw)


def ans(concept="力的平衡", correct=True, item="q1", family=None, hints=0,
        is_review=False, seen_answer=False, **kw):
    payload = {
        "concepts": [concept], "correct": correct, "item": item,
        "family": family or concept, "hints_used": hints,
    }
    if is_review:
        payload["is_review"] = True
    if seen_answer:
        payload["seen_answer"] = True
    return ev(payload=payload, **kw)


# ── schema ──
def test_make_event_and_validate():
    e = ev(payload={"concepts": ["x"]})
    assert e["id"].startswith("evt_")
    assert e["schema"] == 1
    assert verify_event(e) is False  # 还没补 seq/prev/hash


def test_unknown_event_type_rejected():
    with pytest.raises(SchemaError):
        make_event("s", "not_a_type", {})


def test_bad_scope_rejected():
    with pytest.raises(SchemaError):
        make_event("s", "view", {}, scope="public")


# ── store ──
def test_append_builds_chain(tmp_path):
    store = EventStore(tmp_path)
    a = store.append("stu1", ev(payload={"x": 1}))
    b = store.append("stu1", ev(payload={"x": 2}))
    assert a["seq"] == 1 and b["seq"] == 2
    assert b["prev"] == a["hash"]
    assert store.verify_chain("stu1")["ok"] is True


def test_append_is_idempotent(tmp_path):
    store = EventStore(tmp_path)
    fs = {"ts": TS, "idem": "k1"}
    a = store.append("stu1", ev(payload={"x": 1}, **fs))
    b = store.append("stu1", ev(payload={"x": 1}, **fs))
    assert a["id"] == b["id"]
    assert store.count("stu1") == 1


def test_tamper_detected(tmp_path):
    store = EventStore(tmp_path)
    store.append("stu1", ev(payload={"x": 1}))
    p = store.events_path("stu1")
    rows = [json.loads(x) for x in p.read_text("utf-8").splitlines()]
    rows[0]["payload"]["x"] = 999
    p.write_text("\n".join(json.dumps(r, ensure_ascii=False) for r in rows) + "\n", "utf-8")
    res = store.verify_chain("stu1")
    assert res["ok"] is False
    assert any("哈希不匹配" in e for e in res["errors"])


# ── belief ──
def test_status_progression_independent_then_unstable(tmp_path):
    store = EventStore(tmp_path)
    b = B.empty("concept", "力的平衡")
    b = B.apply_event(b, store.append("s", ans(correct=True, item="q1")))
    assert b["status"] == "attempted"
    b = B.apply_event(b, store.append("s", ans(correct=True, item="q2")))
    assert b["status"] == "independent"
    b = B.apply_event(b, store.append("s", ans(correct=False, item="q4")))
    assert b["consecutive_fail"] == 1
    assert b["status"] == "independent"
    b = B.apply_event(b, store.append("s", ans(correct=False, item="q5")))
    assert b["status"] == "unstable"


def test_assisted_and_seen_answer(tmp_path):
    store = EventStore(tmp_path)
    b = B.empty("concept", "c")
    b = B.apply_event(b, store.append("s", ans(correct=True, hints=2)))
    assert b["status"] == "assisted"
    b2 = B.empty("concept", "c2")
    b2 = B.apply_event(b2, store.append("s", ans(concept="c2", correct=True, item="q9", seen_answer=True)))
    assert b2["status"] == "attempted"
    assert b2["mu"] < 0.3


def test_review_success_sets_retained(tmp_path):
    store = EventStore(tmp_path)
    b = B.empty("concept", "c")
    b = B.apply_event(b, store.append("s", ans(correct=True, item="q1")))
    b = B.apply_event(b, store.append("s", ans(correct=True, item="q2")))
    b = B.apply_event(b, store.append("s", ans(correct=True, item="q3", is_review=True)))
    assert b["status"] == "retained"
    assert b["retain"] == 1


def test_teacher_note_overrides(tmp_path):
    store = EventStore(tmp_path)
    b = B.empty("concept", "c")
    e = store.append("s", ev(type="teacher_note", payload={"concepts": ["c"], "status": "assisted"}))
    b = B.apply_event(b, e)
    assert b["teacher_status"] == "assisted"


def test_replay_is_deterministic_and_matches_snapshot(tmp_path):
    store = EventStore(tmp_path)
    for i in range(30):
        store.append("s", ans(correct=(i % 3 != 0), item=f"q{i}", ts=TS + i))
    bstore = BeliefStore(tmp_path)
    bstore.rebuild("s", store=store)
    r1 = verify(store, "s", rounds=3)
    assert r1["deterministic"] is True
    assert r1["snapshot_matches"] is True
    assert r1["events"] == 30


def test_incremental_update_matches_full_rebuild(tmp_path):
    store = EventStore(tmp_path)
    bstore = BeliefStore(tmp_path)
    for i in range(10):
        store.append("s", ans(correct=(i % 2 == 0), item=f"q{i}", ts=TS + i))
    bstore.rebuild("s", store=store)
    full = bstore.digest("s")
    for i in range(10, 20):
        store.append("s", ans(correct=(i % 2 == 1), item=f"q{i}", ts=TS + i))
    bstore.update("s", store.read("s"), store)
    incremental = bstore.digest("s")
    bstore.rebuild("s", store=store)
    assert incremental == bstore.digest("s")
