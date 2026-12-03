"""Classroom state and ACL. Local single-process deployment, atomic JSON writes."""
from __future__ import annotations

import copy
import json
import threading
import time
import uuid
from kt.storage import StatePath as Path
from kt.storage import StorageUnavailable

from fastapi import HTTPException


class Classroom:
    def __init__(self, auth, root: Path):
        self.auth, self.root = auth, Path(root)
        self.lock = threading.RLock()
        self.path = self.root / "state.json"
        self.state = json.loads(self.path.read_text("utf-8")) if self.path.exists() else {
            "layouts": {}, "tasks": {}, "submissions": {}, "documents": {},
            "models": [], "preferences": {}, "activity": {},
        }

    def save(self):
        self.root.mkdir(parents=True, exist_ok=True)
        tmp = self.path.with_suffix(".tmp")
        tmp.write_text(json.dumps(self.state, ensure_ascii=False, indent=2), "utf-8")
        tmp.replace(self.path)

    def access(self, user, cid, write=False):
        c = next((c for c in self.auth.classes if c["id"] == cid), None)
        if c is None:
            raise HTTPException(404, "班级不存在")
        owner = c["teacher"] == user["username"] and self.auth.is_teacher(user)
        if not owner and (write or user["username"] not in c["students"]):
            raise HTTPException(403, "无权访问此班级")
        return c

    def classes(self, user):
        visible = [c for c in self.auth.classes
                   if c["teacher"] == user["username"] or user["username"] in c["students"]]
        if self.auth.is_teacher(user):
            return [copy.deepcopy(c) for c in visible if c["teacher"] == user["username"]]
        return [{"id": c["id"], "name": c["name"]} for c in visible]

    def drop_student(self, cid, username):
        """学生退出/被移出班级后，清掉座位表与任务名单里的残留。"""
        with self.lock:
            changed = False
            layout = self.state["layouts"].get(cid)
            if layout:
                seats = layout.get("seats", {})
                stale = [k for k, v in seats.items() if v == username]
                for k in stale:
                    del seats[k]
                changed = changed or bool(stale)
            for task in self.state["tasks"].values():
                if task.get("class_id") == cid and username in task.get("assignees", []):
                    task["assignees"].remove(username)
                    changed = True
            if changed:
                self.save()

    def layout(self, user, cid, data):
        with self.lock:
            c = self.access(user, cid, True)
            rows, cols = data["rows"], data["columns"]
            seats = data["seats"]
            if not 1 <= rows <= 12 or not 1 <= cols <= 12:
                raise HTTPException(422, "行列数须在 1 到 12 之间")
            if any(not k.isdigit() or str(int(k)) != k or not 0 <= int(k) < rows * cols for k in seats):
                raise HTTPException(422, "座位编号无效")
            if len(set(seats.values())) != len(seats) or any(s not in c["students"] for s in seats.values()):
                raise HTTPException(422, "学生不在班级或座位重复")
            self.state["layouts"][cid] = {"rows": rows, "columns": cols, "seats": seats}
            self.save()
            return self.state["layouts"][cid]

    def create_task(self, user, cid, data):
        with self.lock:
            c = self.access(user, cid, True)
            requested = data.get("assignees")
            assignees = list(c["students"]) if requested is None else list(dict.fromkeys(requested))
            if not assignees or any(name not in c["students"] for name in assignees):
                raise HTTPException(422, "至少选择一名本班学生")
            data = {k: v for k, v in data.items() if k != "assignees"}
            task = dict(data, id=uuid.uuid4().hex, class_id=cid, teacher=user["username"],
                        created_at=time.time(), assignees=assignees, version=1)
            self.state["tasks"][task["id"]] = task
            self.save()
            return task

    def task(self, user, tid):
        t = self.state["tasks"].get(tid)
        if not t:
            raise HTTPException(404, "任务不存在")
        self.access(user, t["class_id"])
        if not self.auth.is_teacher(user) and user["username"] not in t["assignees"]:
            raise HTTPException(403, "此任务未分配给你")
        return t

    def submit(self, user, tid, data):
        with self.lock:
            self.task(user, tid)
            if user.get("role") != "student":
                raise HTTPException(403, "仅学生可提交")
            key = tid + ":" + user["username"]
            old = self.state["submissions"].get(key, {})
            if old.get("status") == "reviewed":
                raise HTTPException(409, "已批阅的提交不可覆盖")
            if old.get("status") == "submitted" and data["status"] == "draft":
                raise HTTPException(409, "已提交的作业不可退回草稿")
            row = dict(data, task_id=tid, student=user["username"], updated_at=time.time(),
                       revision=old.get("revision", 0) + 1)
            row["student_name"] = user.get("name") or user["username"]
            self.state["submissions"][key] = row
            self.state["activity"][user["username"]] = {"at": time.time(), "action": "更新任务", "task_id": tid}
            self.save()
            return row

    def review(self, user, tid, student, data):
        with self.lock:
            t = self.task(user, tid)
            self.access(user, t["class_id"], True)
            row = self.state["submissions"].get(tid + ":" + student)
            if not row or row["status"] not in ("submitted", "reviewed"):
                raise HTTPException(409, "学生尚未提交")
            row.update(data, status="reviewed", reviewed_at=time.time())
            self.save()
            return row

    def tasks(self, user, cid):
        self.access(user, cid)
        teacher = self.auth.is_teacher(user)
        result = []
        for t in self.state["tasks"].values():
            if t["class_id"] != cid or (not teacher and user["username"] not in t["assignees"]):
                continue
            rows = [copy.deepcopy(s) for s in self.state["submissions"].values()
                    if s["task_id"] == t["id"] and (teacher or s["student"] == user["username"])]
            item = copy.deepcopy(t)
            if not teacher:
                item.pop("assignees", None)
            result.append(dict(item, submissions=rows))
        return sorted(result, key=lambda t: t["created_at"], reverse=True)

    def models(self, user, default):
        return {"models": [{"id": "default", "label": "教师默认", "model": default}]
                + copy.deepcopy(self.state["models"]),
                "selected": self.state["preferences"].get(user["username"], "default")}

    def select_model(self, user, model_id):
        with self.lock:
            allowed = {"default"} | {m["id"] for m in self.state["models"]}
            if model_id not in allowed:
                raise HTTPException(422, "模型未开放或已停用")
            self.state["preferences"][user["username"]] = model_id
            self.save()

    def model_name(self, user, default):
        mid = self.state["preferences"].get(user["username"], "default")
        return next((m["model"] for m in self.state["models"] if m["id"] == mid), default)
