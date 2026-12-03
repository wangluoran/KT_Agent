from __future__ import annotations

import json
import threading

import pytest
from pydantic import BaseModel, ConfigDict

from kt.harness import Action, Finish, Harness, Policy, RunStore, Tool
from kt.harness.agent import register_agent


class TwoSteps:
    name, version = "test", "1"

    def next(self, task):
        for key in ("one", "two"):
            if key not in task["results"]:
                return Action(key, "echo", {"key": key})
        return Finish(task["results"])


def setup(tmp_path, handler=None, replay_safe=True):
    harness = Harness(RunStore(tmp_path))
    harness.register_workflow(TwoSteps())
    harness.register_tool(Tool("echo", "Echo", handler or (lambda c, a: a), replay_safe=replay_safe))
    return harness


def create(harness, **budgets):
    return harness.create("test", {}, owner="alice", policy=Policy(("echo",), **budgets))


def test_durable_outputs_events_artifacts_and_owner_isolation(tmp_path):
    h = setup(tmp_path)
    task = create(h)
    result = h.run(task["id"])
    assert result["status"] == "done"
    assert result["result"] == {"one": {"key": "one"}, "two": {"key": "two"}}
    assert [a["step"] for a in result["artifacts"]] == ["one", "two"]
    assert [e["seq"] for e in result["events"]] == list(range(1, len(result["events"]) + 1))
    assert RunStore(tmp_path).get(task["id"]) == result
    assert not h.store.list(owner="bob")
    assert h.store.list(owner="alice")[0]["id"] == task["id"]
    with pytest.raises(ValueError):
        h.store.get("../secret")


def test_restart_resumes_after_completed_step(tmp_path):
    calls = []
    def handle(context, args):
        calls.append(args["key"])
        if args["key"] == "one":
            context.harness.control(context.run_id, "pause")
        return args
    first = setup(tmp_path, handle)
    task = create(first)
    assert first.run(task["id"])["status"] == "paused"
    second = setup(tmp_path, lambda c, a: calls.append(a["key"]) or a)
    final = second.resume(task["id"], background=False)
    assert final["status"] == "done"
    assert calls == ["one", "two"]


@pytest.mark.parametrize("safe,expected", [(True, "done"), (False, "needs_review")])
def test_crash_recovery_respects_side_effect_boundary(tmp_path, safe, expected):
    calls = []
    h = setup(tmp_path, lambda c, a: calls.append(a["key"]) or a, replay_safe=safe)
    task = create(h)
    task["status"] = "running"
    task["calls"] = 1
    task["steps"] = [{"key": "one", "tool": "echo", "arguments": {"key": "one"},
                      "version": "1", "replay_safe": safe, "status": "running", "attempts": 1}]
    h.store.save(task)
    assert h.recover() == 1
    result = h.resume(task["id"], background=False)
    assert result["status"] == expected
    assert calls == (["one", "two"] if safe else [])


def test_safe_retry_and_unsafe_failure(tmp_path):
    calls = []
    def flaky(c, a):
        calls.append(a["key"])
        if len(calls) == 1:
            raise TimeoutError("transient")
        return a
    h = setup(tmp_path / "safe", flaky)
    assert h.run(create(h)["id"])["status"] == "done"
    assert calls == ["one", "one", "two"]
    calls.clear()
    h = setup(tmp_path / "unsafe", flaky, replay_safe=False)
    assert h.run(create(h)["id"])["status"] == "needs_review"
    assert calls == ["one"]


@pytest.mark.parametrize("budget", [{"max_steps": 1}, {"max_calls": 1}])
def test_budgets_bound_work(tmp_path, budget):
    h = setup(tmp_path)
    result = h.run(create(h, **budget)["id"])
    assert result["status"] == "budget_exceeded"
    assert len(result["artifacts"]) == 1


def test_deadline_and_denied_tool_never_execute(tmp_path):
    calls = []
    h = setup(tmp_path, lambda c, a: calls.append(a) or a)
    task = create(h)
    task["created"] -= 9999
    h.store.save(task)
    assert h.run(task["id"])["status"] == "budget_exceeded"
    task = h.create("test", {}, owner="alice", policy=Policy(()))
    result = h.run(task["id"])
    assert result["status"] == "failed"
    assert "denied" in result["error"]
    assert not calls


def test_cancel_inflight_commits_observation_then_stops(tmp_path):
    entered, release = threading.Event(), threading.Event()
    def blocking(c, a):
        entered.set()
        assert release.wait(3)
        return a
    h = setup(tmp_path, blocking)
    task = create(h)
    worker = threading.Thread(target=h.run, args=(task["id"],))
    worker.start()
    try:
        assert entered.wait(3)
        h.control(task["id"], "cancel")
        with pytest.raises(ValueError, match="active"):
            h.run(task["id"])
    finally:
        release.set()
        worker.join(3)
    result = h.store.get(task["id"])
    assert result["status"] == "cancelled"
    assert len(result["artifacts"]) == 1
    with pytest.raises(ValueError):
        h.resume(task["id"], background=False)


def test_schema_validation_and_version_pin(tmp_path):
    class Input(BaseModel):
        model_config = ConfigDict(extra="forbid")
        other: int
    h = Harness(RunStore(tmp_path))
    h.register_workflow(TwoSteps())
    h.register_tool(Tool("echo", "Echo", lambda c, a: a, Input))
    assert h.run(create(h)["id"])["status"] == "failed"
    task = create(h)
    h.tools["echo"] = Tool("echo", "Echo", lambda c, a: a, version="2")
    result = h.run(task["id"])
    assert result["status"] == "failed"
    assert "version changed" in result["error"]
    assert result["calls"] == 0


def test_agent_observes_failure_replans_and_rechecks_final_answer(tmp_path):
    h = Harness(RunStore(tmp_path))
    h.register_tool(Tool("search", "Search", lambda c, a: {"fact": "F=ma"}))
    def unavailable(c, a):
        raise RuntimeError("source offline")
    h.register_tool(Tool("offline", "Unavailable source", unavailable))
    decisions = iter([
        {"type": "call", "tool": "offline", "arguments": {}},
        {"type": "call", "tool": "search", "arguments": {}},
        {"type": "finish", "answer": "missing citation"},
        {"type": "finish", "answer": "F=ma [action:1]"},
    ])
    prompts = []
    class Client:
        def chat(self, messages, **kwargs):
            prompts.append(json.loads(messages[1]["content"]))
            return json.dumps(next(decisions))
    register_agent(h, Client, ("search", "offline"))
    task = h.create("agent.research", {"goal": "Find Newton's law"}, owner="alice",
                    policy=Policy(("search", "offline", "agent.decide", "agent.evaluate")))
    result = h.run(task["id"])
    assert result["status"] == "done", result["error"]
    assert result["result"]["answer"] == "F=ma [action:1]"
    assert "offline" in prompts[1]["observations"][0]["output"]
    assert prompts[-1]["feedback"][0]["accepted"] is False


def test_agent_rejects_tool_escalation(tmp_path):
    h = Harness(RunStore(tmp_path))
    class Client:
        def chat(self, *args, **kwargs):
            return '{"type":"call","tool":"lesson.publish","arguments":{}}'
    register_agent(h, Client, ())
    task = h.create("agent.research", {"goal": "Publish something"}, owner="alice",
                    policy=Policy(("agent.decide", "agent.evaluate")))
    result = h.run(task["id"])
    assert result["status"] == "failed"
    assert "outside its catalog" in result["error"]
