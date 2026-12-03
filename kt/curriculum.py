"""课程内容服务：内容驱动课堂 + 课节进度持久化 + 非阻塞判题。

内容来源：data/content/lessons.json（教师审核）。学生端只读，判题在服务端完成，
answer/explain_* 等答案字段不下发给学生。

学生进度：data/students/<sid>/lessons/<lesson_id>.json
  { page_index, answers: {qid: {answer, correct}}, notes: {page_id: text}, updated }

设计要点（对应“不卡住”）：
  - 进度只是记录，翻页不依赖它；任何页面都能直接打开。
  - 判题失败/未作答都不阻断导航。
"""
from __future__ import annotations

import json
import time
from kt.storage import StatePath as Path
from kt.storage import StorageUnavailable
from typing import Optional

from kt.lesson_gen import GENERATED_DIR, slug_for
from kt.paths import CONTENT_DIR, STUDENTS_DIR, student_dir

LESSONS_PATH = CONTENT_DIR / "lessons.json"


class CurriculumService:
    def __init__(self, generator=None):
        # 按知识点实时生成课节的能力（可选注入；为空时只读手写内容）
        self.generator = generator

    # ── 内容 ──
    def _content(self) -> dict:
        if not LESSONS_PATH.exists():
            return {"courses": []}
        try:
            return json.loads(LESSONS_PATH.read_text("utf-8"))
        except StorageUnavailable:
            raise
        except Exception:  # noqa: BLE001
            return {"courses": []}

    def courses(self) -> list[dict]:
        out = []
        for c in self._content().get("courses", []):
            lessons = [{"id": l["id"], "title": l.get("title", ""), "summary": l.get("summary", ""),
                        "pages": len(l.get("pages", []))}
                       for l in c.get("lessons", []) if l.get("status", "published") == "published"]
            out.append({"id": c["id"], "title": c.get("title", ""), "grade": c.get("grade", ""),
                        "lessons": lessons})
        return out

    def _generated_lesson(self, lesson_id: str) -> Optional[dict]:
        """从 data/content/generated/<id>.json 读取按知识点生成的课节。"""
        if not lesson_id:
            return None
        safe = "".join(ch for ch in lesson_id if ch.isalnum() or ch in "._-")
        p = GENERATED_DIR / f"{safe}.json"
        if not p.exists():
            return None
        try:
            data = json.loads(p.read_text("utf-8"))
        except StorageUnavailable:
            raise
        except Exception:  # noqa: BLE001
            return None
        lesson = data.get("lesson")
        return lesson if isinstance(lesson, dict) else None

    def _raw_lesson(self, lesson_id: str) -> Optional[dict]:
        for c in self._content().get("courses", []):
            for l in c.get("lessons", []):
                if l["id"] == lesson_id:
                    return l
        return self._generated_lesson(lesson_id)

    # ── 按知识点实时生成 / 反查 ──
    def by_concept(self, concept: str, module: str = "", level: int = 0, owner: str = "") -> Optional[dict]:
        """查找该知识点（指定难度层）是否已有生成（缓存）的课节，返回学生端可见版本。"""
        slug = slug_for(module.strip(), concept.strip(), int(level or 0), owner=owner)
        lesson = self._generated_lesson(slug)
        return self.lesson_public(slug) if lesson else None

    def generate(self, concept: str, module: str = "", level: int = 0, owner: str = "") -> dict:
        """生成（或复用）某知识点某难度层的课节，返回学生端可见版本。失败抛 RuntimeError。"""
        concept = (concept or "").strip()
        level = int(level or 0)
        if not concept:
            raise RuntimeError("缺少知识点")
        cached = self.by_concept(concept, module, level, owner=owner)
        if cached:
            return cached
        if self.generator is None:
            raise RuntimeError("生成能力未启用")
        lesson = self.generator.generate(concept, module, level, owner=owner)
        return self.lesson_public(lesson["id"]) or lesson

    def lesson_public(self, lesson_id: str) -> Optional[dict]:
        """给学生端：去掉答案与讲解正确项，去掉未发布页。"""
        l = self._raw_lesson(lesson_id)
        if not l:
            return None
        pub = json.loads(json.dumps(l, ensure_ascii=False))
        for page in pub.get("pages", []):
            blocks = []
            for b in page.get("blocks", []):
                if b.get("type") == "question":
                    b = {k: v for k, v in b.items() if k not in ("answer", "explain_ok", "explain_bad")}
                blocks.append(b)
            page["blocks"] = blocks
        return pub

    # ── 课程管理（教师可写；内置课只读）──
    def managed(self, owner: str | None = None) -> list[dict]:
        """课程管理列表：内置课 + AI 生成课，带来源与评审状态。"""
        out: list[dict] = []
        for c in self._content().get("courses", []):
            for l in c.get("lessons", []):
                out.append({
                    "id": l["id"], "title": l.get("title", ""),
                    "summary": l.get("summary", ""), "pages": len(l.get("pages", [])),
                    "source": "builtin", "concept": l.get("concept", ""),
                    "module": l.get("module") or c.get("title", ""),
                    "level": int(l.get("level") or 0), "revision": 1,
                    "review": {"status": "ok", "issues": []},
                })
        if not GENERATED_DIR.exists():
            return out
        for f in GENERATED_DIR.glob("gen-*.json"):
            try:
                data = json.loads(f.read_text("utf-8"))
            except StorageUnavailable:
                raise
            except Exception:  # noqa: BLE001
                continue
            lesson = data.get("lesson") or {}
            if owner is not None:
                from kt.lesson_access import owner_of
                if owner_of(data) != owner:
                    continue
            if not isinstance(lesson, dict):
                continue
            review = data.get("review") or {}
            out.append({
                "id": lesson.get("id") or f.stem,
                "title": lesson.get("title") or f.stem,
                "summary": lesson.get("summary", ""),
                "pages": len(lesson.get("pages") or []),
                "source": "generated",
                "concept": lesson.get("concept") or data.get("concept", ""),
                "module": lesson.get("module") or data.get("module", ""),
                "level": int(lesson.get("level") or data.get("level") or 0),
                "revision": int(data.get("revision") or 0),
                "generated_at": int(data.get("generated_at") or 0),
                "review": {
                    "status": review.get("status") or "ok",
                    "issues": review.get("issues") or [],
                    "accepted": bool(review.get("accepted")),
                    "redos": len(review.get("redos") or []),
                },
            })
        out.sort(key=lambda x: (x["source"] != "builtin", -int(x.get("generated_at") or 0)))
        return out

    def generated_meta(self, lesson_id: str) -> Optional[dict]:
        if not lesson_id:
            return None
        safe = "".join(ch for ch in lesson_id if ch.isalnum() or ch in "._-")
        p = GENERATED_DIR / f"{safe}.json"
        if not p.exists():
            return None
        try:
            return json.loads(p.read_text("utf-8"))
        except StorageUnavailable:
            raise
        except Exception:  # noqa: BLE001
            return None

    def delete_generated(self, lesson_id: str) -> bool:
        """删除 AI 生成的课节；内置课不允许删除。返回是否真的删除了文件。"""
        safe = "".join(ch for ch in str(lesson_id or "") if ch.isalnum() or ch in "._-")
        if not safe:
            return False
        p = GENERATED_DIR / f"{safe}.json"
        if not p.exists():
            return False
        try:
            p.unlink()
        except OSError:
            return False
        # 同步清理所有学生留下的该课进度，避免“最近学习”继续显示已删除课件。
        for sd in STUDENTS_DIR.glob("*"):
            fp = sd / "lessons" / f"{safe}.json"
            if fp.exists():
                try:
                    fp.unlink()
                except OSError:
                    pass
        return True

    # ── 学生文件路径 ──
    def _path(self, sid: str, lesson_id: str) -> Path:
        safe = "".join(ch for ch in lesson_id if ch.isalnum() or ch in "._-") or "lesson"
        return student_dir(sid) / "lessons" / f"{safe}.json"

    # ── 最近学习 ──
    def recent(self, sid: str, limit: int = 20) -> list[dict]:
        """学生最近学过的课节，按最近学习时间倒序（左侧栏“最近学习”用）。"""
        d = student_dir(sid) / "lessons"
        out: list[dict] = []
        if d.exists():
            for f in d.glob("*.json"):
                try:
                    pr = json.loads(f.read_text("utf-8"))
                except StorageUnavailable:
                    raise
                except Exception:  # noqa: BLE001
                    continue
                lid = str(pr.get("lesson_id") or f.stem)
                l = self._raw_lesson(lid)
                if not l:
                    continue
                out.append({
                    "id": lid,
                    "title": (l or {}).get("title") or lid,
                    "concept": (l or {}).get("concept", ""),
                    "module": (l or {}).get("module", ""),
                    "level": int((l or {}).get("level") or 0),
                    "updated": int(pr.get("updated") or 0),
                    "page_index": int(pr.get("page_index") or 0),
                    "pages": len((l or {}).get("pages", [])),
                })
        out.sort(key=lambda x: x["updated"], reverse=True)
        return out[:limit]

    # ── 进度 ──
    def progress(self, sid: str, lesson_id: str) -> dict:
        p = self._path(sid, lesson_id)
        if p.exists():
            try:
                return json.loads(p.read_text("utf-8"))
            except StorageUnavailable:
                raise
            except Exception:  # noqa: BLE001
                pass
        return {"lesson_id": lesson_id, "page_index": 0, "answers": {}, "notes": {}, "updated": 0}

    def save_progress(self, sid: str, lesson_id: str, page_index: int | None = None,
                      notes: dict | None = None) -> dict:
        pr = self.progress(sid, lesson_id)
        if page_index is not None:
            pr["page_index"] = max(0, int(page_index))
        if notes:
            pr.setdefault("notes", {}).update(notes)
        pr["lesson_id"] = lesson_id
        pr["updated"] = int(time.time())
        p = self._path(sid, lesson_id)
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(json.dumps(pr, ensure_ascii=False, indent=1), "utf-8")
        return pr

    # ── 判题（确定性；失败不阻断）──
    @staticmethod
    def _norm(s: str) -> str:
        return str(s or "").strip().lower().replace(" ", "")

    def judge(self, lesson_id: str, page_id: str, question_id: str, answer: str, sid: str) -> dict:
        l = self._raw_lesson(lesson_id)
        if not l:
            return {"ok": False, "msg": "课节不存在"}
        q = None
        for page in l.get("pages", []):
            for b in page.get("blocks", []):
                if b.get("type") == "question" and b.get("id") == question_id:
                    q = b
                    break
        if not q:
            return {"ok": False, "msg": "未找到题目"}

        opts = [o[0] for o in q.get("options", [])]
        correct = str(q.get("answer") or "").strip().upper()
        sel = str(answer or "").strip().upper()
        # 允许提交选项文本或字母
        if sel and sel not in opts:
            texts = {o[1]: o[0] for o in q.get("options", [])}
            if self._norm(answer) in {self._norm(t): k for t, k in texts.items()}:
                sel = {self._norm(t): k for t, k in texts.items()}[self._norm(answer)]
        ok = bool(sel) and sel == correct
        explain = q.get("explain_ok" if ok else "explain_bad", "")

        pr = self.progress(sid, lesson_id)
        pr.setdefault("answers", {})[question_id] = {"answer": sel, "correct": ok, "at": int(time.time())}
        pr["updated"] = int(time.time())
        p = self._path(sid, lesson_id)
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(json.dumps(pr, ensure_ascii=False, indent=1), "utf-8")

        return {"ok": True, "correct": ok, "explain": explain,
                "answer": correct, "progress": {"answers": pr.get("answers", {})}}
