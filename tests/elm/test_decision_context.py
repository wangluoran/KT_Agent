from __future__ import annotations

import asyncio
import json

from kt.elm.decision import render_teaching_context, teaching_context
from kt.elm.service import ELMService
from kt.tutor import TutorService


def test_decision_context_renders_actionable_state_not_retrieval_metadata():
    bundle = {
        "retrieval": {"dense_status": "ok", "rrf_score": 0.93, "selected_chunks": 6},
        "learning_state": {
            "status": "evidence_backed_estimate",
            "message": "状态是带来源的历史估计。",
            "beliefs": [{"subject": "根据界面方向确定法线", "status": "assisted",
                         "independent": 0, "transfer": 0, "hints": 1,
                         "consecutive_fail": 1, "provenance": ["evt-1"]}],
            "facts": [{"kind": "self_assessment", "text": "我觉得我会了",
                       "epistemic_type": "self_report", "provenance": ["evt-2"]}],
            "interventions": [{"id": "proc-1", "trigger": "把法线当作纸面竖线",
                               "steps": ["旋转图像并检查垂直关系"], "conditions": ["斜界面"],
                               "failure_boundaries": ["尚无独立迁移验证"], "successes": 0,
                               "failures": 1, "provenance": ["evt-3"]}],
        },
        "retrieved_evidence": [{"role": "student", "event_id": "evt-1",
                                "text": "我总把法线画成纸面竖直方向。", "rrf_score": 0.82}],
    }
    data = teaching_context(bundle)
    rendered = render_teaching_context(bundle)
    assert "不要当作独立掌握" in data["learning_states"][0]["action_guidance"]
    assert data["recommended_teaching_move"]["move"] == "避开已失败讲法并检查困难"
    assert data["recommended_teaching_move"]["evidence_ids"] == ["evt-3"]
    assert "尚未独立验证" in rendered
    assert "避开原样重复" in rendered
    assert "rrf_score" not in rendered and "0.82" not in rendered and "dense_status" not in rendered
    assert "evt-1" in rendered


def test_regular_chat_preloads_memory_before_current_turn_is_written(tmp_path):
    class FakeELM:
        def __init__(self):
            self.events = []
            self.bundle_event_counts = []

        def resolve_concepts(self, sid, query):
            return ["光的折射"]

        def bundle(self, sid, context, **kwargs):
            self.bundle_event_counts.append(len(self.events))
            return {"learning_state": {"status": "evidence_backed_estimate",
                    "message": "历史状态仅供参考。",
                    "beliefs": [{"subject": "量折射角", "status": "independent",
                                 "independent": 2, "provenance": ["old-answer"]}]}}

        def write(self, sid, event_type, payload, **kwargs):
            self.events.append(payload)

    captured = []

    class FakeAgent:
        async def reply_stream(self, msg):
            captured.append(msg.content[0].text)
            if False:
                yield None

    tutor = TutorService.__new__(TutorService)
    tutor.elm = FakeELM()
    tutor.shared_retriever = None
    tutor._sess_file = lambda _sid: tmp_path / "sessions.json"
    tutor._get_agent = lambda *_args: FakeAgent()

    async def run():
        return [event async for event in tutor.stream_chat("stu", "换一张图我该怎么判断折射角？", "s1")]

    events = asyncio.run(run())
    assert tutor.elm.bundle_event_counts == [0]
    assert "ELM 教学决策依据" in captured[0]
    assert "已有多次独立成功记录" in captured[0]
    assert "rrf_score" not in captured[0]
    assert any(e["type"] == "done" for e in events)
    assert len(tutor.elm.events) == 2  # user and fallback assistant transcript are recorded.
