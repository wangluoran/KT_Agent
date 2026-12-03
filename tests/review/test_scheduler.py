"""Q3：概念级复习调度与队列。"""
from __future__ import annotations

import pathlib

from kt.graph import build_graph
from kt.review import scheduler as rs


def use_tmp(tmp_path, monkeypatch):
    monkeypatch.setattr(rs, "student_dir", lambda sid: pathlib.Path(tmp_path) / sid)


def graph():
    return build_graph({"concepts": [
        {"name": "A", "module": "M", "prereqs": []},
        {"name": "B", "module": "M", "prereqs": ["A"]},
    ]}, [], include_questions=False)


def test_first_learning_not_scheduled(tmp_path, monkeypatch):
    use_tmp(tmp_path, monkeypatch)
    # attempts=1 且未掌握：不排复习
    res = rs.update("s", "A", correct=True, status="attempted", attempts=1, now=1000)
    assert res["scheduled"] is False


def test_second_attempt_schedules_and_interval_by_status(tmp_path, monkeypatch):
    use_tmp(tmp_path, monkeypatch)
    res = rs.update("s", "A", correct=True, status="independent", attempts=2, now=1000)
    assert res["scheduled"] is True
    assert res["interval"] == 7
    assert rs.due_concepts("s", now=1000) == {}
    assert "A" in rs.due_concepts("s", now=1000 + 8 * 86400)


def test_wrong_answer_shortens():
    assert rs.interval_days("independent", False, previous=7) <= 4
    assert rs.interval_days("unstable", True) == 1


def test_queue_picks_a_different_item(tmp_path, monkeypatch):
    use_tmp(tmp_path, monkeypatch)
    items = {"A": [{"id": "q1", "text": "一"}, {"id": "q2", "text": "二"}]}
    rs.update("s", "A", correct=True, status="independent", attempts=2, item="q1",
              now=1000)
    q = rs.queue("s", graph(), items, now=1000 + 8 * 86400)
    assert q and q[0]["item"]["id"] == "q2"
    assert q[0]["concept"] == "A"


def test_queue_orders_by_graph_depth(tmp_path, monkeypatch):
    use_tmp(tmp_path, monkeypatch)
    items = {"A": [{"id": "qa"}], "B": [{"id": "qb"}]}
    rs.update("s", "A", correct=True, status="independent", attempts=2, item="qa", now=1000)
    rs.update("s", "B", correct=True, status="independent", attempts=2, item="qb", now=1000)
    q = rs.queue("s", graph(), items, now=1000 + 8 * 86400)
    assert [x["concept"] for x in q] == ["A", "B"]


def test_migrate_legacy(tmp_path, monkeypatch):
    use_tmp(tmp_path, monkeypatch)
    items = {"A": [{"id": "q1", "text": "一", "concepts": ["A"]}]}
    n = rs.migrate_legacy("s", items, {"q1": {"due": 2000, "last": 1000,
                                             "reps": 2, "lapses": 0}})
    assert n == 1
    doc = rs.load("s")
    assert doc["concepts"]["A"]["due"] == 2000
    assert doc["concepts"]["A"]["last_item"] == "q1"
