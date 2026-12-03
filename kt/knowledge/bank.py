"""题库：可变题库的增删改查，独立于内置只读数据集(MOOCRadar)。

- data/bank/questions.json 存储用户私有题目（题干/选项/答案/解析/知识点/难度/所属练习课程）。
- 内置参考题库（mappings.json + question_context.json）为只读，检索时可联合。
- 提供 BM25 检索（离线） + 可选向量检索（配了 embedding 时叠加）。
- 每条题目可带 difficulty（0~1 主观或自动估），供难度感知推荐使用。
"""
from __future__ import annotations

import json
import math
import re
import uuid
from kt.storage import StatePath as Path
from kt.storage import StorageUnavailable

from kt.paths import CONTENT_DIR

BANK_DIR = CONTENT_DIR / "bank"
Q_PATH = BANK_DIR / "questions.json"
_IDX = BANK_DIR / "bank_bm25.json"


def _tokenize(s: str) -> list[str]:
    return re.findall(r"[a-z0-9]+|[一-鿿]", (s or "").lower())


class QuestionBank:
    def __init__(self, path: Path = Q_PATH):
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.questions: list[dict] = []
        self._tf: list[dict[str, int]] = []
        self._len: list[int] = []
        self._df: dict[str, int] = {}
        self._avg = 0.0
        self._loaded = False
        self._mtime: float | None = None

    # ── 持久化 ──
    def _file_mtime(self) -> float | None:
        try:
            return self.path.stat().st_mtime
        except OSError:
            return None

    def _load(self):
        """加载题库；若磁盘文件在外部被改动（mtime 变化）则自动重载，避免跨进程覆盖。"""
        cur = self._file_mtime()
        if self._loaded and cur == self._mtime:
            return
        self._loaded = True
        self._mtime = cur
        if self.path.exists():
            try:
                self.questions = json.loads(self.path.read_text("utf-8"))
            except StorageUnavailable:
                raise
            except Exception:  # noqa: BLE001
                self.questions = []
        else:
            self.questions = []
        self._rebuild()

    def save(self):
        self._load()
        self.path.write_text(json.dumps(self.questions, ensure_ascii=False, indent=1), "utf-8")
        self._mtime = self._file_mtime()
        self._rebuild()

    def _rebuild(self):
        self._tf, self._len, self._df = [], [], {}
        for q in self.questions:
            toks = _tokenize(self._qtext(q) + " " + " ".join(q.get("concepts") or []))
            m: dict[str, int] = {}
            for t in toks:
                m[t] = m.get(t, 0) + 1
            for t in set(m):
                self._df[t] = self._df.get(t, 0) + 1
            self._tf.append(m)
            self._len.append(len(toks))
        n = max(len(self._len), 1)
        self._avg = sum(self._len) / n

    @staticmethod
    def _qtext(q: dict) -> str:
        return q.get("text") or q.get("question") or ""

    # ── CRUD ──
    def list(self) -> list[dict]:
        self._load()
        return [dict(q) for q in self.questions]

    def get(self, qid: str) -> dict | None:
        self._load()
        for q in self.questions:
            if q["id"] == qid:
                return dict(q)
        return None

    def add(self, data: dict) -> dict:
        self._load()
        q = {
            "id": data.get("id") or ("Q_" + uuid.uuid4().hex[:10]),
            "text": (data.get("text") or data.get("question") or "").strip(),
            "options": data.get("options") or [],
            "answer": data.get("answer") or "",
            "explanation": data.get("explanation") or "",
            "concepts": [str(c).strip() for c in (data.get("concepts") or []) if str(c).strip()],
            "difficulty": float(data["difficulty"] if data.get("difficulty") is not None else 0.5),
            "exercise_id": data.get("exercise_id") or "",
            "course_id": data.get("course_id") or "",
            "source": data.get("source") or "user",
            "created": data.get("created") or "",
        }
        if not q["text"]:
            return {"ok": False, "msg": "题干不能为空"}
        for key in ("generated", "status", "provenance", "quality_review", "harness_id",
                    "concept_ids", "level", "target", "figures", "explain_ok", "explain_bad",
                    "option_misconceptions", "misconceptions_by_option"):
            if key in data:
                q[key] = data[key]
        # 避免重复 id
        if any(x["id"] == q["id"] for x in self.questions):
            q["id"] = "Q_" + uuid.uuid4().hex[:10]
        self.questions.append(q)
        self.save()
        return {"ok": True, "question": q}

    def update(self, qid: str, data: dict) -> dict:
        self._load()
        for q in self.questions:
            if q["id"] == qid:
                for k in ("text", "options", "answer", "explanation", "concepts", "difficulty",
                          "exercise_id", "course_id", "option_misconceptions", "misconceptions_by_option"):
                    if k in data and data[k] is not None:
                        q[k] = data[k]
                if any(k in data for k in ("text", "options", "answer", "explanation", "concepts")):
                    if q.get("quality_review"):
                        q["status"] = "candidate"
                self.save()
                return {"ok": True, "question": q}
        return {"ok": False, "msg": f"未找到题目 {qid}"}

    def delete(self, qid: str) -> dict:
        self._load()
        before = len(self.questions)
        self.questions = [q for q in self.questions if q["id"] != qid]
        if len(self.questions) == before:
            return {"ok": False, "msg": f"未找到题目 {qid}"}
        self.save()
        return {"ok": True}

    # ── 检索 ──
    def search(self, query: str, k: int = 6) -> list[dict]:
        self._load()
        if not self.questions:
            return []
        q = list(set(_tokenize(query)))
        n = len(self.questions)
        scored = []
        for i, m in enumerate(self._tf):
            s = 0.0
            for t in q:
                f = m.get(t, 0)
                if f == 0:
                    continue
                df = self._df.get(t, 0)
                idf = math.log(1 + (n - df + 0.5) / (df + 0.5))
                s += idf * (f * 2.2) / (f + 1.2 * (0.25 + 0.75 * self._len[i] / max(self._avg, 1e-6)))
            if s > 0:
                scored.append((s, i))
        scored.sort(reverse=True)
        return [dict(self.questions[i]) | {"_score": round(scored[j][0], 4)}
                for j, (_, i) in enumerate(scored[:k])]

    def stats(self) -> dict:
        self._load()
        return {"count": len(self.questions)}

    # ── 批量导入（自动入库） ──
    def import_batch(self, items: list[dict]) -> dict:
        self._load()
        added = 0
        for it in items:
            r = self.add(it)
            if r["ok"]:
                added += 1
        return {"ok": True, "added": added}


if __name__ == "__main__":
    b = QuestionBank()
    print("stats:", b.stats())
    r = b.add({"text": "示例题：AVL 树高度为 3 的最小节点数？", "concepts": ["avll树的重平衡化"],
               "answer": "7", "difficulty": 0.6})
    print("add:", r["ok"])
    print("search:", b.search("avl") or "no hit")
