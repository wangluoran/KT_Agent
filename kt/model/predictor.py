"""DySemKT 推理封装：加载权重、构造历史 batch、输出概率与 128 维学生状态向量。

设计原则（学生交互数据完全剥离）：
  - 模型权重 best.pt 自带题目语义特征表（buffer），题目侧资产随权重携带；
    可选从 data/question_features.npy 覆盖（存在时优先，便于替换题库特征）。
  - 运行时【不加载任何学生训练交互日志】：学生历史一律由调用方（Memory）以
    增量交互列表传入（predict_with_history），冷启动时历史为空、模型走空历史分支。
  - global_stats 由离线预计算产物 data/global_stats.npy 提供（题目侧统计，非交互日志），
    缺失时退化为中性值 [0.5, 0, 0]，模型对冷启动已能容错。
  - 模型【惰性加载】：进程启动不构建 DySemKT，首次预测时才加载权重并建模型。

依赖：系统 Python 已装 torch-cpu/numpy。
本文件保持无第三方网络调用，只做本地 CPU 推理。
"""
from __future__ import annotations

import json
from pathlib import Path
from typing import Optional

import numpy as np
import torch

from kt.paths import DATA, MODEL_DIR, SRC_DIR, CONTENT_DIR

MODEL = MODEL_DIR / "best.pt"


class KTPredictor:
    """知识追踪预测器——封装 DySemKT 的惰性加载与实时推理（无学生训练数据依赖）。"""

    def __init__(self, data_dir: Path = DATA, checkpoint: Path = MODEL,
                 bank_dir: Path | None = None) -> None:
        self.data_dir = Path(data_dir)
        self.checkpoint = Path(checkpoint)
        # 题库向量库目录：默认走全局内容库 data/content/bank
        self.bank_dir = Path(bank_dir) if bank_dir is not None else (CONTENT_DIR / "bank")

        # ── 题目侧资产（随权重/仓库交付，非交互日志）──
        self.question_context = json.loads((self.data_dir / "question_context.json").read_text("utf-8"))
        self.mappings = json.loads((self.data_dir / "mappings.json").read_text("utf-8"))
        self.problem_to_idx = {pid: i for i, pid in enumerate(self.mappings["items"])}
        # 题目文本：problem_id -> text
        self.question_text = {}
        txt_path = self.data_dir / "question_text.jsonl"
        if txt_path.exists():
            for line in txt_path.read_text("utf-8").splitlines():
                if not line.strip():
                    continue
                row = json.loads(line)
                self.question_text[row["problem_id"]] = row["text"]

        # ── 题目侧全局统计（离线预计算，缺失则中性占位）──
        self.global_stats = self._load_global_stats()
        self.n_builtin = len(self.question_context)
        self._meta = self._load_dataset_meta()

        # ── 题目语义特征表：优先 data/question_features.npy，否则用权重内 buffer ──
        self._feature_override: Optional[np.ndarray] = None
        feat_path = self.data_dir / "question_features.npy"
        if feat_path.exists():
            feat = np.load(feat_path).astype(np.float32)
            if len(feat) == self.n_builtin:
                self._feature_override = feat
        # 基准特征表：模型加载后确定（覆盖优先，否则取权重内 buffer）
        self._base_feat: Optional[np.ndarray] = self._feature_override

        # ── 模型：惰性加载（首次预测才构建）──
        self._model = None
        self.d_model: int | None = None
        self.history_length = 40
        self.feature_mode = "semantic"
        self.missing: list[str] = []

        # ── 题库向量库：用户题向量作为特征表的扩展行（merged index = 内置 N + 行号）──
        from .vectors import QuestionVectorStore  # noqa: E402
        self.vec_store = QuestionVectorStore(
            vec_path=self.bank_dir / "vectors.npy",
            meta_path=self.bank_dir / "vectors_meta.json",
        )
        self.full_features: Optional[np.ndarray] = None
        self.bank_to_full: dict[str, int] = {}
        self.full_to_bank: dict[int, str] = {}
        self._load_bank_vectors()

    # ── 题目侧统计 / 元数据 ──
    def _load_global_stats(self) -> np.ndarray:
        p = self.data_dir / "global_stats.npy"
        if p.exists():
            return np.load(p).astype(np.float32)
        n = len(self.question_context)
        return np.tile(np.array([0.5, 0.0, 0.0], dtype=np.float32), (n, 1))

    def _load_dataset_meta(self) -> dict:
        """题目侧元数据（不含任何学生交互）：num_items / max_timestamp 等。

        优先读取预计算 dataset_meta.json（含 max_timestamp）；缺失时用中性值，
        预测时 cutoff 由调用方按学生自身交互时间给出，不依赖数据集时间。
        """
        p = self.data_dir / "dataset_meta.json"
        if p.exists():
            try:
                return json.loads(p.read_text("utf-8"))
            except Exception:  # noqa: BLE001
                pass
        return {"num_items": self.n_builtin, "max_timestamp": 0}

    @property
    def max_timestamp(self) -> int:
        return int(self._meta.get("max_timestamp") or 0)

    # ── 惰性模型加载 ──
    @property
    def model(self):
        if self._model is None:
            self._ensure_model()
        return self._model

    def is_ready(self) -> bool:
        """模型是否已加载（供接口层判断是否需要冷启动提示）。"""
        return self._model is not None

    def _ensure_model(self) -> None:
        """首次预测时加载权重并构建 DySemKT（含合并题库向量后的特征表）。"""
        if self._model is not None:
            return
        import sys
        if str(SRC_DIR) not in sys.path:
            sys.path.insert(0, str(SRC_DIR))
        from dysemkt.model import DySemKT  # noqa: E402

        ckpt = torch.load(self.checkpoint, map_location="cpu", weights_only=True)
        cfg = ckpt["config"]
        self.d_model = cfg["d_model"]
        self.history_length = int(cfg.get("history_length", 40))
        self.feature_mode = cfg["feature_mode"]

        # 基准特征表：优先 data 覆盖，否则权重内 buffer
        base_feat = self._feature_override
        if base_feat is None:
            buf = ckpt["model"].get("question_features")
            if buf is None:
                raise RuntimeError("权重与 data/ 均无题目特征表（question_features）")
            base_feat = buf.detach().cpu().numpy().astype(np.float32)
        self._base_feat = base_feat
        self.n_builtin = len(base_feat)

        model = DySemKT(
            torch.from_numpy(base_feat),
            d_model=self.d_model,
            dropout=cfg.get("dropout", 0.1),
            max_history=self.history_length,
            feature_mode=self.feature_mode,
        )
        missing, _unexpected = model.load_state_dict(ckpt["model"], strict=False)
        # missing 仅 proj_k_id（id/hybrid 模式才用），semantic 模式下不使用，忽略。
        self.missing = missing
        model.eval()
        self._model = model
        # 模型就绪后重建合并特征表（含用户题向量行）并写入 buffer
        self._load_bank_vectors()

    # ── 题库向量库 / 合并特征表 ──
    def _load_bank_vectors(self) -> None:
        """读取题库向量库，构建合并特征表（内置 + 用户题）。

        merged index 规则：内置题保持 0..N-1 不变，用户题 = N + 向量行号。
        full_features 在模型就绪后写入模型 buffer。
        """
        self.vec_store.load()
        n = self.vec_store.count()
        base = self._base_feat  # 模型未就绪时为 None（由 _feature_override 提供或稍后从权重取）
        if n == 0:
            self.full_features = base
            self.bank_to_full = {}
            self.full_to_bank = {}
            self._bank_row_to_full = {}
        else:
            vecs = self.vec_store.vectors
            if base is None:
                # 基准特征表尚未确定（模型未加载且无 data 覆盖）：暂只存题库向量，
                # 待 _ensure_model 取得权重 buffer 后由 _load_bank_vectors 重新合并。
                self.full_features = None
            else:
                self.full_features = np.concatenate([base, vecs], axis=0).astype(np.float32)
            meta = self.vec_store.meta
            self.bank_to_full = {m["qid"]: self.n_builtin + i for i, m in enumerate(meta)}
            self.full_to_bank = {self.n_builtin + i: m["qid"] for i, m in enumerate(meta)}
            self._bank_row_to_full = {i: self.n_builtin + i for i, _ in enumerate(meta)}
        self._set_full_buffer()

    def refresh_bank_vectors(self) -> int:
        """题库向量库变化后重建合并表并刷新模型 buffer。返回当前用户题数。"""
        self.vec_store.load()
        self._load_bank_vectors()
        return self.vec_store.count()

    def _set_full_buffer(self) -> None:
        """把合并特征表整体替换到模型 buffer（buffer 可整体赋值，不能 resize_）。"""
        if self._model is None:
            return
        if self.full_features is None:
            return
        self._model.question_features = torch.from_numpy(np.asarray(self.full_features, dtype=np.float32))

    # 结构特征：内置题用 question_context，用户题从向量库 meta 取 concepts（无 exercise/course）
    def _item_ctx(self, full_idx: int) -> dict:
        if full_idx < self.n_builtin:
            return self.question_context[full_idx]
        meta = self.vec_store.meta
        row = full_idx - self.n_builtin
        if 0 <= row < len(meta):
            return {"concepts": list(meta[row].get("concepts") or []),
                    "exercise_id": None, "course_id": None, "problem_id": meta[row]["qid"]}
        raise KeyError(full_idx)

    def bank_index_for(self, qid: str) -> int | None:
        """用户题库题 → merged index；未向量化返回 None。"""
        return self.bank_to_full.get(qid)

    def is_bank_index(self, full_idx: int) -> bool:
        return full_idx >= self.n_builtin

    def _global_stats_for(self, full_idx: int, events: list[dict]) -> np.ndarray:
        """返回某题的 (avg_correct, log_attempts, avg_log_time) 三元组。

        内置题用预计算表；用户题（merged index）从提交的累计交互中实时统计，
        无记录时给中性值 [0.5, 0, 0]（模型对冷启动已能容错）。
        """
        if not self.is_bank_index(full_idx):
            if full_idx < len(self.global_stats):
                return self.global_stats[full_idx]
            return np.array([0.5, 0.0, 0.0], dtype=np.float32)
        matches = [h for h in events if h.get("item") == full_idx]
        if not matches:
            return np.array([0.5, 0.0, 0.0], dtype=np.float32)
        ok = sum(1 for h in matches if h.get("label"))
        count = len(matches)
        tss = [int(h.get("timestamp") or 0) for h in matches]
        span = (max(tss) - min(tss)) if count > 1 else 0
        return np.array([ok / count, float(np.log1p(count)) / 10.0,
                         float(np.log1p(span)) / 16.0], dtype=np.float32)

    # ── 预测：完全基于调用方提供的动态交互历史 ──
    def predict_with_history(self, history: list[dict], item_idx: int,
                             cutoff: Optional[int] = None) -> dict:
        """用调用方提供的动态交互历史做 KT 预测（冷启动 history 可为空）。

        history: 该生最近交互记录列表，每项 dict:{item(merged 索引), label, timestamp}，
                 时间递增。空列表表示新学生（模型走空历史/中性统计分支）。
        item_idx: 当前待预测题目的 merged 索引。
        cutoff: 预测"此刻"的时间戳；缺省取 history 中最大 timestamp + 1（无历史用当前时间），
                保证时间特征正确的衰减，不依赖任何数据集全局时间。
        """
        if cutoff is None:
            if history:
                cutoff = max(int(h.get("timestamp") or 0) for h in history) + 1
            else:
                import time
                cutoff = int(time.time())
        events = [h for h in history if h.get("item") is not None]
        events = events[-self.history_length:]
        batch = self._make_batch_from_items(events, item_idx, cutoff)
        return self._run_batch(batch, item_idx)

    def _run_batch(self, batch: dict, item_idx: int) -> dict:
        model = self.model
        with torch.no_grad():
            logit = model(batch)
            prob = float(torch.sigmoid(logit).item())
            Q = model._current_query(batch["item"])
            Q = Q.unsqueeze(1)
            student_state = model._student_tower(Q, batch).squeeze(0).numpy()
        return {
            "prob_correct": prob,
            "student_state": student_state,  # 128 维
            "history_count": int(batch["student_mask"].sum().item()),
            "self_history_count": int(batch["self_mask"].sum().item()),
            "item": int(item_idx),
            "problem_id": self.problem_id_for_index(item_idx),
        }

    def problem_id_for_index(self, full_idx: int) -> str:
        """merged index → 题目 id（内置题从 mappings，用户题从向量库 meta）。"""
        if full_idx < self.n_builtin:
            return self.mappings["items"][full_idx]
        return self.full_to_bank.get(full_idx, str(full_idx))

    def _make_batch_from_items(self, events: list[dict], current_item: int, cutoff: int) -> dict:
        """基于动态交互列表构建 batch。

        events: [{item, label, timestamp}]，时间递增，取最近 N 条（空表示冷启动）。
        """
        N = self.history_length
        n = len(events)
        items = np.asarray([int(e["item"]) for e in events], dtype=np.int64) if events else np.zeros(0, dtype=np.int64)
        labels = np.asarray([int(e["label"]) for e in events], dtype=np.int64) if events else np.zeros(0, dtype=np.int64)
        tss = np.asarray([int(e["timestamp"]) for e in events], dtype=np.int64) if events else np.zeros(0, dtype=np.int64)

        same_q = np.zeros(N, dtype=np.float32)
        same_ex = np.zeros(N, dtype=np.float32)
        overlap = np.zeros(N, dtype=np.float32)
        cur_ctx = self._item_ctx(current_item)
        cur_ex = cur_ctx.get("exercise_id")
        cur_concepts = {str(c) for c in (cur_ctx.get("concepts") or []) if str(c).strip()}
        for i in range(n):
            h_item = int(items[i])
            pos = N - n + i
            same_q[pos] = 1.0 if h_item == current_item else 0.0
            h_ctx = self._item_ctx(h_item)
            if cur_ex and h_ctx.get("exercise_id") == cur_ex:
                same_ex[pos] = 1.0
            h_concepts = {str(c) for c in (h_ctx.get("concepts") or []) if str(c).strip()}
            union = cur_concepts | h_concepts
            if union:
                overlap[pos] = len(cur_concepts & h_concepts) / len(union)

        # 学生塔 item/response
        student_item = np.full(N, -1, dtype=np.int64)
        student_response = np.zeros(N, dtype=np.int64)
        student_delta = np.zeros(N, dtype=np.float32)
        student_mask = np.zeros(N, dtype=bool)
        if n:
            start = N - n
            student_item[start:] = items
            student_response[start:] = labels
            student_delta[start:] = np.maximum(0, cutoff - tss).astype(np.float32)
            student_mask[start:] = True

        # 题目塔 self history（对该当前题的历史）
        self_events = [i for i in range(n) if int(items[i]) == current_item]
        self_response = np.zeros(N, dtype=np.int64)
        self_delta = np.zeros(N, dtype=np.float32)
        self_mask = np.zeros(N, dtype=bool)
        if self_events:
            start = N - len(self_events)
            self_response[start:] = np.asarray([labels[i] for i in self_events], dtype=np.int64)
            self_delta[start:] = np.maximum(0, cutoff - np.asarray([tss[i] for i in self_events])).astype(np.float32)
            self_mask[start:] = True

        batch = {
            "item": torch.tensor([current_item], dtype=torch.long),
            "label": torch.tensor([1.0]),
            "student_item": torch.from_numpy(student_item.clip(0)),
            "student_response": torch.from_numpy(student_response),
            "student_delta": torch.from_numpy(student_delta),
            "student_mask": torch.from_numpy(student_mask),
            "same_question": torch.from_numpy(same_q),
            "same_exercise": torch.from_numpy(same_ex),
            "concept_overlap": torch.from_numpy(overlap),
            "question_response": torch.zeros(N, dtype=torch.int64),
            "question_delta": torch.zeros(N),
            "question_mask": torch.zeros(N, dtype=torch.bool),
            "self_response": torch.from_numpy(self_response),
            "self_delta": torch.from_numpy(self_delta),
            "self_mask": torch.from_numpy(self_mask),
            "global_stats": torch.from_numpy(self._global_stats_for(current_item, events)),
        }
        for k, v in batch.items():
            if hasattr(v, "dim") and v.dim() == 1 and k not in ("item", "label"):
                batch[k] = v.unsqueeze(0)
        return batch

    def problem_id_to_idx(self, problem_id: str) -> int:
        return self.problem_to_idx[problem_id]

    def question_label(self, item_idx: int) -> str:
        return self.question_context[item_idx].get("concepts", [])

    def question_summary(self, item_idx: int) -> dict:
        pid = self.mappings["items"][item_idx]
        ctx = self.question_context[item_idx]
        return {
            "problem_id": pid,
            "text": self.question_text.get(pid, ""),
            "concepts": ctx.get("concepts", []),
            "exercise_id": ctx.get("exercise_id"),
            "cognitive_dimension": ctx.get("cognitive_dimension"),
            "knowledge_type": ctx.get("knowledge_type"),
            "course_id": ctx.get("course_id"),
        }


if __name__ == "__main__":
    kt = KTPredictor()
    # 冷启动冒烟测试：空历史预测（模型惰性加载）
    full_idx = kt.bank_index_for("__none__") or 5
    res = kt.predict_with_history([], 5)
    print("model_ready:", kt.is_ready())
    print("missing_keys:", kt.missing)
    print("prob_correct:", round(res["prob_correct"], 4))
    print("student_state dim:", res["student_state"].shape)
    print("history_count:", res["history_count"])
    print("question:", kt.question_summary(5)["text"][:120])
