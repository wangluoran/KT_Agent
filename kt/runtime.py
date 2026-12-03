"""课件领域适配器与兼容 API；执行由 kt.harness 管理。

与旧的一次性生成的区别：
- 任务化：每次生成都有 id、状态、步骤轨迹，前端可轮询；
- 观察：规则检查 + （可选）LLM 教研评审，问题定位到 page/block；
- 定向重做：只把出问题的 block 回给模型重写，不整课重来；
- 版本：重做不覆盖历史，保留快照与 revision。

任务落盘：data/runtime/tasks/<task_id>.json
执行检查点：data/runtime/runs/<harness_id>.json
课节落盘：data/content/generated/<slug>.json（version 2 起带 review/revision）
历史快照：data/content/generated/history/<slug>-r<revision>.json
"""
from __future__ import annotations

import copy
import json
import os
import threading
import time
import uuid
from kt.storage import StatePath as Path
from kt.storage import StorageUnavailable
from typing import Optional

from kt.lesson_gen import (
    GENERATED_DIR,
    LEVEL_GUIDE,
    _extract_json,
    _SYS_PROMPT,
    clean_block,
    slug_for,
)
from kt.paths import DATA
from kt.harness import Harness, Policy, RunStore

RUNTIME_DIR = DATA / "runtime"
TASK_DIR = RUNTIME_DIR / "tasks"
HISTORY_DIR = GENERATED_DIR / "history"

MAX_TRACE = 60
MAX_ISSUES = 40
REVIEW_MODE = (os.environ.get("KT_REVIEW") or "llm").strip().lower()
MAX_REPAIR = int(os.environ.get("KT_MAX_REPAIR") or 2)


def _now() -> int:
    return int(time.time())


def _read_json(p: Path) -> Optional[dict]:
    try:
        return json.loads(p.read_text("utf-8"))
    except StorageUnavailable:
        raise
    except Exception:  # noqa: BLE001
        return None


def _write_json(p: Path, data: dict) -> None:
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps(data, ensure_ascii=False, indent=1), "utf-8")


def _safe_id(s: str) -> str:
    return "".join(ch for ch in str(s or "") if ch.isalnum() or ch in "._-") or "lesson"


# ── 任务存储 ──
class TaskStore:
    def __init__(self, root: Path = TASK_DIR):
        self.root = root
        self.root.mkdir(parents=True, exist_ok=True)

    def _path(self, tid: str) -> Path:
        return self.root / f"{_safe_id(tid)}.json"

    def save(self, task: dict) -> dict:
        task["updated"] = _now()
        _write_json(self._path(task["id"]), task)
        return task

    def get(self, tid: str) -> Optional[dict]:
        return _read_json(self._path(tid))

    def list(self, limit: int = 30) -> list[dict]:
        out = []
        for f in self.root.glob("*.json"):
            d = _read_json(f)
            if d:
                out.append(d)
        out.sort(key=lambda x: x.get("updated", 0), reverse=True)
        return out[:max(1, limit)]

    def latest_for(self, lesson_id: str, statuses: tuple[str, ...] | None = None) -> Optional[dict]:
        """同一 lesson_id 的最近任务，用于避免切换页面后重复创建生成任务。"""
        for d in self.list(1000):
            if d.get("lesson_id") != lesson_id:
                continue
            if statuses and d.get("status") not in statuses:
                continue
            return d
        return None

    def interrupt_stale(self) -> int:
        """进程重启后，把未完成的任务标成 interrupted，避免前端永远转圈。"""
        n = 0
        for d in self.list(1000):
            if d.get("status") in ("queued", "running"):
                d["status"] = "interrupted"
                d["phase"] = "interrupted"
                d["error"] = "服务重启，任务已中断，可重新生成"
                d.setdefault("trace", []).append({
                    "at": _now(), "phase": "interrupted", "message": "服务重启，任务中断"})
                self.save(d)
                n += 1
        return n


# ── 规则观察 ──
def _find_force(forces: list[dict], keys: tuple[str, ...]) -> Optional[dict]:
    for f in forces:
        label = str(f.get("label") or "")
        if any(k in label for k in keys):
            return f
    return None


def _force_diagram_issues(b: dict) -> list[tuple[str, str, str]]:
    """受力图专项：水面场景的状态与箭头长度是否自洽。"""
    out: list[tuple[str, str, str]] = []
    forces = b.get("forces") or []
    state = b.get("object_state") or "none"
    surface = b.get("surface") or "none"
    if surface == "water" and state == "none":
        out.append(("warn", "water_state_missing", "水面场景没有标 object_state（漂浮/悬浮/沉底）"))
    if not forces:
        out.append(("error", "no_forces", "受力图没有力"))
        return out
    fb = _find_force(forces, ("F浮", "浮力"))
    fg = _find_force(forces, ("G", "重力"))
    if fb and fg:
        lf = float(fb.get("len") or 1)
        lg = float(fg.get("len") or 1)
        if state == "bottom" and abs(lf - lg) < 0.1:
            out.append(("warn", "bottom_len_equal",
                        "沉底时浮力箭头与重力等长，应体现 F浮 < G（如 F浮 len=0.7、G len=1.3）"))
        if state in ("partial", "submerged") and abs(lf - lg) > 0.25:
            out.append(("warn", "float_len_diff",
                        "漂浮/悬浮时浮力应等于重力，两支箭头长度不应明显不同"))
    return out


def check_block(b: dict, pi: int, bi: int, page: Optional[dict] = None) -> list[dict]:
    """确定性规则观察：返回问题列表（0 基 page/block 下标）。"""
    issues: list[dict] = []
    t = str(b.get("type") or "")
    page = page or {}

    def add(sev: str, code: str, reason: str, suggestion: str = "") -> None:
        issues.append({
            "page_index": pi, "block_index": bi, "page_id": str(page.get("id") or ""),
            "block_type": t, "severity": sev, "code": code,
            "reason": reason, "suggestion": suggestion,
        })

    if t == "paragraph":
        if len(str(b.get("text") or "").strip()) < 10:
            add("warn", "short_paragraph", "段落过短，可能没有讲清内容")
    elif t == "callout":
        if len(str(b.get("text") or "").strip()) < 6:
            add("warn", "short_callout", "提示框内容过短")
    elif t == "bullets":
        if len(b.get("items") or []) < 2:
            add("warn", "few_bullets", "要点少于 2 条")
    elif t == "steps":
        if len(b.get("items") or []) < 2:
            add("warn", "few_steps", "步骤少于 2 步")
        for s in b.get("items") or []:
            if not str((s or {}).get("text") or "").strip():
                add("error", "empty_step", "存在没有说明文字的步骤")
    elif t == "compare":
        left, right = b.get("left") or {}, b.get("right") or {}
        if not (left.get("lines") or []) or not (right.get("lines") or []):
            add("warn", "compare_empty", "对比两侧内容不完整")
    elif t == "question":
        opts = b.get("options") or []
        if len(opts) != 4:
            add("error", "option_count", f"选项应为 4 个，实际 {len(opts)} 个")
        texts = [str((o or ["", ""])[1]).strip() for o in opts]
        if len(set(texts)) != len(texts):
            add("error", "duplicate_option", "选项内容重复")
        letters = [str((o or ["", ""])[0]).upper() for o in opts]
        ans = str(b.get("answer") or "").upper()
        if ans not in letters:
            add("error", "answer_invalid", f"答案 {ans or '空'} 不在选项 {letters} 中")
        if len(str(b.get("stem") or "").strip()) < 8:
            add("warn", "short_stem", "题干过短")
        if not str(b.get("explain_ok") or "").strip():
            add("warn", "no_explain_ok", "缺少答对解析")
        if not str(b.get("explain_bad") or "").strip():
            add("warn", "no_explain_bad", "缺少答错解析")
    elif t == "diagram":
        for sev, code, reason in _force_diagram_issues(b):
            add(sev, code, reason)
    elif t == "activity":
        forces = b.get("forces") or []
        if len(forces) < 2:
            add("error", "activity_few_forces", "选力活动少于 2 个力")
        labels = [str(f.get("label") or "").strip() for f in forces]
        if len(set(labels)) != len(labels):
            add("error", "activity_dup_label", "选力活动里存在重复的力")
        correct = [f for f in forces if f.get("correct")]
        if not correct:
            add("error", "activity_no_correct", "选力活动没有正确选项")
        elif len(correct) == len(forces):
            add("error", "activity_all_correct", "选力活动没有错误选项，学生无法判断")
    elif t == "illustration":
        shapes = b.get("shapes") or []
        if len(shapes) < 2:
            add("warn", "few_shapes", "示意图图元少于 2 个")
        if not any(str(s.get("label") or "").strip() for s in shapes):
            add("warn", "no_shape_label", "示意图没有任何标注，学生难以理解")
    elif t == "simulation":
        if not str(b.get("sim_id") or "").strip() or not str(b.get("src") or "").startswith("/phet/"):
            add("error", "simulation_missing", "PhET 仿真未通过本地白名单解析")
    elif t not in ("scene", "figure", ""):
        add("warn", "unknown_block", f"未知 block 类型：{t}")

    return issues


_MOTION_KEYS = ("参照物", "机械运动", "运动状态", "运动的描述", "速度", "路程与时间", "路程")
_NONFORCE_KEYS = ("声", "光", "热", "温度", "物态", "电", "磁")


def _figure_topic_issues(lesson: dict, page: dict, b: dict, pi: int, bi: int) -> list[dict]:
    """图与知识点是否匹配：受力图只能用于受力分析，不能用于运动学/声光热电。"""
    if b.get("type") not in ("diagram", "activity"):
        return []
    topic = f"{lesson.get('concept', '')} {lesson.get('title', '')} {page.get('title', '')}"
    out: list[dict] = []

    def add(sev: str, code: str, reason: str, suggestion: str) -> None:
        out.append({"page_index": pi, "block_index": bi, "page_id": str(page.get("id") or ""),
                    "block_type": str(b.get("type")), "severity": sev, "code": code,
                    "reason": reason, "suggestion": suggestion})

    if any(k in topic for k in _MOTION_KEYS):
        add("error", "figure_mismatch",
            "这页讲的是运动/参照物，不是受力分析，却出现了受力图或选力活动",
            "改用 illustration 画运动情境（物体、参照物、运动方向、小车/地面），或用 compare 对比不同参照物")
    elif any(k in topic for k in _NONFORCE_KEYS):
        add("error", "figure_mismatch",
            "非力学内容出现了受力图或选力活动",
            "改用 illustration 画与主题一致的示意图")
    cap = str(b.get("caption") or "") + str(b.get("title") or "")
    obj = str(b.get("object") or "")
    for h in ("小车", "汽车", "乘客", "人"):
        if h in cap and h not in obj:
            add("warn", "figure_caption_mismatch",
                f"图注提到了“{h}”，但受力图只画了“{obj or '物体'}”，图文不一致",
                "删掉图注里没有画出的物体，或改用 illustration 把它们画出来")
            break
    return out


def check_lesson(lesson: dict) -> list[dict]:
    issues: list[dict] = []
    pages = lesson.get("pages") or []
    if len(pages) < 3:
        issues.append({"page_index": -1, "block_index": -1, "page_id": "", "block_type": "lesson",
                       "severity": "warn", "code": "few_pages",
                       "reason": f"课节只有 {len(pages)} 页，内容可能不够完整", "suggestion": ""})
    if not str(lesson.get("title") or "").strip():
        issues.append({"page_index": -1, "block_index": -1, "page_id": "", "block_type": "lesson",
                       "severity": "warn", "code": "no_title", "reason": "课节没有标题", "suggestion": ""})
    if not str(lesson.get("summary") or "").strip():
        issues.append({"page_index": -1, "block_index": -1, "page_id": "", "block_type": "lesson",
                       "severity": "warn", "code": "no_summary", "reason": "课节没有摘要", "suggestion": ""})

    seen_stems: dict[str, tuple[int, int]] = {}
    for pi, page in enumerate(pages):
        if not isinstance(page, dict):
            continue
        if not str(page.get("title") or "").strip():
            issues.append({"page_index": pi, "block_index": -1, "page_id": str(page.get("id") or ""),
                           "block_type": "page", "severity": "warn", "code": "no_page_title",
                           "reason": "页面没有标题", "suggestion": ""})
        blocks = page.get("blocks") or []
        if not blocks:
            issues.append({"page_index": pi, "block_index": -1, "page_id": str(page.get("id") or ""),
                           "block_type": "page", "severity": "error", "code": "empty_page",
                           "reason": "页面没有任何内容", "suggestion": ""})
        for bi, b in enumerate(blocks):
            if not isinstance(b, dict):
                continue
            issues.extend(check_block(b, pi, bi, page))
            issues.extend(_figure_topic_issues(lesson, page, b, pi, bi))
            if b.get("type") == "question":
                stem = str(b.get("stem") or "").strip()
                if stem:
                    if stem in seen_stems:
                        issues.append({"page_index": pi, "block_index": bi,
                                       "page_id": str(page.get("id") or ""), "block_type": "question",
                                       "severity": "warn", "code": "duplicate_stem",
                                       "reason": "题干与前面某道题重复", "suggestion": ""})
                    else:
                        seen_stems[stem] = (pi, bi)
    return issues[:MAX_ISSUES]


# ── 评审/重做用的压缩视图 ──
def _compact_lesson(lesson: dict) -> dict:
    pages = []
    for p in lesson.get("pages") or []:
        blocks = []
        for b in p.get("blocks") or []:
            t = b.get("type")
            if t in ("paragraph", "callout"):
                blocks.append({"type": t, "text": str(b.get("text") or "")[:400]})
            elif t == "bullets":
                blocks.append({"type": t, "items": b.get("items")})
            elif t == "steps":
                blocks.append({"type": t, "items": b.get("items")})
            elif t == "compare":
                blocks.append({"type": t, "left": b.get("left"), "right": b.get("right")})
            elif t == "question":
                blocks.append({"type": t, "stem": b.get("stem"),
                               "options": [o[1] for o in (b.get("options") or []) if len(o) > 1],
                               "answer": b.get("answer"),
                               "explain_ok": b.get("explain_ok"),
                               "explain_bad": b.get("explain_bad")})
            elif t == "diagram":
                blocks.append({"type": t, "caption": b.get("caption"), "object": b.get("object"),
                               "surface": b.get("surface"), "object_state": b.get("object_state"),
                               "forces": b.get("forces")})
            elif t == "activity":
                blocks.append({"type": t, "title": b.get("title"), "object": b.get("object"),
                               "surface": b.get("surface"), "object_state": b.get("object_state"),
                               "forces": [{"label": f.get("label"), "dir": f.get("dir"),
                                           "correct": f.get("correct")} for f in (b.get("forces") or [])]})
            elif t == "illustration":
                blocks.append({"type": t, "title": b.get("title"), "caption": b.get("caption"),
                               "shapes": copy.deepcopy(b.get("shapes") or [])})
            elif t == "simulation":
                blocks.append({k: b.get(k) for k in
                               ("type", "sim_id", "title", "task", "src", "credit")})
            elif t == "figure":
                blocks.append({"type": t, "caption": b.get("caption"),
                               "engine": b.get("engine"), "scene_id": b.get("scene_id"),
                               "skill": b.get("skill"), "spec": b.get("spec"),
                               "overrides": b.get("overrides"), "svg": b.get("svg") or ""})
            else:
                blocks.append({"type": t})
        pages.append({"page": len(pages) + 1, "title": p.get("title"), "blocks": blocks})
    return {"title": lesson.get("title"), "summary": lesson.get("summary"), "pages": pages}


_REVIEW_SYS = """你是初中物理教研员，负责检查 AI 生成的课件是否可发布。
逐页逐块检查：
1. 物理正确性（概念、受力方向、公式、单位）；
2. 图文一致（文字结论与受力图/示意图是否一致，力的相对大小是否合理）；
3. 题目质量（答案是否唯一且正确、解析是否与答案一致、干扰项是否合理）；
4. 难度与学段（人教版初中物理，是否符合给定难度层）；
5. 表述是否清晰、有无误导。
figure 块包含实际 SVG 源码与参数，请核对其中的线段、文字、箭头和图注，不能把有 SVG 的块当成空占位。
illustration 的 shapes 含实际坐标，请据此核对方向、角度及图文关系。此处是结构和源码检查，不是浏览器截图验收。
simulation 是本地可运行的 PhET 完整交互实验，不是空图；核对其主题与操作任务，不要把没有 SVG 源码判为缺图。
只输出 JSON：{"issues":[{"page":1,"block":2,"severity":"error|warn","code":"wrong_physics|figure|question|clarity|difficulty","reason":"具体问题","suggestion":"怎么改"}]}
page/block 用从 1 开始的序号；没有问题时输出 {"issues":[]}；不要输出别的内容。"""

_REDO_SYS = """你是初中物理课件编辑，只重写一个 block。
要求：
- 优先保持原来的 block type 和字段结构；如果原类型不适合这页（例如运动学页面被画成了受力图），可以改成更合适的 illustration / compare / paragraph；
- 只针对给出的问题修改，其余内容尽量保留；
- 物理严谨、中文口语化、符合给定难度层；
- 只输出 JSON：{"block":{...}}，不要解释、不要 Markdown。"""


class GenerationRuntime:
    def __init__(self, agent, generator, review_mode: str | None = None,
                 max_repair: int | None = None):
        self.agent = agent
        self.generator = generator
        self.review_mode = (review_mode or "off").lower()
        self.max_repair = max(0, int(MAX_REPAIR if max_repair is None else max_repair))
        self.tasks = TaskStore()
        self.tasks.interrupt_stale()
        self._lock = threading.RLock()
        self._sem = threading.BoundedSemaphore(2)
        HISTORY_DIR.mkdir(parents=True, exist_ok=True)
        self.harness = Harness(RunStore(RUNTIME_DIR / "runs"))
        from kt.workflows.lesson import register_lesson
        register_lesson(self.harness, self)
        self.harness.recover()

    # ── 对外：启动 / 查询 / 接受 ──
    def start_lesson(self, concept: str, module: str = "", level: int = 0,
                     force: bool = False, actor: str = "") -> dict:
        concept = (concept or "").strip()
        if not concept:
            raise ValueError("缺少知识点")
        module = (module or "").strip()
        level = int(level or 0)
        lesson_id = slug_for(module, concept, level, owner=actor)
        if not force:
            existing = next((visible for old in self.tasks.list(1000)
                             if old.get("lesson_id") == lesson_id
                             and old.get('actor','') == actor
                             and (visible := self.get(old["id"]))["status"] in ("queued", "running", "paused")), None)
            if existing:
                return existing
        tid = "rt-" + uuid.uuid4().hex[:10]
        task = {
            "id": tid, "type": "lesson", "concept": concept, "module": module, "level": level,
            "force": bool(force), "actor": actor, "status": "queued", "phase": "queued",
            "step": 0, "lesson_id": lesson_id, "revision": 0,
            "issues": [], "trace": [], "error": "", "accepted": False,
            "created": _now(), "updated": _now(),
        }
        self._trace(task, "queued", "任务已创建，等待执行")
        self.tasks.save(task)
        threading.Thread(target=self._run, args=(tid,), daemon=True).start()
        return task

    def get(self, tid: str) -> Optional[dict]:
        task = self.tasks.get(tid)
        if task and task.get("harness_id"):
            run = self.harness.store.get(task["harness_id"])
            if run:
                phases = {"lesson.cache": "checking", "lesson.plan": "planning",
                          "lesson.page": "generating", "lesson.assemble": "generating",
                          "lesson.evaluate": "checking", "lesson.repair": "repairing",
                          "lesson.publish": "publishing"}
                labels = {"lesson.cache": "检查已生成课节", "lesson.plan": "规划课节大纲",
                          "lesson.page": "生成页面", "lesson.assemble": "组装课节",
                          "lesson.evaluate": "检查与评审", "lesson.repair": "修复问题块",
                          "lesson.publish": "发布课节"}
                step_tools = {s["key"]: s["tool"] for s in run["steps"]}
                event_phases = {"step.planned": "plan", "tool.started": "act", "tool.progress": "act",
                                "tool.completed": "observe", "tool.failed": "observe"}
                task["status"] = run["status"]
                task["phase"] = (phases.get(run["steps"][-1]["tool"], "generating")
                                 if run["steps"] and run["status"] == "running"
                                 else run["status"])
                task["step"] = len(run["steps"])
                task["error"] = run["error"]
                task["updated"] = run["updated"]
                task["trace"] = [{"at": e["at"], "phase": event_phases.get(e["kind"], run["status"]),
                                  "message": e.get("message") or e.get("error")
                                  or labels.get(e.get("tool") or step_tools.get(e.get("step")), "任务状态已更新")}
                                 for e in run["events"][-MAX_TRACE:]]
                reports = [v for k, v in run["results"].items() if k.startswith("check:")]
                if reports:
                    task["issues"] = reports[-1]["issues"]
                if run["status"] == "needs_review" and not run["result"]:
                    task.update(status="failed", phase="failed",
                                error="发布结果未确认，请核对执行记录后再处理：" + run["error"])
                if run["result"]:
                    task.update(run["result"])
                    if task.get("accepted"):
                        task.update(status="done", phase="accepted")
        return task

    def latest(self, limit: int = 20) -> list[dict]:
        return [self.get(task["id"]) for task in self.tasks.list(limit)]

    def accept(self, tid: str) -> dict:
        t = self.tasks.get(tid)
        if not t:
            raise RuntimeError("任务不存在")
        t["accepted"] = True
        if t.get("status") == "needs_review":
            t["status"] = "done"
            t["phase"] = "accepted"
        self.tasks.save(t)
        self._mark_accepted(t.get("lesson_id"))
        return t

    # ── 对外：发布后单块重做 ──
    def redo_block_in_lesson(self, lesson_id: str, page_index: int, block_index: int,
                             instruction: str = "", actor: str = "") -> dict:
        p = GENERATED_DIR / f"{_safe_id(lesson_id)}.json"
        data = _read_json(p)
        if not data or not isinstance(data.get("lesson"), dict):
            raise RuntimeError("只能重做 AI 生成的课节")
        lesson = data["lesson"]
        pages = lesson.get("pages") or []
        if not (0 <= int(page_index) < len(pages)):
            raise RuntimeError("页码超出范围")
        page = pages[int(page_index)]
        blocks = page.get("blocks") or []
        if not (0 <= int(block_index) < len(blocks)):
            raise RuntimeError("block 超出范围")
        bi = int(block_index)
        old = blocks[bi]
        issues = check_block(old, int(page_index), bi, page)
        new = self._redo_block(lesson, page, bi, old, issues, instruction)
        page["blocks"][bi] = new
        recheck = (check_block(new, int(page_index), bi, page)
                   + _figure_topic_issues(lesson, page, new, int(page_index), bi))

        with self._lock:
            prev = _read_json(p) or data
            rev = int(prev.get("revision") or 0) + 1
            self._snapshot(lesson.get("id") or lesson_id, prev)
            review = dict(prev.get("review") or {})
            kept = [i for i in (review.get("issues") or [])
                    if not (i.get("page_index") == int(page_index) and i.get("block_index") == bi)]
            review["issues"] = (kept + recheck)[:MAX_ISSUES]
            review["status"] = "needs_review" if any(
                i.get("severity") == "error" for i in review["issues"]) else "ok"
            review["checked_at"] = _now()
            redos = list(review.get("redos") or [])
            redos.append({"page_index": int(page_index), "block_index": bi,
                          "type": new.get("type"), "actor": actor,
                          "instruction": instruction[:200], "at": _now()})
            review["redos"] = redos[-20:]
            lesson = copy.deepcopy(lesson)
            lesson["review"] = review
            lesson["revision"] = rev
            out = dict(prev)
            out.update({"version": 2, "revision": rev, "review": review, "lesson": lesson,
                        "generated_at": int(prev.get("generated_at") or _now())})
            _write_json(p, out)
        return lesson

    # ── 任务执行 ──
    def _run(self, tid: str) -> None:
        with self._sem:
            t = self.tasks.get(tid)
            if not t:
                return
            try:
                self._set_phase(t, "running", "planning")
                self._run_lesson(t)
            except StorageUnavailable:
                raise
            except Exception as e:  # noqa: BLE001
                t["status"] = "failed"
                t["phase"] = "failed"
                t["error"] = str(e)[:300]
                self._trace(t, "failed", f"生成失败：{t['error']}")
                self.tasks.save(t)

    def _run_lesson(self, t: dict) -> None:
        from kt.workflows.lesson import LESSON_TOOLS
        run_id = t.get("harness_id")
        if not run_id:
            run = self.harness.create(
                "lesson.generate",
                {k: t[k] for k in ("concept", "module", "level", "force", "lesson_id")} |
                {"max_repair": self.max_repair},
                owner=t.get("actor", ""),
                policy=Policy(LESSON_TOOLS, max_steps=120, max_calls=160, max_seconds=3600),
            )
            run_id = t["harness_id"] = run["id"]
            self.tasks.save(t)
        run = self.harness.run(run_id)
        result = run.get("result") or {}
        if run["status"] == "done":
            self._finish(t, result["lesson_id"], result["issues"], result["revision"],
                         result["status"], "复用缓存" if result.get("cached") else "已发布")
        else:
            t.update(status=run["status"], phase=run["status"], error=run["error"])
            self.tasks.save(t)

    def _finish(self, t: dict, lesson_id: str, issues: list[dict], rev: int,
                status: str, note: str) -> None:
        t["lesson_id"] = lesson_id
        t["issues"] = issues[:MAX_ISSUES]
        t["revision"] = int(rev)
        t["status"] = status
        t["phase"] = status
        t["error"] = "" if status == "done" else note
        self._trace(t, status, f"{note}（revision {rev}，问题 {len(issues)} 个）")
        self.tasks.save(t)

    # ── 发布与版本 ──
    def _publish(self, lesson: dict, issues: list[dict], redos: list[dict],
                 review_error: str = "") -> int:
        slug = _safe_id(lesson.get("id") or "")
        p = GENERATED_DIR / f"{slug}.json"
        with self._lock:
            prev = _read_json(p) or {}
            rev = int(prev.get("revision") or 0) + 1
            if prev:
                self._snapshot(slug, prev)
            review = {
                "status": ("skipped" if self.review_mode == "off" else "unreviewed" if review_error else
                           ("needs_review" if any(i.get("severity") == "error" for i in issues) else "ok")),
                "error": review_error,
                "issues": issues[:MAX_ISSUES],
                "checked_at": _now(),
                "mode": self.review_mode,
                "redos": redos[-20:],
            }
            lesson = copy.deepcopy(lesson)
            lesson["generated"] = True
            lesson["revision"] = rev
            lesson["review"] = review
            history = list(prev.get("history") or [])
            history.append({"revision": rev, "at": _now(),
                            "issues": len(issues), "redos": len(redos)})
            out = {
                "version": 2,
                "owner": lesson.get('owner',''),
                "concept": lesson.get("concept") or prev.get("concept") or "",
                "module": lesson.get("module") or prev.get("module") or "",
                "level": int(lesson.get("level") or prev.get("level") or 0),
                "generated_at": _now(),
                "revision": rev,
                "review": review,
                "history": history[-20:],
                "lesson": lesson,
            }
            _write_json(p, out)
            return rev

    def _snapshot(self, slug: str, prev: dict) -> None:
        rev = int(prev.get("revision") or 0)
        if rev <= 0:
            return
        path = HISTORY_DIR / f"{_safe_id(slug)}-r{rev}.json"
        if not path.exists():
            _write_json(path, prev)

    def _mark_accepted(self, lesson_id: Optional[str]) -> None:
        if not lesson_id:
            return
        p = GENERATED_DIR / f"{_safe_id(lesson_id)}.json"
        data = _read_json(p)
        if not data:
            return
        review = dict(data.get("review") or {})
        review["accepted"] = True
        review["accepted_at"] = _now()
        data["review"] = review
        if isinstance(data.get("lesson"), dict):
            data["lesson"]["review"] = review
        _write_json(p, data)

    # ── 单块重做 ──
    def _redo_block(self, lesson: dict, page: dict, bi: int, old: dict,
                    issues: list[dict], instruction: str = "") -> dict:
        client = self.agent._client() if hasattr(self.agent, "_client") else None
        if client is None:
            raise RuntimeError("未配置模型")
        others = [b for j, b in enumerate(page.get("blocks") or []) if j != bi]
        other_desc = "；".join(
            f"{b.get('type')}：{str(b.get('text') or b.get('title') or b.get('stem') or b.get('caption') or '')[:60]}"
            for b in others[:8])
        prob = [f"[{i.get('severity')}] {i.get('reason')}" for i in issues]
        if instruction.strip():
            prob.append("用户要求：" + instruction.strip()[:400])
        need_illu = ((any(i.get("code") == "figure_mismatch" for i in issues))
                     or any(k in instruction for k in ("示意", "参照物", "不要受力", "换成图", "图文")))
        hint = ("这页不适合受力图：请改用 illustration 画情境（shape 坐标 0~100），不要输出 diagram/activity。\n"
                if need_illu else "")
        user = (
            f"课程：{lesson.get('title')}（知识点：{lesson.get('concept')}，难度 L{lesson.get('level') or 0}）\n"
            f"所在页：{page.get('title')}\n"
            f"该页其他内容：{other_desc or '无'}\n"
            f"原 block（JSON）：{json.dumps(old, ensure_ascii=False)}\n"
            f"发现的问题：{'; '.join(prob) if prob else '用户希望重写这一块'}\n"
            f"{hint}"
            "只输出 {\"block\": {...}}。"
        )
        messages = [{"role": "system", "content": _REDO_SYS},
                    {"role": "user", "content": user}]
        best, best_err = None, 999
        for attempt in range(2):
            try:
                out = client.chat(messages, temperature=[0.4, 0.25][attempt],
                                  max_tokens=6000, timeout=120,
                                  response_format={"type": "json_object"},
                                  reasoning_effort="low", enable_thinking=False)
            except StorageUnavailable:
                raise
            except Exception as e:  # noqa: BLE001
                # 只对网络类错误重试；HTTP 4xx/5xx 等直接抛出，避免误报成“连接中断”
                if "连接" not in str(e) and "超时" not in str(e):
                    raise
                if attempt == 0:
                    time.sleep(1.2)
                    continue
                raise RuntimeError(f"模型连接中断，请稍后重试（{type(e).__name__}）") from e
            raw = _extract_json(out or "") or {}
            block = raw.get("block") if isinstance(raw.get("block"), dict) else raw
            new = clean_block(block, qid=old.get("id")) if isinstance(block, dict) else None
            if not new:
                messages.append({"role": "assistant", "content": (out or "")[:1500]})
                messages.append({"role": "user", "content": "没有识别到合法 block。只输出 {\"block\": {...}}，type 必须与原块一致。"})
                continue
            if need_illu and new.get("type") in ("diagram", "activity"):
                messages.append({"role": "assistant", "content": (out or "")[:1500]})
                messages.append({"role": "user", "content": "这页不该用受力图，请改用 illustration 画情境，只输出 {\"block\": {...}}。"})
                continue
            errs = check_block(new, 0, 0, page) + _figure_topic_issues(lesson, page, new, 0, bi)
            nerr = sum(1 for i in errs if i.get("severity") == "error")
            if nerr < best_err:
                best, best_err = new, nerr
            if nerr == 0:
                return new
            messages.append({"role": "assistant", "content": (out or "")[:1500]})
            messages.append({"role": "user", "content":
                             "仍有问题：" + "；".join(i.get("reason") or "" for i in errs)
                             + "。请修正后只输出 {\"block\": {...}}。"})
        if best is None:
            raise RuntimeError("模型未返回可用的 block")
        return best

    # ── LLM 评审 ──
    def _llm_review(self, lesson: dict) -> tuple[list[dict], str]:
        client = self.agent._client() if hasattr(self.agent, "_client") else None
        if client is None:
            return [], "未配置模型"
        guide = LEVEL_GUIDE.get(int(lesson.get("level") or 0), "未指定难度层")
        compact = _compact_lesson(lesson)
        pages = compact['pages']
        # Keep actual geometry; split oversized requests instead of dropping SVG.
        batches, batch = [], []
        for page in pages:
            if batch and len(json.dumps(batch + [page], ensure_ascii=False)) > 18000:
                batches.append(batch)
                batch = []
            batch.append(page)
        if batch or not batches:
            batches.append(batch)
        issues = []
        for index, batch in enumerate(batches):
            user = (f"课程：{lesson.get('title')}\n摘要：{lesson.get('summary')}\n难度：{guide}\n"
                    "仅检查以下页面；page 使用内容中原始 page 编号。每个问题简述，最多 12 个。\n"
                    f"内容（JSON）：{json.dumps({**compact, 'pages': batch}, ensure_ascii=False)}")
            try:
                out = client.chat([{"role": "system", "content": _REVIEW_SYS},
                                   {"role": "user", "content": user}],
                                  temperature=0.3, max_tokens=3000, timeout=60,
                                  reasoning_effort="low", enable_thinking=False)
            except StorageUnavailable:
                raise
            except Exception as e:  # noqa: BLE001
                return issues, f"第 {index+1}/{len(batches)} 批审核：{str(e)[:140]}"
            raw = _extract_json(out or "")
            if not isinstance(raw, dict) or not isinstance(raw.get('issues'), list):
                return issues, "审核响应缺少有效 issues 数组"
            issues.extend(self._norm_issues(raw['issues'], lesson))
        return issues, ""

    def _norm_issues(self, raw: list, lesson: dict) -> list[dict]:
        pages = lesson.get("pages") or []
        out: list[dict] = []
        for it in raw:
            if not isinstance(it, dict):
                continue
            try:
                pi = int(it.get("page", 1)) - 1
                bi = int(it.get("block", 1)) - 1
            except StorageUnavailable:
                raise
            except Exception:  # noqa: BLE001
                continue
            if not (0 <= pi < len(pages)):
                pi, bi = -1, -1
            elif bi >= len((pages[pi].get("blocks") or [])):
                bi = -1
            sev = "error" if str(it.get("severity")).lower() == "error" else "warn"
            page = pages[pi] if pi >= 0 else {}
            block_type = ""
            if bi >= 0:
                block_type = str(((page.get("blocks") or [])[bi]).get("type") or "")
            out.append({
                "page_index": pi, "block_index": bi, "page_id": str(page.get("id") or ""),
                "block_type": block_type, "severity": sev,
                "code": str(it.get("code") or "review")[:40],
                "reason": str(it.get("reason") or "").strip()[:300],
                "suggestion": str(it.get("suggestion") or "").strip()[:300],
            })
        return out

    # ── 工具 ──
    @staticmethod
    def _merge_issues(rules: list[dict], extra: list[dict]) -> list[dict]:
        out = list(rules)
        seen = {(i.get("page_index"), i.get("block_index"), i.get("reason")) for i in out}
        for i in extra:
            key = (i.get("page_index"), i.get("block_index"), i.get("reason"))
            if key not in seen:
                out.append(i)
                seen.add(key)
        return out[:MAX_ISSUES]

    @staticmethod
    def _error_targets(issues: list[dict]) -> list[tuple[int, int]]:
        seen: set[tuple[int, int]] = set()
        out: list[tuple[int, int]] = []
        for i in issues:
            if i.get("severity") != "error":
                continue
            pi, bi = int(i.get("page_index", -1)), int(i.get("block_index", -1))
            if pi >= 0 and bi >= 0 and (pi, bi) not in seen:
                seen.add((pi, bi))
                out.append((pi, bi))
        return out

    @staticmethod
    def _issue_summary(label: str, issues: list[dict]) -> str:
        if not issues:
            return f"{label}：没有发现问题"
        e = sum(1 for i in issues if i.get("severity") == "error")
        w = len(issues) - e
        return f"{label}：{e} 个错误、{w} 个提醒"

    def _set_phase(self, t: dict, status: str, phase: str) -> None:
        t["status"] = status
        t["phase"] = phase
        t["step"] = int(t.get("step") or 0) + 1
        self.tasks.save(t)

    def _trace(self, t: dict, phase: str, message: str) -> None:
        t.setdefault("trace", []).append({"at": _now(), "phase": phase, "message": message})
        t["trace"] = t["trace"][-MAX_TRACE:]
        self.tasks.save(t)
