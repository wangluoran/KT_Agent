from __future__ import annotations

import json
from types import SimpleNamespace

import pytest
from fastapi import FastAPI, HTTPException
from fastapi.testclient import TestClient

from kt.elm.service import ELMService
from kt.tutor_learning import GuidedTutor

TS = 1_720_000_000
CONCEPT = "光的折射"


class ScriptedClient:
    def __init__(self, outputs):
        self.outputs = iter(outputs)
        self.calls = []

    def chat(self, messages, **kwargs):
        self.calls.append(messages)
        return json.dumps(next(self.outputs), ensure_ascii=False)


def tutor(tmp_path):
    elm = ELMService(root=tmp_path, enabled=True)
    # Seed verified knowledge-backed memory with a citation-bearing prior event.
    elm.write("stu", "answer", {"concepts": [CONCEPT], "correct": False,
              "item": "q0", "item_version": "v0"}, session="past", ts=TS)
    elm.consolidate("stu", now=TS + 1)
    client = ScriptedClient([
        {"prompt": "Compare the incident ray with the normal."},
        {"prompt": "Decide whether the refracted ray moves toward or away from the normal."},
        {"prompt": "State which medium has the smaller angle to the normal."},
        {"prompt": "In a new setting, a light ray enters water from air. Compare the two angles.", "concept": CONCEPT, "setting": "glass tank"},
        {"correct": True, "feedback": "Correct: the ray bends toward the normal in water.", "reasoning": "The refraction angle is smaller than the incidence angle.", "misconception": ""},
    ])
    agent = SimpleNamespace(_client=lambda: client)
    return GuidedTutor(agent, elm), elm, client


def test_guided_cycle_diagnoses_hints_transfers_and_records_citations(tmp_path):
    flow, elm, client = tutor(tmp_path)
    started = flow.start("stu", "光从空气斜射入水，折射角怎样变化？", CONCEPT,
                         "我觉得角变大，但不知道是和水面比还是法线比。", now=TS + 2)
    cid = started["cycle_id"]
    assert started["phase"] == "diagnose"
    assert started["memory_citations"]
    first = flow.respond("stu", cid, "我把光线和水面的角当成入射角了。", now=TS + 3)
    assert first["phase"] == "hint1" and first["hint_level"] == 1
    second = flow.respond("stu", cid, "应该和法线比，但我还是不确定方向。", now=TS + 4)
    assert second["phase"] == "hint2" and second["hint_level"] == 2
    transfer = flow.respond("stu", cid, "我现在觉得折射光线远离法线。", now=TS + 5)
    assert transfer["phase"] == "transfer"
    assert "new setting" in transfer["transfer_prompt"]
    graded = flow.transfer("stu", cid, transfer["transfer_prompt"],
                           "折射角小于入射角，因为光线靠近法线。", now=TS + 6)
    assert graded["phase"] == "complete" and graded["correct"] is True
    assert "normal" in graded["feedback"]
    assert flow.status("stu", cid)["phase"] == "complete"
    result = flow.complete("stu", cid, "现在知道角是和法线比较。", now=TS + 7)
    assert result["ok"]
    state = flow.status("stu", cid)
    assert state["transfer_correct"] is True
    events = [e for e in elm.store.read("stu") if (e.get("payload") or {}).get("cycle_id") == cid]
    assert sum(e["type"] == "hint" for e in events) == 2
    answer = next(e for e in events if e["type"] == "answer")
    assert answer["payload"]["hints_used"] == 2
    assert answer["payload"]["item_version"]
    assert answer["payload"]["item_status"] == "ai_generated_transfer"
    assert answer["payload"]["item_reviewed"] is False
    assert answer["source"]["memory_citations"]
    assert elm.verify("stu")["snapshot_matches"]
    assert len(client.calls) == 5
    # Explicit limit: tutor-generated transfer is assisted evidence, never mastery.
    belief = elm.beliefs("stu", "concept")[f"concept::{CONCEPT}"]
    assert belief["status"] not in ("independent", "transferred", "retained")


def test_bad_transition_empty_response_and_retryable_model_failure(tmp_path):
    elm = ELMService(root=tmp_path, enabled=True)
    class Client:
        def chat(self, *args, **kwargs):
            raise RuntimeError("offline")
    flow = GuidedTutor(SimpleNamespace(_client=lambda: Client()), elm)
    cycle = flow.start("stu", "問折射", CONCEPT, now=TS)["cycle_id"]
    with pytest.raises(ValueError):
        flow.transfer("stu", cycle, "new", "answer")
    with pytest.raises(ValueError, match="想法"):
        flow.respond("stu", cycle, " ")
    with pytest.raises(RuntimeError, match="offline"):
        flow.respond("stu", cycle, "我的想法", now=TS + 1)
    events = [e for e in elm.store.read("stu") if (e.get("payload") or {}).get("cycle_id") == cycle]
    assert any(e["payload"].get("response") == "我的想法" for e in events)
    assert flow.status("stu", cycle)["phase"] == "diagnose"
    with pytest.raises(ValueError, match="迁移检查"):
        flow.complete("stu", cycle)


def test_transfer_wrong_is_recorded_for_practice_but_not_claimed_mastery(tmp_path):
    elm = ELMService(root=tmp_path)
    client = ScriptedClient([
        {"prompt": "Identify the incident medium."},
        {"prompt": "Compare both angles with the normal."},
        {"prompt": "Check how the speed changes at the boundary."},
        {"prompt": "A ray enters air from water. Which way does it bend?", "concept": CONCEPT, "setting": "cup of water"},
        {"correct": False, "feedback": "Recheck the medium change, then draw the normal.", "reasoning": "The direction was reversed.", "misconception": "The ray direction in air was reversed."}])
    flow = GuidedTutor(SimpleNamespace(_client=lambda: client), elm)
    cid = flow.start("stu", "水到空气", CONCEPT, now=TS)["cycle_id"]
    flow.respond("stu", cid, "思路", now=TS + 1)
    flow.respond("stu", cid, "仍不会", now=TS + 2)
    transfer = flow.respond("stu", cid, "我完成了", now=TS + 3)
    result = flow.transfer("stu", cid, transfer["transfer_prompt"], "向法线靠近", now=TS + 4)
    assert result["phase"] == "needs_practice"
    event = next(e for e in elm.store.read("stu") if e["type"] == "answer")
    assert event["payload"]["correct"] is False
    assert event["payload"]["hints_used"] == 2
    assert event["payload"].get("misconception_id", "").startswith("tutor_single_judgment:")
    assert event["payload"].get("misconception_id") != "The ray direction in air was reversed."


def test_each_guided_turn_retrieves_with_the_current_problem_and_response(tmp_path):
    flow, elm, _ = tutor(tmp_path)
    seen = []
    original_bundle = elm.bundle

    def capture_bundle(sid, context, *args, **kwargs):
        seen.append(context.get("query", ""))
        return original_bundle(sid, context, *args, **kwargs)

    elm.bundle = capture_bundle
    question = "倾斜界面的法线方向如何判断"
    response = "我觉得还是按纸面竖直方向判断"
    cycle = flow.start("stu", question, CONCEPT, now=TS + 20)["cycle_id"]
    flow.respond("stu", cycle, response, now=TS + 21)
    assert question in seen[0]
    assert question in seen[1] and response in seen[1]
