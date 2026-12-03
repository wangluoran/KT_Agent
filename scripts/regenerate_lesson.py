"""Regenerate a failed lesson with the current connection and durable harness.

Uses the failed run's input/owner, without loading the KT model or changing its
checkpoints. Creates a fresh run so previous failed attempts remain auditable.
"""
from __future__ import annotations

import argparse
import json
import sys
import threading
from pathlib import Path
from types import SimpleNamespace

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from kt.core.config import ConfigStore, LLMClient
from kt.harness import Harness, Policy, RunStore
from kt.lesson_gen import LessonGenerator
from kt.runtime import GenerationRuntime, RUNTIME_DIR, HISTORY_DIR
from kt.workflows.lesson import register_lesson, LESSON_TOOLS


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("run_id")
    args = parser.parse_args()
    harness = Harness(RunStore(RUNTIME_DIR / "runs"))
    previous = harness.store.get(args.run_id)
    if not previous or previous["workflow"] != "lesson.generate" or previous["status"] != "failed":
        raise ValueError("Expected a failed lesson run")
    store = ConfigStore()
    agent = SimpleNamespace(_client=lambda: LLMClient(store.data))
    runtime = GenerationRuntime.__new__(GenerationRuntime)
    runtime.agent = agent
    runtime.generator = LessonGenerator(agent)
    runtime.review_mode = "llm"
    runtime._lock = threading.RLock()
    HISTORY_DIR.mkdir(parents=True, exist_ok=True)
    register_lesson(harness, runtime)
    for name, tool in list(harness.tools.items()):
        from dataclasses import replace
        def handler(ctx, inputs, original=tool.handler, tool_name=name):
            print(json.dumps({"tool": tool_name, "step": ctx.step_key}, ensure_ascii=True), flush=True)
            return original(ctx, inputs)
        harness.tools[name] = replace(tool, handler=handler)
    task = harness.create("lesson.generate", previous["input"], owner=previous["owner"],
                          policy=Policy(LESSON_TOOLS, max_steps=120, max_calls=160, max_seconds=3600))
    print(json.dumps({"run_id": task["id"]}), flush=True)
    result = harness.run(task["id"])
    print(json.dumps({"status": result["status"], "result": result["result"], "error": result["error"]},
                     ensure_ascii=True), flush=True)
    if result["status"] != "done":
        sys.exit(1)


if __name__ == "__main__":
    main()
