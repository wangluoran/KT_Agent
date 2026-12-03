"""M5 接入测试：学习会话通过 LearningService 写入 ELM 事件并巩固。"""
from __future__ import annotations

import json
from pathlib import Path

from kt.learning import LearningService
from kt.elm.service import ELMService

ROOT = Path(__file__).resolve().parents[2]
OBJ = ROOT / "data" / "content" / "objectives.json"


def test_learning_session_emits_events_and_episode(tmp_path):
    data = json.loads(OBJ.read_text("utf-8"))
    o = data["objectives"][0]
    oid = o["id"]

    svc = ELMService(root=tmp_path, enabled=True)
    learning = LearningService()
    learning.elm = svc

    sid = "__test_integration"
    r = learning.start_session(sid, oid)
    session_id = r["session"]["id"]

    learning.submit_step(sid, session_id, "observe", {"object": "book"})
    expect = (o.get("diagram", {}).get("answer_by_object") or {}).get("book", [])
    learning.submit_step(sid, session_id, "diagram", {"object": "book", "selected": expect})
    learning.submit_step(sid, session_id, "compare", {})
    correct = (o.get("practice") or {}).get("correct", "")
    learning.submit_step(sid, session_id, "practice", {"answer": correct})
    done = learning.complete_session(sid, session_id)

    assert done["ok"] is True
    summary = svc.summary(sid)
    assert summary["events"] >= 3
    assert summary["beliefs"] >= 1
    b = list(svc.beliefs(sid).values())[0]
    assert b["attempts"] >= 3
    assert svc.episodes(sid)
    assert svc.verify(sid)["deterministic"] is True
