"""Bounded plan/act/observe loop with durable steps and cooperative controls.

Handlers execute in-process. Deadlines/cancellation are checked at boundaries;
handlers must apply their own I/O timeouts. Unsafe side effects are never retried
automatically after failure or a crash with an uncommitted result.
"""
from __future__ import annotations

import copy
import json
import threading
import time
import uuid
from dataclasses import asdict

from .schema import Action, Finish, Policy, Tool, Workflow
from .store import RunStore


def _event(task: dict, kind: str, **data) -> None:
    task["events"].append({"seq": len(task["events"]) + 1, "at": time.time(),
                           "kind": kind, **data})


class RunContext:
    def __init__(self, harness: "Harness", run_id: str, step_key: str, owner: str):
        self.harness, self.run_id, self.step_key, self.owner = harness, run_id, step_key, owner

    def emit(self, message: str, **data) -> None:
        with self.harness.store.lock:
            task = self.harness.store.get(self.run_id)
            _event(task, "tool.progress", step=self.step_key, message=message, data=data)
            self.harness.store.save(task)


class Harness:
    def __init__(self, store: RunStore, concurrency: int = 2):
        if concurrency < 1:
            raise ValueError("Concurrency must be positive")
        self.store = store
        self.tools: dict[str, Tool] = {}
        self.workflows: dict[str, Workflow] = {}
        self._active: set[str] = set()
        self._threads: dict[str, threading.Thread] = {}
        self._slots = threading.BoundedSemaphore(concurrency)

    def register_tool(self, tool: Tool) -> None:
        if tool.name in self.tools:
            raise ValueError(f"Duplicate tool: {tool.name}")
        self.tools[tool.name] = tool

    def register_workflow(self, workflow: Workflow) -> None:
        if workflow.name in self.workflows:
            raise ValueError(f"Duplicate workflow: {workflow.name}")
        self.workflows[workflow.name] = workflow

    def create(self, workflow: str, inputs: dict, *, owner: str, policy: Policy) -> dict:
        definition = self.workflows[workflow]
        if set(policy.allowed_tools) - self.tools.keys():
            raise ValueError("Policy references unknown tools")
        now = time.time()
        task = {"id": "h-" + uuid.uuid4().hex, "workflow": workflow,
                "workflow_version": definition.version, "owner": owner, "input": inputs,
                "policy": asdict(policy), "tool_versions": {n: self.tools[n].version for n in policy.allowed_tools},
                "status": "queued", "created": now, "updated": now, "calls": 0,
                "steps": [], "results": {}, "artifacts": [], "events": [],
                "result": None, "error": "", "control": ""}
        _event(task, "run.created", workflow=workflow)
        self.store.save(task)
        return copy.deepcopy(task)

    def submit(self, workflow: str, inputs: dict, *, owner: str, policy: Policy) -> dict:
        task = self.create(workflow, inputs, owner=owner, policy=policy)
        self.start(task["id"])
        return task

    def start(self, run_id: str) -> None:
        # Reserve before spawning so queued runs cannot spawn duplicate workers.
        with self.store.lock:
            if run_id in self._active:
                return
            task = self.store.get(run_id)
            if not task:
                raise KeyError(run_id)
            if task["status"] != "queued":
                raise ValueError("Only queued runs can start; resume paused/interrupted/failed runs")
            self._active.add(run_id)
            thread = threading.Thread(target=self._background, args=(run_id,), daemon=True)
            self._threads[run_id] = thread
            thread.start()

    def _background(self, run_id: str) -> None:
        try:
            with self._slots:
                self._execute(run_id)
        finally:
            with self.store.lock:
                self._active.discard(run_id)
                self._threads.pop(run_id, None)

    def run(self, run_id: str) -> dict:
        """Synchronous execution for CLI, evaluation and tests."""
        with self.store.lock:
            if run_id in self._active:
                raise ValueError("Run already active")
            task = self.store.get(run_id)
            if not task or task["status"] != "queued":
                raise ValueError("Run must be queued")
            self._active.add(run_id)
        try:
            with self._slots:
                self._execute(run_id)
            return self.store.get(run_id)
        finally:
            with self.store.lock:
                self._active.discard(run_id)

    def control(self, run_id: str, command: str) -> dict:
        if command not in ("pause", "cancel"):
            raise ValueError("Unknown control")
        with self.store.lock:
            task = self.store.get(run_id)
            if not task:
                raise KeyError(run_id)
            if task["status"] in ("done", "cancelled"):
                raise ValueError("Run is terminal")
            task["control"] = command
            _event(task, "run.control", command=command)
            if run_id not in self._active:
                task["status"] = "paused" if command == "pause" else "cancelled"
            self.store.save(task)
            return task

    def resume(self, run_id: str, *, background: bool = True) -> dict:
        with self.store.lock:
            task = self.store.get(run_id)
            if not task:
                raise KeyError(run_id)
            if run_id in self._active or task["status"] not in ("paused", "interrupted", "failed"):
                raise ValueError("Run cannot be resumed in its current state")
            task.update(status="queued", control="", error="")
            _event(task, "run.resumed")
            self.store.save(task)
        if background:
            self.start(run_id)
            return self.store.get(run_id)
        return self.run(run_id)

    def recover(self) -> int:
        """Call once at process startup, before any workers are started."""
        count = 0
        with self.store.lock:
            if self._active:
                raise ValueError("Cannot recover while workers are active")
            for task in self.store.all():
                if task["status"] in ("running", "queued"):
                    task["status"] = "interrupted"
                    _event(task, "run.interrupted", reason="process_restart")
                    self.store.save(task)
                    count += 1
        return count

    def _stop(self, task: dict, status: str, error: str = "") -> None:
        task.update(status=status, error=error)
        _event(task, "run." + status, error=error)
        self.store.save(task)

    def _boundary(self, task: dict) -> bool:
        if task["control"]:
            self._stop(task, "paused" if task["control"] == "pause" else "cancelled")
            return True
        if time.time() - task["created"] >= task["policy"]["max_seconds"]:
            self._stop(task, "budget_exceeded", "Wall-clock deadline exceeded")
            return True
        return False

    def _execute(self, run_id: str) -> None:
        try:
            self._loop(run_id)
        except Exception as exc:
            with self.store.lock:
                task = self.store.get(run_id)
                # If a side effect was in flight, its outcome is ambiguous.
                pending = next((s for s in task["steps"] if s["status"] == "running"), None)
                unsafe = pending and not pending["replay_safe"]
                self._stop(task, "needs_review" if unsafe else "failed", str(exc)[:500])

    def _loop(self, run_id: str) -> None:
        with self.store.lock:
            task = self.store.get(run_id)
            if self._boundary(task):
                return
            workflow = self.workflows[task["workflow"]]
            if workflow.version != task["workflow_version"]:
                raise ValueError("Workflow version changed; cannot resume")
            for name, version in task["tool_versions"].items():
                if self.tools[name].version != version:
                    raise ValueError(f"Tool version changed: {name}")
            task["status"] = "running"
            _event(task, "run.started")
            self.store.save(task)

        while True:
            with self.store.lock:
                task = self.store.get(run_id)
                if self._boundary(task):
                    return
                pending = next((s for s in task["steps"] if s["status"] != "done"), None)
                snapshot = copy.deepcopy(task)
            # Planners may call a model: never hold the store lock during I/O.
            decision = None if pending else workflow.next(snapshot)
            with self.store.lock:
                task = self.store.get(run_id)
                if self._boundary(task):
                    return
                if isinstance(decision, Finish):
                    if not isinstance(decision.result, dict):
                        raise ValueError("Final result must be a JSON object")
                    task["result"] = decision.result
                    self._stop(task, "done")
                    return
                if pending:
                    step = task["steps"][-1]
                    if not step["replay_safe"]:
                        self._stop(task, "needs_review", "Uncommitted side effect; reconcile before a new run")
                        return
                else:
                    if not isinstance(decision, Action):
                        raise ValueError("Planner must return Action or Finish")
                    if not isinstance(decision.key, str) or not decision.key:
                        raise ValueError("Step key must be a nonempty string")
                    if len(task["steps"]) >= task["policy"]["max_steps"]:
                        self._stop(task, "budget_exceeded", "Step budget exceeded")
                        return
                    if decision.tool not in task["policy"]["allowed_tools"]:
                        raise PermissionError(f"Tool denied: {decision.tool}")
                    if any(s["key"] == decision.key for s in task["steps"]):
                        raise ValueError(f"Duplicate step key: {decision.key}")
                    tool = self.tools[decision.tool]
                    arguments = tool.arguments(decision.arguments)
                    step = {"key": decision.key, "tool": tool.name, "arguments": arguments,
                            "version": tool.version, "replay_safe": tool.replay_safe,
                            "status": "pending", "attempts": 0,
                            "continue_on_error": decision.continue_on_error}
                    task["steps"].append(step)
                    _event(task, "step.planned", step=step["key"], tool=tool.name)
                tool = self.tools[step["tool"]]
                if task["calls"] >= task["policy"]["max_calls"] or step["attempts"] >= task["policy"]["max_attempts"]:
                    self._stop(task, "budget_exceeded", "Tool call/attempt budget exceeded")
                    return
                step["attempts"] += 1
                step["status"] = "running"
                task["calls"] += 1
                _event(task, "tool.started", step=step["key"], attempt=step["attempts"])
                self.store.save(task)
                context = RunContext(self, run_id, step["key"], task["owner"])
            try:
                output = tool.handler(context, copy.deepcopy(step["arguments"]))
                if not isinstance(output, dict):
                    raise ValueError("Tool output must be a JSON object")
                # Validate before commit, including nested values and NaN.
                json.dumps(output, allow_nan=False)
            except Exception as exc:
                with self.store.lock:
                    task = self.store.get(run_id)
                    step = task["steps"][-1]
                    step["status"] = "failed"
                    step["error"] = str(exc)[:500]
                    _event(task, "tool.failed", step=step["key"], error=step["error"])
                    self.store.save(task)
                    if not tool.replay_safe:
                        self._stop(task, "needs_review", step["error"])
                        return
                    exhausted = step["attempts"] >= task["policy"]["max_attempts"]
                    if exhausted and not step.get("continue_on_error"):
                        self._stop(task, "failed", step["error"])
                        return
                    if not exhausted:
                        continue
                    output = {"ok": False, "error": step["error"]}
            with self.store.lock:
                task = self.store.get(run_id)
                step = task["steps"][-1]
                step.update(status="done", error="")
                task["results"][step["key"]] = output
                artifact = {"id": f"{run_id}:{len(task['artifacts']) + 1}",
                            "step": step["key"], "tool": tool.name, "version": tool.version,
                            "media_type": "application/json", "content": output}
                task["artifacts"].append(artifact)
                _event(task, "tool.completed", step=step["key"], artifact_id=artifact["id"])
                self.store.save(task)
