"""学习服务（真实闭环的最小实现）：学习会话状态机 + 学习证据 + 复习安排。

与 study.py 的区别：study.py 是“按知识点刷题 + EMA 掌握度”的旧实现；本模块面向
“围绕一个学习目标、按步骤完成、由证据决定结论”的新流程，服务参考蓝图。

内容来源：data/content/objectives.json（教师审核）。学生端只读。
学生状态：data/students/<sid>/learning/{sessions/<id>.json, evidence.json}

证据规则（首个目标 force.balance_vs_interaction）：
  - 受力图独立完成 且 独立题答对      → status=independent
  - 独立题答对（受力图用过提示）      → status=assisted
  - 独立题答错                         → status=attempted
  - 未完成                             → 不写入结论（保持 unseen/原值）
复习：完成时按 objective.review.default_delay_days 安排 next_review。
"""
from __future__ import annotations

import json
import time
import uuid
from kt.storage import StatePath as Path
from kt.storage import StorageUnavailable
from typing import Optional

from kt.paths import CONTENT_DIR, student_dir
from kt.review import scheduler as review_sched

OBJECTIVES_PATH = CONTENT_DIR / "objectives.json"
STEP_ORDER = ["observe", "diagram", "compare", "practice", "summary"]


class LearningService:
    def __init__(self, agent=None):
        self.agent = agent
        # ELM 记忆服务（由 web 层注入；None 表示不采集事件）
        self.elm = None

    # ── 内容 ──
    def _content(self) -> dict:
        if not OBJECTIVES_PATH.exists():
            return {"objectives": []}
        try:
            return json.loads(OBJECTIVES_PATH.read_text("utf-8"))
        except StorageUnavailable:
            raise
        except Exception:  # noqa: BLE001
            return {"objectives": []}

    def objectives(self) -> list[dict]:
        return [o for o in self._content().get("objectives", []) if o.get("status") == "published"]

    def objective(self, objective_id: str) -> Optional[dict]:
        for o in self.objectives():
            if o["id"] == objective_id:
                return o
        return None

    def objective_public(self, objective_id: str) -> Optional[dict]:
        """给学生端渲染的内容（不含答案键与讲解正确项，避免泄题）。"""
        o = self.objective(objective_id)
        if not o:
            return None
        pub = json.loads(json.dumps(o, ensure_ascii=False))
        pub.get("diagram", {}).pop("answer_by_object", None)
        pub.get("diagram", {}).pop("ok_msg", None)
        pub.get("diagram", {}).pop("bad_msg", None)
        pub.get("practice", {}).pop("correct", None)
        pub.get("practice", {}).pop("explain_ok", None)
        pub.get("practice", {}).pop("explain_bad", None)
        pub.pop("hints", None)   # 提示按层披露，只通过 /hint 接口逐层下发
        return pub

    # ── 学生状态路径 ──
    def _root(self, sid: str) -> Path:
        return student_dir(sid) / "learning"

    def _sessions_dir(self, sid: str) -> Path:
        return self._root(sid) / "sessions"

    def _evidence_path(self, sid: str) -> Path:
        return self._root(sid) / "evidence.json"

    def _load(self, p: Path, default):
        if p.exists():
            try:
                return json.loads(p.read_text("utf-8"))
            except StorageUnavailable:
                raise
            except Exception:  # noqa: BLE001
                return default
        return default

    def _save(self, p: Path, data):
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(json.dumps(data, ensure_ascii=False, indent=1), "utf-8")

    def evidence(self, sid: str) -> dict:
        return self._load(self._evidence_path(sid), {})

    # ── 事件采集（best-effort，失败不影响学习）──
    def _emit(self, sid: str, type: str, payload: dict, session: str = "",
              lesson: str = "", ts: int | None = None) -> None:
        if getattr(self, "elm", None) is None:
            return
        try:
            self.elm.write(sid, type, payload, session=session,
                              source={"app": "learning", "lesson": lesson}, ts=ts)
        except StorageUnavailable:
            raise
        except Exception:  # noqa: BLE001
            pass

    # ── 会话 ──
    def _session_path(self, sid: str, session_id: str) -> Path:
        return self._sessions_dir(sid) / f"{session_id}.json"

    def get_session(self, sid: str, session_id: str) -> Optional[dict]:
        return self._load(self._session_path(sid, session_id), None)

    def _find_active(self, sid: str, objective_id: str) -> Optional[dict]:
        d = self._sessions_dir(sid)
        if not d.exists():
            return None
        best = None
        for f in d.glob("*.json"):
            s = self._load(f, None)
            if s and s.get("objective_id") == objective_id and s.get("status") == "in_progress":
                if best is None or s.get("updated", 0) > best.get("updated", 0):
                    best = s
        return best

    def start_session(self, sid: str, objective_id: str) -> dict:
        o = self.objective(objective_id)
        if not o:
            return {"ok": False, "msg": f"未找到学习目标 {objective_id}"}
        existing = self._find_active(sid, objective_id)
        if existing:
            return {"ok": True, "session": self._view(existing, o), "resumed": True}
        now = int(time.time())
        s = {
            "id": uuid.uuid4().hex[:12], "student_id": sid, "objective_id": objective_id,
            "status": "in_progress", "step": STEP_ORDER[0], "object": None,
            "created": now, "updated": now,
            "results": {}, "hints": {}, "hints_total": 0,
        }
        self._save(self._session_path(sid, s["id"]), s)
        return {"ok": True, "session": self._view(s, o), "resumed": False}

    def _view(self, s: dict, o: Optional[dict] = None) -> dict:
        o = o or self.objective(s["objective_id"]) or {}
        return {
            "id": s["id"], "objective_id": s["objective_id"], "title": o.get("title", ""),
            "status": s["status"], "step": s["step"], "object": s.get("object"),
            "steps": STEP_ORDER,
            "results": s.get("results", {}),
            "hints": s.get("hints", {}),
            "hints_total": s.get("hints_total", 0),
        }

    # ── 提交步骤 ──
    def submit_step(self, sid: str, session_id: str, step: str, payload: dict) -> dict:
        s = self.get_session(sid, session_id)
        if not s:
            return {"ok": False, "msg": "会话不存在"}
        if s.get("status") != "in_progress":
            return {"ok": False, "msg": "该会话已结束"}
        if step != s.get("step"):
            return {"ok": False, "msg": f"当前步骤是 {s.get('step')}，不是 {step}", "session": self._view(s)}
        o = self.objective(s["objective_id"]) or {}
        payload = payload or {}

        if step == "observe":
            obj = payload.get("object")
            if obj not in ("book", "desk"):
                return {"ok": False, "msg": "请选择研究对象（book / desk）", "session": self._view(s, o)}
            s["object"] = obj
            s["results"]["observe"] = {"object": obj}
            return self._advance(sid, s, o)

        if step == "diagram":
            obj = payload.get("object") or s.get("object")
            selected = payload.get("selected") or []
            expect = (o.get("diagram", {}).get("answer_by_object") or {}).get(obj, [])
            ok = set(selected) == set(expect)
            s["results"]["diagram"] = {"object": obj, "selected": list(selected), "ok": ok}
            self._emit(sid, "answer", {
                "concepts": [o.get("title", "")], "objective": o.get("id", ""),
                "correct": ok, "item": f"{o.get('id', '')}:diagram", "family": "diagram",
                "hints_used": int(s.get("hints_total", 0)),
            }, session=session_id, lesson=o.get("id", ""))
            if ok:
                s["results"]["diagram_independent"] = (s.get("hints_total", 0) == 0)
                r = self._advance(sid, s, o)
                r["feedback"] = {"ok": True, "msg": o.get("diagram", {}).get("ok_msg", "正确。")}
                return r
            self._save(self._session_path(sid, session_id), s)
            return {"ok": True, "correct": False, "session": self._view(s, o),
                    "feedback": {"ok": False, "msg": o.get("diagram", {}).get("bad_msg", "还不对。")}}

        if step == "compare":
            s["results"]["compare"] = {"done": True}
            return self._advance(sid, s, o)

        if step == "practice":
            ans = (payload.get("answer") or "").strip().upper()
            correct_ans = (o.get("practice", {}).get("correct") or "").strip().upper()
            ok = ans == correct_ans and bool(ans)
            s["results"]["practice"] = {"answer": ans, "correct": ok}
            self._emit(sid, "answer", {
                "concepts": [o.get("title", "")], "objective": o.get("id", ""),
                "correct": ok, "item": f"{o.get('id', '')}:practice", "family": "practice",
                "hints_used": int(s.get("hints_total", 0)),
            }, session=session_id, lesson=o.get("id", ""))
            msg = (o.get("practice", {}).get("explain_ok" if ok else "explain_bad", ""))
            r = self._advance(sid, s, o)
            r["correct"] = ok
            r["feedback"] = {"ok": ok, "msg": msg}
            return r

        return {"ok": False, "msg": f"未知步骤 {step}", "session": self._view(s, o)}

    def _advance(self, sid: str, s: dict, o: dict) -> dict:
        cur = s.get("step") or STEP_ORDER[0]
        i = STEP_ORDER.index(cur) if cur in STEP_ORDER else 0
        nxt = STEP_ORDER[min(i + 1, len(STEP_ORDER) - 1)]
        s["step"] = nxt
        s["updated"] = int(time.time())
        self._save(self._session_path(sid, s["id"]), s)
        return {"ok": True, "correct": True, "session": self._view(s, o)}

    # ── 提示（服务端记录披露层数与用量，作为证据）──
    def request_hint(self, sid: str, session_id: str, ref: str, context: str = "diagram") -> dict:
        s = self.get_session(sid, session_id)
        if not s:
            return {"ok": False, "msg": "会话不存在"}
        o = self.objective(s["objective_id"]) or {}
        ladder = (o.get("hints") or {}).get(ref)
        if not ladder:
            return {"ok": False, "msg": f"没有关于 {ref} 的提示"}
        level = int((s.get("hints") or {}).get(context, 0))
        if level >= len(ladder):
            return {"ok": True, "items": ladder, "level": level, "remaining": 0}
        level += 1
        s.setdefault("hints", {})[context] = level
        s["hints_total"] = s.get("hints_total", 0) + 1
        s["updated"] = int(time.time())
        self._save(self._session_path(sid, session_id), s)
        self._emit(sid, "hint", {
            "concepts": [o.get("title", "")], "objective": o.get("id", ""),
            "ref": ref, "level": level,
        }, session=session_id, lesson=o.get("id", ""))
        return {"ok": True, "items": ladder[:level], "level": level, "remaining": len(ladder) - level}

    # ── 完成会话：写入证据 + 复习安排 ──
    def complete_session(self, sid: str, session_id: str) -> dict:
        s = self.get_session(sid, session_id)
        if not s:
            return {"ok": False, "msg": "会话不存在"}
        o = self.objective(s["objective_id"]) or {}
        res = s.get("results", {})
        diag_ind = bool(res.get("diagram_independent"))
        prac_ok = bool((res.get("practice") or {}).get("correct"))

        if prac_ok and diag_ind:
            status = "independent"
        elif prac_ok:
            status = "assisted"
        else:
            status = "attempted"

        now = int(time.time())
        delay_days = int((o.get("review") or {}).get("default_delay_days", 2))
        ev = self.evidence(sid)
        ev[o["id"]] = {
            "objective_id": o["id"], "title": o.get("title", ""),
            "status": status,
            "diagram_independent": diag_ind,
            "practice_correct": prac_ok,
            "hints_used": s.get("hints_total", 0),
            "last_seen": now,
            "next_review": now + delay_days * 86400,
        }
        self._save(self._evidence_path(sid), ev)

        s["status"] = "completed"
        s["step"] = "summary"
        s["updated"] = now
        self._save(self._session_path(sid, s["id"]), s)

        self._emit(sid, "review", {
            "concepts": [o.get("title", "")], "objective": o.get("id", ""),
            "correct": prac_ok, "item": f"{o.get('id', '')}:review", "family": "review",
            "is_review": True, "hints_used": int(s.get("hints_total", 0)),
        }, session=session_id, lesson=o.get("id", ""), ts=now)
        if getattr(self, "elm", None) is not None:
            try:
                self.elm.consolidate(sid, trigger="session_end", now=now)
            except StorageUnavailable:
                raise
            except Exception:  # noqa: BLE001
                pass

        return {"ok": True, "status": status, "evidence": ev[o["id"]],
                "summary": self._summary_text(o, status, diag_ind, prac_ok, delay_days)}

    @staticmethod
    def _summary_text(o: dict, status: str, diag_ind: bool, prac_ok: bool, delay_days: int) -> dict:
        if status == "independent":
            head = "你这个目标上做得比较稳。"
            next_step = f"{delay_days} 天后用一个新的情境再确认一次，然后可以进入下一个目标。"
        elif status == "assisted":
            head = "你基本会了，但受力图那一步借助了提示。"
            next_step = f"{delay_days} 天后先独立判断一次，再回顾。"
        else:
            head = "这个概念现在还不稳定。"
            next_step = "建议先回到“力作用在哪个物体上”，再重做一次。"
        return {
            "head": head,
            "next_step": next_step,
            "rows": [
                {"label": "研究对象与受力图", "ok": diag_ind,
                 "note": "独立完成" if diag_ind else "借助提示完成"},
                {"label": "平衡力与相互作用力的区分", "ok": prac_ok,
                 "note": "新情境中独立判断正确" if prac_ok else "新情境中判断有误"},
            ],
        }

    # ── 首页 / 报告 / 复习 ──
    def home(self, sid: str) -> dict:
        objs = self.objectives()
        ev = self.evidence(sid)
        if not objs:
            return {"ok": True, "objective": None, "reason": "暂无已发布的学习内容。"}
        ob = objs[0]
        e = ev.get(ob["id"], {})
        if e.get("status") == "independent":
            reason = "你已经能独立判断，今天做一个新的情境确认一下。"
        elif e.get("status") == "assisted":
            reason = "上次你在受力图那一步借助了提示，今天再独立走一遍。"
        elif e.get("status") == "attempted":
            reason = "上次这道独立题判断有误，今天把它弄清楚。"
        else:
            reason = ob.get("goal", "")
        due = self.reviews(sid)["due"]
        return {"ok": True, "objective": {"id": ob["id"], "title": ob.get("title"),
                "unit": ob.get("unit"), "goal": ob.get("goal"), "status": e.get("status", "unseen")},
                "reason": reason, "review_due": len(due)}

    def report(self, sid: str) -> dict:
        ev = self.evidence(sid)
        rows = []
        for o in self.objectives():
            e = ev.get(o["id"], {})
            rows.append({"objective_id": o["id"], "title": o.get("title"),
                         "status": e.get("status", "unseen"),
                         "diagram_independent": e.get("diagram_independent"),
                         "practice_correct": e.get("practice_correct"),
                         "hints_used": e.get("hints_used", 0),
                         "next_review": e.get("next_review")})
        return {"ok": True, "objectives": rows}

    def reviews(self, sid: str) -> dict:
        ev = self.evidence(sid)
        now = int(time.time())
        due = []
        try:
            for c, e in review_sched.due_concepts(sid, now=now).items():
                due.append({"objective_id": f"concept:{c}", "title": c,
                            "concept": c, "kind": "concept",
                            "overdue_days": round((now - int(e["due"])) / 86400, 1)})
        except StorageUnavailable:
            raise
        except Exception:  # noqa: BLE001
            pass
        seen = {str(x.get("title") or "") for x in due}
        for oid, e in ev.items():
            nr = e.get("next_review")
            title = str(e.get("title") or "")
            if nr and nr <= now and title not in seen:
                due.append({"objective_id": oid, "title": e.get("title"),
                            "kind": "objective",
                            "overdue_days": round((now - nr) / 86400, 1)})
        return {"ok": True, "due": due, "count": len(due),
                "source": "concept+objective"}
