from __future__ import annotations

import json

from kt.elm.service import ELMService
from kt.tutor import TutorService


def test_regular_chat_turns_enter_elm_as_raw_evidence_only(tmp_path):
    tutor = TutorService.__new__(TutorService)
    tutor.elm = ELMService(root=tmp_path, enabled=True)
    transcript = tmp_path / "chat.json"
    tutor._sess_file = lambda _sid: transcript

    tutor._append_turn("learner", "session-a", "user", "我觉得折射角是和水面比较。")
    tutor._append_turn("learner", "session-a", "assistant", "你先找出角的两条边。")

    rows = tutor.elm.store.read("learner")
    assert len(rows) == 2
    assert [row["payload"]["role"] for row in rows] == ["user", "assistant"]
    assert all(row["type"] == "tutor_turn" for row in rows)
    assert all(row["session"] == "chat:session-a" for row in rows)
    assert json.loads(transcript.read_text("utf-8"))["session-a"]["turns"]

    tutor.elm.consolidate("learner")
    bundle = tutor.elm.bundle("learner", {"query": "折射角和法线"})
    assert bundle["learning_state"]["status"] == "insufficient_structured_evidence"
    assert not tutor.elm.beliefs("learner")
