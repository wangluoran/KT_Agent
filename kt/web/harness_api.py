"""Authenticated owner-scoped execution API, independent of server globals."""
from __future__ import annotations

from typing import Literal

from fastapi import APIRouter, Header, HTTPException
from pydantic import BaseModel, ConfigDict, Field

from kt.harness import Policy, Tool
from kt.harness.agent import register_agent
from kt.lesson_gen import slug_for
from kt.workflows.lesson import LESSON_TOOLS
from kt.workflows.questions import QUESTION_TOOLS


class SearchInput(BaseModel):
    model_config = ConfigDict(extra="forbid")
    query: str = Field(min_length=1, max_length=500)
    k: int = Field(default=5, ge=1, le=10)


class CalculateInput(BaseModel):
    model_config = ConfigDict(extra="forbid")
    expr: str = Field(min_length=1, max_length=500)


class RunRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    workflow: Literal["agent.research", "lesson.generate"] = "agent.research"
    goal: str = Field(default="", max_length=4000)
    concept: str = Field(default="", max_length=200)
    module: str = Field(default="", max_length=100)
    level: int = Field(default=0, ge=0, le=4)
    force: bool = False


RESEARCH_TOOLS = ("content.questions", "content.knowledge", "math.calculate")


def build_harness_router(runtime, agent, calculator, user_from_token, is_teacher) -> APIRouter:
    harness = runtime.harness
    harness.register_tool(Tool("content.questions", "Search the shared physics question bank",
        lambda c, a: {"items": agent.bank.search(**a) if agent.bank else []}, SearchInput))
    harness.register_tool(Tool("content.knowledge", "Search shared teaching material",
        lambda c, a: {"items": agent.kb.search(**a) if agent.kb else []}, SearchInput))
    harness.register_tool(Tool("math.calculate", "Calculate a mathematical expression",
        lambda c, a: calculator.evaluate(a["expr"]), CalculateInput))
    register_agent(harness, agent._client, RESEARCH_TOOLS)
    router = APIRouter(prefix="/api/harness", tags=["harness"])

    def owned(run_id: str, token: str) -> dict:
        user = user_from_token(token)
        try:
            task = harness.store.get(run_id)
        except ValueError:
            task = None
        if not task or (task["owner"] != user["username"] and
                        (task.get('workflow')=='lesson.generate' or not is_teacher(user))):
            raise HTTPException(404, "任务不存在")
        return task

    @router.get("/workflows")
    def workflows(x_token: str = Header("")):
        user_from_token(x_token)
        return {"ok": True, "workflows": [
            {"name": w.name, "version": w.version,
             "tools": list({"agent.research": RESEARCH_TOOLS, "lesson.generate": LESSON_TOOLS,
                            "questions.generate": QUESTION_TOOLS}.get(w.name, ()))}
            for w in harness.workflows.values()],
            "tools": [t.descriptor() for t in harness.tools.values()]}

    @router.post("/runs")
    def create(req: RunRequest, x_token: str = Header("")):
        user = user_from_token(x_token)
        if req.workflow == "agent.research":
            if not req.goal.strip():
                raise HTTPException(400, "缺少任务目标")
            inputs = {"goal": req.goal.strip()}
            policy = Policy(RESEARCH_TOOLS + ("agent.decide", "agent.evaluate"),
                            max_steps=24, max_calls=32, max_seconds=900)
        else:
            if not req.concept.strip():
                raise HTTPException(400, "缺少知识点")
            concept, module = req.concept.strip(), req.module.strip()
            inputs = {"concept": concept, "module": module, "level": req.level, "force": req.force,
                      "lesson_id": slug_for(module, concept, req.level, owner=user['username']), "max_repair": runtime.max_repair}
            policy = Policy(LESSON_TOOLS, max_steps=120, max_calls=160, max_seconds=3600)
        task = harness.submit(req.workflow, inputs, owner=user["username"], policy=policy)
        return {"ok": True, "run": task}

    @router.get("/runs")
    def runs(limit: int = 30, x_token: str = Header("")):
        user = user_from_token(x_token)
        return {"ok": True, "runs": harness.store.list(owner=user["username"], limit=limit)}

    @router.get("/runs/{run_id}")
    def get(run_id: str, x_token: str = Header("")):
        return {"ok": True, "run": owned(run_id, x_token)}

    @router.get("/runs/{run_id}/events")
    def events(run_id: str, after: int = 0, x_token: str = Header("")):
        task = owned(run_id, x_token)
        return {"ok": True, "events": [e for e in task["events"] if e["seq"] > after]}

    @router.get("/runs/{run_id}/artifacts")
    def artifacts(run_id: str, x_token: str = Header("")):
        return {"ok": True, "artifacts": owned(run_id, x_token)["artifacts"]}

    @router.post("/runs/{run_id}/{command}")
    def control(run_id: str, command: Literal["pause", "cancel", "resume"], x_token: str = Header("")):
        owned(run_id, x_token)
        try:
            task = harness.resume(run_id) if command == "resume" else harness.control(run_id, command)
        except ValueError as exc:
            raise HTTPException(409, str(exc)) from exc
        return {"ok": True, "run": task}

    return router
