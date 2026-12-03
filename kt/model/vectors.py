"""题库向量数据库（独立于内置只读数据集）。

用户头像的"一个单独的数据库存题目向量"：把用户题库的每一道题用 BGE-M3
嵌入成 1024 维、L2 归一化的向量，与题目文本/知识点一起持久化，供：
  - KT 模型把用户题当特征行送进去做数值预测（与内置题同语义空间）；
  - 知识图谱按"题（Q_*）--考察--> 知识点"关联。

持久化布局（data/bank/）：
  - vectors.npy        (M, 1024) float32，L2 归一化，行号即向量 id
  - vectors_meta.json  按行号顺序记录每道题 {qid, text, concepts, version}

本模块不落盘密钥；嵌入由调用方注入的 Embedder 实例完成。
"""
from __future__ import annotations

import json
from pathlib import Path

import numpy as np

from kt.paths import CONTENT_DIR

BANK_DIR = CONTENT_DIR / "bank"
VEC_PATH = BANK_DIR / "vectors.npy"
META_PATH = BANK_DIR / "vectors_meta.json"


class QuestionVectorStore:
    """题库题向量的读写与生成。行索引 == merged index 偏移（内置 N + 行号）。"""

    def __init__(self, vec_path: Path = VEC_PATH, meta_path: Path = META_PATH):
        self.vec_path = Path(vec_path)
        self.meta_path = Path(meta_path)
        self._vecs: np.ndarray | None = None
        self._meta: list[dict] = []

    # ── 读取 ──
    def load(self):
        if self.vec_path.exists():
            self._vecs = np.load(self.vec_path).astype(np.float32)
        else:
            self._vecs = None
        if self.meta_path.exists():
            self._meta = json.loads(self.meta_path.read_text("utf-8"))
        else:
            self._meta = []
        return self

    @property
    def vectors(self) -> np.ndarray:
        if self._vecs is None:
            self.load()
        return self._vecs

    @property
    def meta(self) -> list[dict]:
        if not self._meta:
            self.load()
        return self._meta

    def qid_to_row(self) -> dict[str, int]:
        return {m["qid"]: i for i, m in enumerate(self.meta)}

    def row_to_qid(self) -> dict[int, str]:
        return {i: m["qid"] for i, m in enumerate(self.meta)}

    def count(self) -> int:
        m = self.meta
        return len(m) if m else (0 if self._vecs is None else len(self._vecs))

    def get_concepts(self, qid: str) -> list[str]:
        for m in self.meta:
            if m["qid"] == qid:
                return list(m.get("concepts") or [])
        return []

    # ── 生成/刷新 ──
    def rebuild(self, questions: list[dict], embedder) -> dict:
        """对给定题库全体题目重算向量并写盘。

        只对文本非空、且（缓存未命中或强制）的题调用嵌入；已存在且文本/知识点未变的
        行直接沿用，避免每次重复调用端点。
        """
        # 已有映射：qid -> (row, text, concepts)，行号即 meta 顺序 == 向量行序
        old_meta = {m["qid"]: m for i, m in enumerate(self.meta)}
        old_vecs = {}
        if self._vecs is not None and self.meta:
            for i, m in enumerate(self.meta):
                if i < len(self._vecs):
                    old_vecs[m["qid"]] = self._vecs[i]
        new_rows: list[np.ndarray] = []
        new_meta: list[dict] = []
        reused = 0
        newly = 0
        failed: list[str] = []
        need_emb: list[tuple[int, dict]] = []
        for q in questions:
            qid = q.get("id")
            text = (q.get("text") or q.get("question") or "").strip()
            if not text:
                continue
            concepts = [str(c).strip() for c in (q.get("concepts") or []) if str(c).strip()]
            signature = {"text": text, "concepts": concepts}
            prev = old_meta.get(qid)
            if prev and prev.get("text") == text and prev.get("concepts") == concepts and qid in old_vecs:
                new_rows.append(old_vecs[qid])
                new_meta.append({"qid": qid, "text": text, "concepts": concepts, "version": prev.get("version", 1)})
                reused += 1
                continue
            # 需要新嵌入
            new_rows.append(None)  # type: ignore[list-item]
            new_meta.append({"qid": qid, "text": text, "concepts": concepts, "version": 1})
            need_emb.append((len(new_rows) - 1, q))

        # 批量嵌入
        if need_emb:
            texts = [q["text"] for _, q in need_emb]
            try:
                vecs = embedder.embed(texts)
                for (row_idx, _), v in zip(need_emb, vecs):
                    arr = np.asarray(v, dtype=np.float32)
                    n = float(np.linalg.norm(arr))
                    if n > 0:
                        arr = arr / n
                    new_rows[row_idx] = arr
                    newly += 1
            except Exception as e:  # noqa: BLE001
                # 嵌入失败：这些行标记失败并剔除
                for row_idx, q in need_emb:
                    failed.append(str(q["id"]))
                new_rows = [r for r in new_rows if r is not None]
                new_meta = [m for m in new_meta if m["qid"] not in failed]
                raise RuntimeError(f"嵌入用户题库失败: {str(e)[:200]}") from e

        # 剔除仍未嵌入成功的（None 兜底）
        final_meta, final_rows = [], []
        for m, r in zip(new_meta, new_rows):
            if r is None:
                failed.append(str(m["qid"]))
                continue
            final_meta.append(m)
            final_rows.append(r)
        if final_rows:
            arr = np.stack(final_rows).astype(np.float32)
            self.vec_path.parent.mkdir(parents=True, exist_ok=True)
            np.save(self.vec_path, arr)
            self.meta_path.write_text(json.dumps(final_meta, ensure_ascii=False), "utf-8")
            self._vecs = arr
            self._meta = final_meta
        else:
            # 空了：清空
            if self.vec_path.exists():
                self.vec_path.unlink()
            if self.meta_path.exists():
                self.meta_path.unlink()
            self._vecs = None
            self._meta = []
        return {"ok": True, "count": len(final_meta), "reused": reused,
                "newly_added": newly, "failed": failed[:10]}

    def clear(self) -> dict:
        for p in (self.vec_path, self.meta_path):
            if p.exists():
                p.unlink()
        self._vecs = None
        self._meta = []
        return {"ok": True, "count": 0}

    def status(self) -> dict:
        return {"count": self.count(), "dim": None if self.vectors is None else int(self.vectors.shape[1])}


if __name__ == "__main__":
    vs = QuestionVectorStore()
    vs.load()
    print("status:", vs.status())
