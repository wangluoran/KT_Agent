"""三层记忆系统。

短程   —— 会话窗口 + 滚动摘要（rolling summary）
中程   —— 结构化学生画像（profile.json，随交互更新）
长程   —— 向量记忆（历史诊断/已做题目/结论嵌入，跨会话按相似度召回；需 embedding provider）

数据落在 data/memory/<student_id>/ 下，既可审计又可被检索工具读取。
所有记忆都以"工具"形式暴露给 LLM，而不是硬塞进 prompt。
"""
from __future__ import annotations

import json
import time
from kt.storage import StatePath as Path
from kt.storage import StorageUnavailable

from kt.paths import DATA

MEM_DIR = DATA / "memory"


class Memory:
    """一个学生的持久记忆。embed_fn 为可选嵌入函数（model/embedding key 就绪时传入）。"""

    def __init__(self, student_id: str, mem_root: Path = MEM_DIR, embed_fn=None):
        self.student_id = str(student_id)
        self.mem_root = Path(mem_root)
        self.dir = self.mem_root / self.student_id
        self.dir.mkdir(parents=True, exist_ok=True)
        self.profile_path = self.dir / "profile.json"
        self.history_path = self.dir / "history.jsonl"
        self.vector_path = self.dir / "vectors.json"
        self.interactions_path = self.dir / "interactions.jsonl"
        self.embed_fn = embed_fn

        self.profile = self._load_profile()
        self.conv: list[dict] = self._load_history()
        self.vectors: list[dict] = self._load_vectors()
        self.interactions: list[dict] = self._load_interactions()

    # ── 数据落地 ──
    def _load_profile(self) -> dict:
        if self.profile_path.exists():
            return json.loads(self.profile_path.read_text("utf-8"))
        return {"student_id": self.student_id, "knowledge_state": {},
                "as_of_time": None, "interaction_count": 0}

    def _load_history(self) -> list[dict]:
        if not self.history_path.exists():
            return []
        return [json.loads(x) for x in self.history_path.read_text("utf-8").splitlines() if x.strip()]

    def _load_vectors(self) -> list[dict]:
        if self.vector_path.exists():
            return json.loads(self.vector_path.read_text("utf-8"))
        return []

    def _load_interactions(self) -> list[dict]:
        """加载该生全部交互记录（数据集格式：user/item/timestamp/label/concepts）。"""
        if not self.interactions_path.exists():
            return []
        rows = []
        for line in self.interactions_path.read_text("utf-8").splitlines():
            if not line.strip():
                continue
            rows.append(json.loads(line))
        return rows

    def save_profile(self):
        self.profile["as_of_time"] = self.profile.get("as_of_time") or time.strftime("%Y-%m-%d %H:%M:%S")
        self.profile_path.write_text(json.dumps(self.profile, ensure_ascii=False, indent=1), "utf-8")

    # ── 中程：结构化画像 ──
    def set_profile(self, profile: dict):
        """写入（通常由 Analyst 生成/刷新）学生画像。"""
        self.profile["student_id"] = self.student_id
        self.profile["knowledge_state"] = profile.get("knowledge_state", self.profile.get("knowledge_state", {}))
        self.profile["learning_style"] = profile.get("learning_style", self.profile.get("learning_style", {}))
        self.profile["risk_factors"] = profile.get("risk_factors", self.profile.get("risk_factors", []))
        self.profile["recommended_next"] = profile.get("recommended_next", self.profile.get("recommended_next", []))
        self.profile["as_of_time"] = time.strftime("%Y-%m-%d %H:%M:%S")
        self.profile["interaction_count"] = self.profile.get("interaction_count", 0) + 1
        self.save_profile()

    def get_profile(self) -> dict:
        return self.profile

    # ── 短程：会话 + 滚动摘要 ──
    def add_turn(self, role: str, content: str, meta: dict | None = None):
        self.conv.append({"role": role, "content": content, "at": time.strftime("%Y-%m-%d %H:%M:%S"),
                          "meta": meta or {}})
        with self.history_path.open("a", encoding="utf-8") as f:
            f.write(json.dumps(self.conv[-1], ensure_ascii=False) + "\n")
        # 滚动摘要：保留最近 N 轮原文 + 一段由调用方生成的摘要
        if len(self.conv) > 60:
            self.conv = self.conv[-60:]

    def recent_conversation(self, n: int = 20) -> list[dict]:
        return self.conv[-n:]

    def summary(self, max_chars: int = 400) -> str:
        """返回结构化画像 + 最近对话要点（供 prompt 注入）。"""
        p = self.profile
        parts = [
            f"学生 {self.student_id}，已交互 {p.get('interaction_count', 0)} 次",
            f"知识点掌握: {json.dumps(p.get('knowledge_state', {}), ensure_ascii=False)[:max_chars]}",
        ]
        if p.get("risk_factors"):
            parts.append("风险: " + "; ".join(p["risk_factors"][:5]))
        if p.get("recommended_next"):
            parts.append("建议下一步: " + "; ".join(p["recommended_next"][:5]))
        return "\n".join(parts)

    # ── 长程：向量记忆 ──
    def remember(self, note: str, kind: str = "diagnosis"):
        """把一条长期记忆（诊断结论/已做题目/结论）嵌入并存库。"""
        if self.embed_fn is None:
            # 无嵌入时退化为关键词存库（仍可被搜索工具按文本召回）
            self.vectors.append({"id": len(self.vectors), "kind": kind, "text": note,
                                 "at": time.strftime("%Y-%m-%d %H:%M:%S"), "embedding": None})
        else:
            emb = self.embed_fn(note)
            self.vectors.append({"id": len(self.vectors), "kind": kind, "text": note,
                                 "at": time.strftime("%Y-%m-%d %H:%M:%S"), "embedding": emb})
        self.vector_path.write_text(json.dumps(self.vectors, ensure_ascii=False), "utf-8")

    def recall(self, query: str, k: int = 3) -> list[dict]:
        """按相似度（或退化关键词）召回相关记忆。"""
        if not self.vectors:
            return []
        if self.embed_fn and self.vectors[0].get("embedding"):
            import numpy as np
            qv = np.asarray(self.embed_fn(query))
            scored = []
            for v in self.vectors:
                ev = np.asarray(v["embedding"])
                denom = (np.linalg.norm(qv) * np.linalg.norm(ev) + 1e-9)
                scored.append((float(np.dot(qv, ev) / denom), v))
            scored.sort(reverse=True)
            return [{"kind": v["kind"], "text": v["text"], "at": v["at"]} for _, v in scored[:k]]
        # 退化：关键词匹配
        q = set(query.lower())
        hits = []
        for v in self.vectors:
            if q & set(v["text"].lower()):
                hits.append({"kind": v["kind"], "text": v["text"], "at": v["at"]})
        return hits[:k]

    def all(self) -> list[dict]:
        return self.vectors

    # ── 交互记录采集（数据集格式，供新学生 KT 预测的逐步累积历史）──
    def add_interaction(self, problem_id: str, item_idx: int | None, label: int,
                        timestamp: int | None = None, concepts: list | None = None,
                        in_bank: bool = False) -> dict:
        """把一次做题交互按数据集格式追加写入 interactions.jsonl。

        - item_idx: 内置数据集题目索引（0..N-1），可嵌入预测；用户题库题无索引传 None。
        - label: 1 正确 / 0 错误。
        - timestamp: 自增时间戳（数据集为秒级 int）；缺省用当前时间。
        - concepts: 该题知识点列表。
        逐步累积，供新注册/新节点学生在无数据集记录时也能做 KT 预测。
        """
        ts = timestamp if timestamp is not None else int(time.time())
        record = {
            "problem_id": problem_id,
            "item": item_idx,          # 数据集索引或 None（用户题库题）
            "label": int(label),
            "timestamp": int(ts),
            "concepts": [str(c) for c in (concepts or []) if str(c).strip()],
            "in_bank": bool(in_bank),
            "at": time.strftime("%Y-%m-%d %H:%M:%S"),
        }
        self.interactions.append(record)
        with self.interactions_path.open("a", encoding="utf-8") as f:
            f.write(json.dumps(record, ensure_ascii=False) + "\n")
        self.profile["interaction_count"] = self.profile.get("interaction_count", 0) + 1
        return record

    def recent_interactions(self, n: int = 40) -> list[dict]:
        """取最近 n 条交互记录（时间有序），供 KT 动态历史预测。"""
        return self.interactions[-n:]

    def all_interactions(self) -> list[dict]:
        return list(self.interactions)


if __name__ == "__main__":
    m = Memory("U_demo")
    m.set_profile({"knowledge_state": {"极限": {"mastery": 0.78}},
                   "risk_factors": ["函数连续性不牢"], "recommended_next": ["复习连续性"]})
    m.add_turn("user", "帮我预测一下这道极限题")
    m.add_turn("assistant", "这道题你做对概率较高。")
    m.remember("该生极限四则运算掌握熟练", "diagnosis")
    m.remember("最近三天学习强度下降", "risk")
    print("summary:\n", m.summary())
    print("recall('极限'):", m.recall("极限", 2))
    print("profile file:", m.profile_path.exists())
