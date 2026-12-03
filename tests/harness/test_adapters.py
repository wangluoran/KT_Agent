from __future__ import annotations

import json
from types import SimpleNamespace

from fastapi import FastAPI, HTTPException
from fastapi.testclient import TestClient

from kt.harness import Harness, RunStore
from kt.web.harness_api import build_harness_router


def lesson_runtime(tmp_path, monkeypatch, calls):
    import kt.runtime as module
    original_store = module.TaskStore
    monkeypatch.setattr(module, "TaskStore", lambda: original_store(tmp_path / "tasks"))
    monkeypatch.setattr(module, "RUNTIME_DIR", tmp_path / "runtime")
    monkeypatch.setattr(module, "GENERATED_DIR", tmp_path / "generated")
    monkeypatch.setattr(module, "HISTORY_DIR", tmp_path / "generated" / "history")

    class Generator:
        def cached(self, slug):
            path = tmp_path / "generated" / f"{slug}.json"
            return json.loads(path.read_text("utf-8")) if path.exists() else None

        def plan(self, **args):
            calls.append("plan")
            return {"title": "二力平衡", "summary": "判断两个力的平衡条件",
                    "pages": [{"title": f"页面{i}"} for i in range(3)]}

        def draft_page(self, **args):
            calls.append(f"page:{args['index']}")
            return {"title": args["page"]["title"], "blocks": [
                {"type": "paragraph", "text": "物体受到的两个力要大小相等方向相反。"}]}

    return module.GenerationRuntime(SimpleNamespace(), Generator(), review_mode="rules")


def legacy_task(runtime):
    from kt.lesson_gen import slug_for
    task = {"id": "rt-test", "concept": "二力平衡", "module": "力学", "level": 1,
            "force": False, "actor": "alice", "status": "queued", "trace": [], "step": 0,
            "lesson_id": slug_for("力学", "二力平衡", 1, owner='alice'), "accepted": False}
    runtime.tasks.save(task)
    return task


def test_existing_lesson_path_runs_through_harness_and_reuses_cache(tmp_path, monkeypatch):
    calls = []
    runtime = lesson_runtime(tmp_path, monkeypatch, calls)
    task = legacy_task(runtime)
    runtime._run(task["id"])
    task = runtime.get(task["id"])
    assert task["status"] == "done", task.get("error")
    run = runtime.harness.store.get(task["harness_id"])
    assert [s["tool"] for s in run["steps"]] == [
        "lesson.cache", "lesson.plan", "lesson.page", "lesson.page", "lesson.page",
        "lesson.assemble", "lesson.evaluate", "lesson.publish"]
    assert task["revision"] == 1
    assert calls == ["plan", "page:0", "page:1", "page:2"]
    task2 = legacy_task(runtime)
    runtime._run(task2["id"])
    cached = runtime.harness.store.get(runtime.get(task2["id"])["harness_id"])
    assert cached["result"]["cached"]
    assert len(cached["steps"]) == 1
    assert len(calls) == 4


def test_review_timeout_still_exposes_lesson_and_preserves_unreviewed_cache(tmp_path, monkeypatch):
    calls = []
    runtime = lesson_runtime(tmp_path, monkeypatch, calls)
    runtime.review_mode = "llm"
    runtime._llm_review = lambda lesson: ([], "模型响应超时")
    task = legacy_task(runtime)
    runtime._run(task["id"])
    task = runtime.get(task["id"])
    assert task["status"] == "needs_review", task.get("error")
    assert task["review_error"] == "模型响应超时"
    saved = runtime.generator.cached(task["lesson_id"])
    assert saved["lesson"]["pages"]
    assert saved["lesson"]["review"]["status"] == "unreviewed"
    assert saved["review"]["error"] == "模型响应超时"
    run = runtime.harness.store.get(task["harness_id"])
    assert [s["key"] for s in run["steps"]][-3:] == ["check:0", "check-retry:0", "publish"]
    cached_task = legacy_task(runtime)
    runtime._run(cached_task["id"])
    cached = runtime.get(cached_task["id"])
    assert cached["status"] == "needs_review"
    assert cached["review_error"] == "模型响应超时"
    assert cached["revision"] == task["revision"]
    assert calls == ["plan", "page:0", "page:1", "page:2"]


def test_review_disabled_publishes_without_any_reviewer_calls(tmp_path, monkeypatch):
    calls=[]
    runtime=lesson_runtime(tmp_path,monkeypatch,calls)
    runtime.review_mode='off'
    def forbidden(*args,**kwargs):
        raise AssertionError('Reviewer must not be called')
    runtime._llm_review=forbidden
    task=legacy_task(runtime)
    runtime._run(task['id'])
    result=runtime.get(task['id'])
    assert result['status']=='done', result.get('error')
    saved=runtime.generator.cached(result['lesson_id'])
    assert saved['review']['status']=='skipped'
    assert not saved['review']['error']
    run=runtime.harness.store.get(result['harness_id'])
    assert not any(s['key'].startswith(('check-retry:','repair:')) for s in run['steps'])


def test_same_concept_generation_is_scoped_to_account_and_own_cache(tmp_path,monkeypatch):
    from kt.lesson_gen import slug_for
    calls=[]
    runtime=lesson_runtime(tmp_path,monkeypatch,calls)
    tasks=[]
    for owner in ('alice','bob'):
        task=legacy_task(runtime)
        task.update(id='rt-'+owner,actor=owner,
                    lesson_id=slug_for('力学','二力平衡',1,owner=owner))
        runtime.tasks.save(task)
        runtime._run(task['id'])
        result=runtime.get(task['id'])
        assert result['status']=='done',result.get('error')
        saved=runtime.generator.cached(result['lesson_id'])
        assert saved['owner']==owner
        assert saved['lesson']['owner']==owner
        tasks.append(result)
    assert tasks[0]['lesson_id']!=tasks[1]['lesson_id']
    assert calls.count('plan')==2
    task=legacy_task(runtime)
    task['id']='rt-alice-cached'
    runtime.tasks.save(task)
    runtime._run(task['id'])
    result=runtime.get(task['id'])
    assert result['lesson_id']==tasks[0]['lesson_id']
    assert runtime.harness.store.get(result['harness_id'])['result']['cached']
    assert calls.count('plan')==2


def test_lesson_restart_reuses_completed_pages(tmp_path, monkeypatch):
    calls = []
    runtime = lesson_runtime(tmp_path, monkeypatch, calls)
    from dataclasses import replace
    page = runtime.harness.tools["lesson.page"]
    def pause_after_page(context, args):
        result = page.handler(context, args)
        if args["index"] == 0:
            context.harness.control(context.run_id, "pause")
        return result
    runtime.harness.tools[page.name] = replace(page, handler=pause_after_page)
    task = legacy_task(runtime)
    runtime._run(task["id"])
    projected = runtime.get(task["id"])
    assert projected["status"] == "paused"
    # A new engine/store instance simulates process restart.
    runtime2 = type(runtime)(SimpleNamespace(), runtime.generator, review_mode="rules")
    run = runtime2.harness.resume(projected["harness_id"], background=False)
    assert run["status"] == "done", run["error"]
    assert calls == ["plan", "page:0", "page:1", "page:2"]
    assert runtime2.get(task["id"])["revision"] == 1


def test_lesson_repair_is_evaluated_before_publish(tmp_path, monkeypatch):
    calls = []
    runtime = lesson_runtime(tmp_path, monkeypatch, calls)
    import kt.runtime as module
    def check(lesson):
        if lesson["pages"][0]["blocks"][0]["text"] == "fixed":
            return []
        return [{"severity": "error", "page_index": 0, "block_index": 0,
                 "reason": "repair this block"}]
    monkeypatch.setattr(module, "check_lesson", check)
    # Re-register so the evaluator imports the test checker.
    from kt.workflows.lesson import register_lesson
    runtime.harness.tools.clear()
    runtime.harness.workflows.clear()
    register_lesson(runtime.harness, runtime)
    runtime._redo_block = lambda *args: {"type": "paragraph", "text": "fixed"}
    task = legacy_task(runtime)
    runtime._run(task["id"])
    projected = runtime.get(task["id"])
    run = runtime.harness.store.get(projected["harness_id"])
    keys = [s["key"] for s in run["steps"]]
    assert keys[-4:] == ["check:0", "repair:0:0:0", "check:1", "publish"]
    assert projected["status"] == "done"
    assert projected["issues"] == []


def test_harness_api_auth_owner_controls_and_artifacts(tmp_path, monkeypatch):
    h = Harness(RunStore(tmp_path))
    runtime = SimpleNamespace(harness=h, max_repair=1)
    agent = SimpleNamespace(bank=None, kb=None, _client=lambda: None)
    calc = SimpleNamespace(evaluate=lambda expr: {"value": 2})
    def user(token):
        if token not in ("alice", "bob", "teacher"):
            raise HTTPException(401, "未登录")
        return {"username": token}
    app = FastAPI()
    app.include_router(build_harness_router(runtime, agent, calc, user,
                                           lambda u: u["username"] == "teacher"))
    client = TestClient(app)
    # Keep task queued to inspect lifecycle without calling a live model.
    monkeypatch.setattr(h, "submit", h.create)
    prefix = "/api/harness"
    assert client.get(prefix + "/workflows").status_code == 401
    assert client.post(prefix + "/runs", headers={"X-Token": "alice"}, json={}).status_code == 400
    response = client.post(prefix + "/runs", headers={"X-Token": "alice"}, json={"goal": "解释力"})
    assert response.status_code == 200
    run_id = response.json()["run"]["id"]
    path = prefix + "/runs/" + run_id
    assert client.get(path, headers={"X-Token": "bob"}).status_code == 404
    assert client.post(path + "/cancel", headers={"X-Token": "bob"}).status_code == 404
    assert client.get(path, headers={"X-Token": "teacher"}).status_code == 200
    assert client.get(prefix + "/runs", headers={"X-Token": "bob"}).json()["runs"] == []
    assert client.get(path + "/events?after=1", headers={"X-Token": "alice"}).json()["events"] == []
    assert client.get(path + "/artifacts", headers={"X-Token": "alice"}).json()["artifacts"] == []
    assert client.post(path + "/cancel", headers={"X-Token": "alice"}).json()["run"]["status"] == "cancelled"
    assert client.post(path + "/resume", headers={"X-Token": "alice"}).status_code == 409
