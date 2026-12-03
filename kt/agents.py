"""第三层 LLM 推理与生成层：Analyst / Predictor / Explainer / Chat 协同（CIKT 风格）。

组装来自 predictor / analytics / memory / knowledge_base / knowledge_graph 的上下文，
调用可配置的 LLM，产出：结构化学生画像、深度推理预测、面向学生/教师的解释与建议、
知识库引用式回答与对话式辅导。全部函数在 LLM 未配置时优雅降级（返回基于数值数据的本地结果）。
"""
from __future__ import annotations

import json
import time
from dataclasses import dataclass
from pathlib import Path

from kt.calculator import Calculator
from kt.core.config import ConfigStore, LLMClient
from kt.core.embedder import Embedder
from kt.core.memory import Memory
from kt.knowledge.bank import QuestionBank
from kt.knowledge.base import KnowledgeBase
from kt.knowledge.graph import KnowledgeGraph
from kt.model.analytics import Analytics
from kt.model.predictor import KTPredictor
from kt.paths import CONTENT_DIR, STUDENTS_DIR

ALPHA = 0.6  # P_final = α·P_DySemKT + (1-α)·P_LLM (可调)

ANALYST_SYS = (
    "你是教育数据分析师，负责从学生答题数据与状态向量生成结构化学生画像。"
    "输出必须是合法 JSON，字段：knowledge_state(知识点->{mastery,level,weak_sub_concepts,strong_sub_concepts}), "
    "learning_style(preferred_difficulty,forgetting_rate,hint_sensitivity), "
    "risk_factors(数组), recommended_next(数组)。只输出 JSON，不要多余文字。"
)

PREDICTOR_SYS = (
    "你是知识追踪预测器。根据学生画像、当前题目、相关历史与相似学生表现，判断该生能否做对当前题，"
    "先在思考里推理，最后输出一行 JSON：{\"prob\": 0.0-1.0, \"reason\": \"...\"}。"
    "prob 越接近 1 表示越可能做对。只输出该 JSON。"
)

EXPLAINER_STUDENT_SYS = (
    "你是耐心的辅导老师，用面向学生的话解释预测结果，给出具体学习建议。语气亲切，中文，简洁分段，不要 Markdown 语法。"
)
EXPLAINER_TEACHER_SYS = (
    "你是教研组老师，面向教师群体输出诊断报告要点与学生预警、教学建议。中文，条理清晰，简要。"
)


@dataclass
class Agent:
    """聚合所有子模块的智能体壳。

    内容库（bank/kb/graph）与模型资产全局共享（单例）；学生状态按 student_id
    私有存放于 data/students/<student_id>/。
    """

    predictor: KTPredictor
    analytics: Analytics
    memory: Memory | None = None
    kb: KnowledgeBase | None = None
    graph: KnowledgeGraph | None = None
    store: ConfigStore = None
    bank: QuestionBank | None = None

    @classmethod
    def build(cls, store: ConfigStore | None = None) -> "Agent":
        store = store or ConfigStore()
        bank_dir = CONTENT_DIR / "bank"
        pred = KTPredictor(bank_dir=bank_dir)
        ana = Analytics(predictor=pred)
        kb = KnowledgeBase(kb_dir=CONTENT_DIR / "kb")
        graph = KnowledgeGraph(out=CONTENT_DIR / "knowledge_graph.json")
        bank = QuestionBank(path=bank_dir / "questions.json")
        ag = cls(predictor=pred, analytics=ana, kb=kb, graph=graph, store=store, bank=bank)
        ag._sync_graph()
        # 启动/重建时按当前题库重同步向量库：剔除已删题的陈旧向量，使 count 与题库严格一致，
        # 并让预测器合并特征表与题库同步（否则判题会命中已删除题库题的残留 qid）。
        ag._after_bank_change()
        return ag

    def _sync_graph(self):
        """按【知识库 + 题库】重建知识图谱（不依赖内置数据集题目）。"""
        try:
            self.graph.rebuild_from_content(self.bank.list(), self.kb.list_chunks())
        except Exception as e:  # noqa: BLE001
            print(f"[agents] 图谱重建失败: {e}")

    def _vectorize_bank(self) -> dict:
        """为题库题目生成 bge-m3 向量（写入独立题库向量库），刷新 KT 合并特征表并同步图谱。

        未配置嵌入时返回提示；已配好则逐题嵌入，新增/变更题补向量，删掉的题移除。
        """
        if not self.store.emb_ready():
            return {"ok": False, "msg": "尚未配置嵌入模型（emb key）。请先在「模型设置」配置 Embedding Base URL / 模型。"}
        emb = self._embedder()
        if emb is None:
            return {"ok": False, "msg": "嵌入客户端不可用"}
        res = self.predictor.vec_store.rebuild(self.bank.list(), emb)
        self.predictor.refresh_bank_vectors()
        self._sync_graph()
        return res

    def _after_bank_change(self) -> dict:
        """题库增删改后调用：重同步图谱，并把题库向量并入 KT 合并特征表。

        - 图谱总是按【知识库 + 题库】重建（同步题→考察→概念 关联）。
        - 已配置嵌入时自动为新增/变更题补向量（复用未变题的缓存向量）；
          未配置时至少刷新合并表（已向量化的题仍可走 KT 数值预测），
          未向量化的新题会在预测时提示先向量化。
        """
        self._sync_graph()
        try:
            if self.store.emb_ready():
                self._vectorize_bank()
            else:
                self.predictor.refresh_bank_vectors()
        except Exception as e:  # noqa: BLE001
            print(f"[agents] 题库向量刷新失败: {e}")
            self.predictor.refresh_bank_vectors()
        return self.predictor.vec_store.status()

    # ── 客户端 ──
    def _client(self) -> LLMClient | None:
        if not self.store.configured():
            return None
        return LLMClient(self.store.data)

    def _llm_chat(self, messages, temperature=0.5, max_tokens=1600) -> str:
        """供分块/图谱抽取复用的纯调用。"""
        client = self._client()
        if client is None:
            raise RuntimeError("LLM 未配置")
        return client.chat(messages, temperature=temperature, max_tokens=max_tokens)

    def _embedder(self) -> Embedder | None:
        cfg = self.store.data
        if not self.store.emb_ready():
            return None
        return Embedder(cfg.emb_base_url, cfg.emb_model, cfg.emb_api_key)

    def _configure_runtime_ext(self):
        """把 embedder / llm 回调注入知识库与图谱（高级分块、向量、图谱抽取）。"""
        emb = self._embedder()
        if emb:
            self.kb.set_embedder(emb)

        def llm_fn(messages, **kw):
            return self._llm_chat(messages, **kw)

        if self._client() is not None:
            self.kb.set_llm(llm_fn)

    def _mem(self, student_id: str) -> Memory:
        if self.memory is None or self.memory.student_id != student_id:
            self.memory = Memory(student_id, mem_root=STUDENTS_DIR)
        return self.memory


    # ── 题目解析：优先用户题库，其次内置数据集 ──
    def resolve_question(self, problem_id: str) -> dict | None:
        q = self.bank.get(problem_id) if self.bank else None
        if q:
            q = dict(q)
            q["in_bank"] = True
            return q
        # 内置数据集参考
        try:
            item = self.predictor.problem_id_to_idx(problem_id)
        except KeyError:
            return None
        d = self.predictor.question_summary(item)
        d["in_bank"] = False
        return d

    # ── 题库自动入库：LLM 依据主题/文本生成题目并写入题库 ──
    def generate_questions(self, topic: str, count: int = 5, difficulty: float = 0.5,
                           base_text: str = "") -> dict:
        """Legacy bank endpoint: generate reviewed candidates, then explicitly publish."""
        from kt.question_gen import QuestionGenerator
        generator = QuestionGenerator(self)
        level = 1 if difficulty < 0.35 else 2 if difficulty < 0.55 else 3 if difficulty < 0.72 else 4
        batch = generator.review_batch({"concept": topic.strip(), "module": "", "level": level,
                                         "context": base_text[:4000]}, count)
        added = 0
        for item in batch["items"]:
            if item.get("status") == "verified":
                result = generator.publish_candidate(item["id"], actor="ai-review")
                added += result.get("added", 0)
        return {"ok": not batch["error"], "added": added, "generated": len(batch["items"]),
                "accepted": batch["accepted"], "harness_id": batch["harness_id"],
                "msg": batch["error"], "topic": topic}

    def _strip_json_arr(self, s: str) -> str:
        """从模型输出中抽取 JSON 数组片段。"""
        s = s.strip()
        if s.startswith("```"):
            s = "\n".join(s.splitlines()[1:])
            if s.endswith("```"):
                s = s[:-3]
        i, j = s.find("["), s.rfind("]")
        if i >= 0 and j >= i:
            return s[i:j + 1]
        return s

    # ── 1. 分析师：生成/刷新学生画像（完全基于该生增量交互记录）──
    def analyst(self, student_id: str, problem_id: str | None = None) -> dict:
        """生成某学生画像：唯一数据来源是该生 Memory 累积的增量交互记录。

        不再有"输入 id 即命中训练数据集历史"的路径；未产生交互的学生返回友好提示。
        """
        mem = self._mem(student_id)
        stats = self.analytics.student_profile(mem.all_interactions(), student_id)
        if "error" in stats:
            return {"error": stats["error"], "from": "local-stats", "user_id": student_id}
        client = self._client()
        if client is None:
            # 无 LLM：退化为统计画像（结构化，够前端展示）
            return {
                "from": "local-stats", "user_id": student_id,
                "knowledge_state": {},
                "weak": stats["weak_concepts"], "strong": stats["strong_concepts"],
                "accuracy": stats["accuracy"], "answered": stats["total_answered"],
                "risk_factors": [],
                "recommended_next": [],
                "note": "当前未配置 LLM，展示统计画像；配置 API 模型后可生成自然语言画像。",
            }
        weak = ", ".join(f"{w['concept']}({w['mastery']})" for w in stats["weak_concepts"][:6])
        strong = ", ".join(f"{s['concept']}" for s in stats["strong_concepts"][:6])
        context = (
            f"学生答题统计：共答题{stats['total_answered']}道，正确率{stats['accuracy']}，"
            f"近30天日均答题{stats['recent_intensity_per_day']}道\n"
            f"薄弱知识点：{weak}\n掌握较好：{strong}"
        )
        prompt = [{"role": "system", "content": ANALYST_SYS},
                  {"role": "user", "content": f"根据以下数据生成学生画像 JSON：\n{context}"}]
        try:
            out = client.chat(prompt, temperature=0.3, response_format={"type": "json_object"})
            profile = json.loads(self._strip_json(out))
            mem.set_profile(profile)
            return {"from": "llm", "user_id": student_id, **profile,
                    "answered": stats["total_answered"], "accuracy": stats["accuracy"],
                    "weak": stats["weak_concepts"], "strong": stats["strong_concepts"]}
        except Exception as e:  # noqa: BLE001
            return {"from": "local-stats", "user_id": student_id, "llm_error": str(e),
                    "weak": stats["weak_concepts"], "strong": stats["strong_concepts"],
                    "accuracy": stats["accuracy"], "answered": stats["total_answered"]}

    # ── 学生画像：统一入口（一律基于增量交互记录）──
    def analyst_student(self, student_id: str) -> dict:
        """生成某学生画像（统一走其增量交互记录路径）。"""
        return self.analyst(student_id)

    def _portrait_from_memory(self, student_id: str) -> dict:
        """兼容入口：按 Memory 累积的交互记录抽象画像（等价 analyst）。"""
        return self.analyst(student_id)

    @staticmethod
    def _vec_summary(v) -> str:
        try:
            import numpy as np
            v = np.asarray(v)
            return f"norm={float(np.linalg.norm(v)):.2f}, mean={float(v.mean()):.3f}, std={float(v.std()):.3f}"
        except Exception:  # noqa: BLE001
            return "n/a"

    # ── 1.5 可信度感知融合：跨学科门控 + 模型分歧校准 ──
    @staticmethod
    def _fuse(p_dy: float, p_llm: float, relevance: float) -> tuple:
        """融合 DySemKT 数值基线 P_DySemKT 与 LLM 深度推理 P_LLM。

        relevance ∈ [0,1]：当前题与该生历史作答的概念相关性。
        - 相关性越低，DySemKT 的跨学科外推越没有语义支撑 → 数值基线权重 alpha
          按比例下调（rel=0 时退化为纯 LLM，避免用物理历史硬推数据结构题）。
        - disagreement = |P_DySemKT - P_LLM|；两模型分歧越大，输出越不可靠，
          confidence 越低。返回 (p_final, alpha, disagreement, confidence)。
        """
        rel = max(0.0, min(1.0, float(relevance)))
        alpha = ALPHA * rel
        disagreement = abs(float(p_dy) - float(p_llm))
        p_final = alpha * p_dy + (1 - alpha) * p_llm
        confidence = max(0.0, 1.0 - disagreement) * (0.4 + 0.6 * rel)
        return round(p_final, 4), round(alpha, 4), round(disagreement, 4), round(confidence, 4)

    def _relevance(self, item_idx: int, hist_items: list) -> float:
        """当前题与该生历史题目的概念最大 Jaccard 重叠，∈[0,1]。

        历史为空、当前题无知识点、或历史索引越界时返回 0；同科同概念题目相关性高，
        跨学科题目相关性低，用于决定 DySemKT 数值外推是否可信。
        """
        try:
            cur_concepts = {str(c) for c in (self.predictor._item_ctx(item_idx).get("concepts") or []) if str(c).strip()}
        except Exception:  # noqa: BLE001
            return 0.0
        if not cur_concepts:
            return 0.0
        best = 0.0
        for h_it in hist_items:
            try:
                h_concepts = {str(c) for c in (self.predictor._item_ctx(int(h_it)).get("concepts") or []) if str(c).strip()}
            except Exception:  # noqa: BLE001
                continue
            if not h_concepts:
                continue
            union = cur_concepts | h_concepts
            best = max(best, len(cur_concepts & h_concepts) / len(union))
            if best >= 1.0:
                break
        return round(float(best), 3)

    # ── 2. 预测器：统一入口（完全基于该生增量交互记录）──
    def predict(self, student_id: str, problem_id: str) -> dict:
        """兼容入口：等价 predict_student（历史一律来自该生增量交互）。"""
        return self.predict_student(student_id, problem_id)

    def predict_student(self, student_id: str, problem_id: str, allow_llm: bool = True) -> dict:
        """预测某学生对某题的做对概率。

        数据来源只有该生 Memory 累积的增量交互（冷启动为空）：
        - 题目是内置题（semantic 特征表内）或用户题库题（已向量化）→ 走 DySemKT
          数值路径（predict_with_history），可融合 LLM；
        - 无任何交互记录 → 冷启动，用空历史喂模型（不再读训练数据集历史）。
        - 用户题库题未向量化且无 LLM → 返回友好提示。
        allow_llm=False 时强制纯数值路径（用于批量推荐，避免逐个候选调用 LLM）。
        """
        # 题目解析：内置题优先，其次用户题库题
        try:
            item_idx = self.predictor.problem_id_to_idx(problem_id)
            is_dataset_q = True
        except KeyError:
            item_idx, is_dataset_q = None, False

        mem = self._mem(student_id)
        hist = mem.recent_interactions(self.predictor.history_length)
        events = [h for h in hist if h.get("item") is not None]
        client = self._client() if allow_llm else None

        # ── 内置题 ──
        if is_dataset_q:
            base = self.predictor.predict_with_history(events, item_idx)
            p_dy = base["prob_correct"]
            q = self.predictor.question_summary(item_idx)
            dyn = base["history_count"]
            if client is None:
                rel = self._relevance(item_idx, [int(h["item"]) for h in events])
                reason = (f"基于该生最近 {dyn} 条交互记录的 DySemKT 预测"
                          if dyn else "该生暂无交互记录，冷启动 DySemKT 预测")
                return {"prob": round(p_dy, 4), "p_dy": round(p_dy, 4), "alpha": ALPHA,
                        "reason": reason + "（当前未配置 LLM，仅数值路径）。",
                        "question": q, "path": "dynamic-numeric", "dynamic_history": dyn,
                        "relevance": rel}
            profile = mem.summary()
            graph_ctx = self.graph.subgraph_for_question(problem_id, depth=1)
            context = (
                f"【DySemKT 数值基线】P={p_dy:.3f}（基于该生最近 {dyn} 条交互）\n"
                f"【学生画像】{profile}\n"
                f"【当前题目】{q['text'][:200]}\n考察知识点: {q['concepts']}\n"
                f"【知识子图】{json.dumps(graph_ctx['nodes'][:8], ensure_ascii=False)[:300]}\n"
            )
            p_llm, reason = self._llm_prob(client, context, p_dy)
            rel = self._relevance(item_idx, [int(h["item"]) for h in events])
            p_final, alpha, disagreement, confidence = self._fuse(p_dy, p_llm, rel)
            return {"prob": p_final, "p_dy": round(p_dy, 4), "p_llm": round(p_llm, 4),
                    "alpha": alpha, "reason": reason, "question": q, "path": "dynamic-hybrid",
                    "dynamic_history": dyn, "relevance": rel,
                    "disagreement": disagreement, "confidence": confidence}

        # ── 用户题库题：有向量走 KT 数值预测（可融合 LLM），否则 LLM 估 ──
        q = self.resolve_question(problem_id)
        if not q:
            return {"error": f"未找到题目 {problem_id}", "path": "unknown"}
        full_idx = self.predictor.bank_index_for(problem_id)
        if full_idx is not None:
            base = self.predictor.predict_with_history(events, full_idx)
            p_dy = base["prob_correct"]
            dyn = base["history_count"]
            rel = self._relevance(full_idx, [int(h["item"]) for h in events])
            if client is None:
                return {"prob": round(p_dy, 4), "p_dy": round(p_dy, 4), "alpha": ALPHA,
                        "reason": f"用户题库题（已向量化，与内置题同语义空间）经 DySemKT 数值预测"
                                  f"（基于该生最近 {dyn} 条交互；当前未配置 LLM，仅数值路径）。",
                        "question": q, "path": "bank-numeric", "dynamic_history": dyn,
                        "vectorized": True, "relevance": rel}
            profile = mem.summary()
            graph_ctx = self.graph.subgraph_for_question(problem_id, depth=1)
            context = (
                f"【DySemKT 数值基线】P={p_dy:.3f}（题已向量化，基于最近 {dyn} 条交互）\n"
                f"【学生画像】{profile}\n"
                f"【当前题目】{(q.get('text') or '')[:200]}\n考察知识点: {q.get('concepts', [])}\n"
                f"【知识子图】{json.dumps(graph_ctx['nodes'][:8], ensure_ascii=False)[:300]}\n"
            )
            p_llm, reason = self._llm_prob(client, context, p_dy)
            p_final, alpha, disagreement, confidence = self._fuse(p_dy, p_llm, rel)
            return {"prob": p_final, "p_dy": round(p_dy, 4), "p_llm": round(p_llm, 4),
                    "alpha": alpha, "reason": reason, "question": q, "path": "bank-hybrid",
                    "dynamic_history": dyn, "vectorized": True, "relevance": rel,
                    "disagreement": disagreement, "confidence": confidence}

        # ── 用户题库题（未向量化，需配置 LLM 才能估）──
        if client is None:
            return {"error": "该题库题尚未向量化，且未配置 LLM，无法预估。请先在「模型设置」配置嵌入并到题库点「向量化」。",
                    "path": "llm-unconfigured", "question": q, "vectorized": False}
        concepts = q.get("concepts") or []
        profile = mem.summary()
        acc = sum(1 for h in hist if h.get("label")) / len(hist) if hist else 0.5
        ctx = self.graph.concept_context(concepts[0]) if concepts else {"prerequisites": []}
        prompt = [{"role": "system", "content":
                   '你是学习难度评估器。判断给定学生做某题的"正确概率"，只输出一行 JSON {"prob":0-1}。'},
                  {"role": "user", "content":
                   f"学生画像：{profile}\n总体正确率 {acc:.2f}，\n前置知识 {[c['concept'] for c in ctx['prerequisites']][:4]}，\n题目: {(q.get('text') or '')[:160]}\n请估 prob。"}]
        try:
            raw = client.chat(prompt, temperature=0.2, max_tokens=800, response_format={"type": "json_object"})
            data = json.loads(self._strip_json(raw)) if (raw or "").strip() else {}
            p_llm = float(data.get("prob", 0.5))
            return {"prob": round(p_llm, 4), "p_llm": round(p_llm, 4), "alpha": ALPHA,
                    "reason": "用户题库题未向量化，基于画像+图谱的 LLM 预估。",
                    "question": q, "path": "llm-bank", "vectorized": False}
        except Exception as e:  # noqa: BLE001
            return {"error": f"LLM 预估失败（可改用已向量化的题走数值路径）: {str(e)[:150]}",
                    "path": "llm-error", "question": q}

    def _llm_prob(self, client, context: str, fallback: float) -> tuple[float, str]:
        """让 LLM 深度推理做对概率，失败时回退数值基线。返回 (p_llm, reason)。"""
        prompt = [{"role": "system", "content": PREDICTOR_SYS},
                  {"role": "user", "content": context + "\n请预测并输出 JSON。"}]
        try:
            out = client.chat(prompt, temperature=0.2, response_format={"type": "json_object"})
            parsed = json.loads(self._strip_json(out))
            return float(parsed.get("prob", fallback)), parsed.get("reason", "")
        except Exception as e:  # noqa: BLE001
            return fallback, f"LLM 深度推理失败，回退数值预测: {str(e)[:100]}"

    def record_interaction(self, student_id: str, problem_id: str, correct: bool) -> dict:
        """记录一次作答交互到 Memory 的 interactions.jsonl（数据集格式）。"""
        correct = bool(correct)
        # 解析题目
        item_idx = None
        in_bank = False
        concepts = []
        q = self.resolve_question(problem_id)
        if q:
            concepts = list(q.get("concepts") or [])
            in_bank = q.get("in_bank", False)
        try:
            item_idx = self.predictor.problem_id_to_idx(problem_id)
        except KeyError:
            # 内置题无此 id → 可能是用户题库题：有向量则记 merged index（供 KT 数值预测）
            item_idx = self.predictor.bank_index_for(problem_id)
        mem = self._mem(student_id)
        # 时间戳：比该生最近一条交互大 1，保证严格递增（与数据集约定一致）
        last_ts = mem.interactions[-1]["timestamp"] if mem.interactions else 0
        ts = max(int(time.time()), last_ts + 1)
        rec = mem.add_interaction(problem_id, item_idx, 1 if correct else 0, ts, concepts, in_bank)
        return {"ok": True, "interaction": rec, "count": len(mem.interactions)}

    # ── 3. 解释器 ──
    def explain(self, role: str, prediction: dict) -> str:
        client = self._client()
        if client is None:
            prob = prediction.get("prob", 0.5)
            return (f"预测该生做对概率约 {prob:.2f}。"
                    + ("该知识点掌握较好，可挑战进阶题。" if prob > 0.7
                       else "该知识点存在薄弱环节，建议先复习相关概念再做。"))
        sys = EXPLAINER_STUDENT_SYS if role == "student" else EXPLAINER_TEACHER_SYS
        q = prediction.get("question", {})
        context = (
            f"题目: {q.get('text','')[:200]}\n知识点: {q.get('concepts',[])}\n"
            f"预测: {prediction.get('prob')}\n理由: {prediction.get('reason','')}"
        )
        prompt = [{"role": "system", "content": sys},
                  {"role": "user", "content": f"为{'学生' if role=='student' else '教师'}写解释与建议：\n{context}"}]
        try:
            return client.chat(prompt, temperature=0.6, max_tokens=800)
        except Exception as e:  # noqa: BLE001
            return f"(LLM 解释失败: {e})"

    # ── 4. 对话式辅导 ──
    def tutor(self, student_id: str, question: str, history: list | None = None) -> object:
        """流式对话。yield 事件: {"type":"delta","text":...} 或 {"type":"sources":...} 或 {"type":"error":...}。"""
        mem = self._mem(student_id)
        client = self._client()
        if client is None:
            yield {"type": "error",
                   "text": "尚未配置 API 模型。请到「模型设置」填写 Provider / Base URL / API Key / 模型名后重试。"}
            return
        # 工具调用式检索：知识库 + 图谱 + 记忆 + 计算器
        kb_ctx = self.kb.context(question, 4) if self.kb else ""
        # 图谱上下文：检索与问题相关的知识点结构（前置/后续/相关 + 题库题），兑现系统提示中所称的"知识图谱"
        graph_ctx = self._graph_context_for(question)
        graph_block = f"\n\n{graph_ctx}" if graph_ctx else ""
        sys = ("你是知识追踪辅导助手。依据检索到的知识库片段、学生画像与知识图谱回答问题，"
               "可结合做题建议；引用片段用 [n] 标注（知识库）。中文，分段，不要 Markdown。")
        user = f"学生画像：{mem.summary()}\n\n[知识库片段]\n{kb_ctx}{graph_block}\n\n问题：{question}"
        messages = [{"role": "system", "content": sys}]
        for h in (history or [])[-10:]:
            messages.append({"role": h.get("role", "user"), "content": h.get("content", "")})
        messages.append({"role": "user", "content": user})
        # 若与数学计算相关，先尝试本地计算器辅助
        calc_note = ""
        if any(k in question for k in ("lim", "积分", "求导", "导数", "=", "计算", "解方")):
            from kt.calculator import Calculator
            res = Calculator().evaluate(question)
            if res.get("ok"):
                calc_note = f"\n[内置计算器结果] {question} = {res.get('value')}"
                user += calc_note
                messages[-1]["content"] = user
        try:
            acc = ""
            for delta in client.chat_stream(messages, temperature=0.7):
                acc += delta
                yield {"type": "delta", "text": delta}
            mem.add_turn("user", question)
            mem.add_turn("assistant", acc)
            mem.remember(f"学生问: {question}\n回答要点: {acc[:120]}", "conversation")
            yield {"type": "sources", "sources": self.kb.stats().get("chunks", 0) if self.kb else 0}
        except Exception as e:  # noqa: BLE001
            yield {"type": "error", "text": f"对话失败: {str(e)[:200]}"}

    @staticmethod
    def _classify_topic(q: str) -> str:
        for k in ("极限", "导数", "微分", "积分", "树", "图", "链表", "栈", "队列", "排序", "AVL"):
            if k in q:
                return k
        return "通用"

    def _graph_context_for(self, question: str) -> str:
        """从知识图谱检索与问题相关的知识点结构上下文（前置/后续/相关知识点 + 相关题库题），
        拼入对话上下文供辅导助手使用；图谱无匹配节点则返回空串。"""
        if not getattr(self, "graph", None):
            return ""
        q = question or ""
        cands = []
        for nid, n in self.graph.nodes.items():
            if n.get("type") == "concept":
                lab = str(n.get("label") or nid)
                if lab and lab in q:
                    cands.append((len(lab), lab))
        concept = max(cands)[1] if cands else None
        if concept is None:
            topic = self._classify_topic(q)
            concept = topic if topic in self.graph.nodes else None
        if concept is None:
            return ""
        ctx = self.graph.concept_context(concept)
        parts = []
        if ctx.get("prerequisites"):
            parts.append("前置知识: " + "、".join(str(c["concept"]) for c in ctx["prerequisites"]))
        if ctx.get("successors"):
            parts.append("后续知识: " + "、".join(str(c["concept"]) for c in ctx["successors"]))
        if ctx.get("related"):
            parts.append("相关知识点: " + "、".join(str(c["concept"]) for c in ctx["related"]))
        if ctx.get("question_ids"):
            parts.append("相关题库题: " + "、".join(str(x) for x in ctx["question_ids"]))
        if not parts:
            return ""
        return f"[知识图谱] 主题「{concept}」：" + "；".join(parts)

    def _strip_json(self, s: str) -> str:
        s = s.strip()
        if s.startswith("```"):
            s = "\n".join(s.splitlines()[1:])
            if s.endswith("```"):
                s = s[:-3]
        i, j = s.find("{"), s.rfind("}")
        return s[i:j + 1] if i >= 0 and j >= i else s

    # ── 图谱驱动的查询链：图谱前后继 → 知识库片段 → 相关习题 ──
    def graph_query_chain(self, concept: str) -> dict:
        """先查图谱中该知识点的先/后验知识与相关知识点，再取知识库片段与相关题。"""
        ctx = self.graph.concept_context(concept)
        kb_hits = self.kb.search(concept, k=3) if self.kb else []
        bank_hits = self.bank.search(concept, k=3) if self.bank else []
        # 直接考察该知识点的【用户题库】题（concept_context.question_ids）
        rel_qids = list(ctx.get("question_ids") or [])
        # 图谱上相关/前后继知识点对应的【用户题库】题
        for c in (ctx["prerequisites"] + ctx["related"])[:6]:
            rel_qids += self.graph.related_questions(c["concept"], k=4)
        rel_qids = list(dict.fromkeys(rel_qids))[:10]
        return {
            "concept": concept,
            "prerequisites": ctx["prerequisites"],
            "successors": ctx["successors"],
            "related_concepts": ctx["related"],
            "kb_context": [{"source": h.get("source"), "heading": h.get("heading"), "text": h.get("text", "")[:200], "score": h.get("_score")} for h in kb_hits],
            "related_questions": rel_qids,
            "bank_hits": [{"id": h.get("id"), "text": h.get("text", "")[:120], "concepts": h.get("concepts", [])} for h in bank_hits],
        }

    # ── 难度感知推荐（最近发展区）──
    def recommend_student(self, student_id: str, top_k: int = 5) -> dict:
        """难度感知推荐（最近发展区），目标为用户题库题（图谱由知识库+题库生成）。

        统一处理：取薄弱知识点（一律按该生增量交互记录），从图谱找"考察"该知识点的
        题库题 + 题库中同知识点题，逐个用 predict_student 估正确率，落在 [0.5, 0.8] 的入选。
        """
        mem = self._mem(student_id)
        hist = mem.recent_interactions(self.predictor.history_length)

        # 薄弱知识点（完全基于该生增量交互记录）
        from collections import defaultdict
        concept_stats = defaultdict(lambda: [0, 0])
        for h in hist:
            for c in (h.get("concepts") or []):
                c = str(c).strip()
                if c:
                    concept_stats[c][0] += 1 if h.get("label") else 0
                    concept_stats[c][1] += 1
        weak = [{"concept": c, "mastery": round(ok / tot, 3), "attempts": tot}
                for c, (ok, tot) in concept_stats.items() if tot and ok / tot < 0.6]
        weak.sort(key=lambda x: x["mastery"])
        if not weak:
            return {"user_id": student_id, "recommendations": [], "weak_concepts": weak,
                    "note": "暂无薄弱知识点（先多完成几道题，系统会累积交互并识别薄弱点）"}

        done = {str(h.get("problem_id")) for h in hist}
        # 候选：薄弱知识点相关的题库题（图谱 "考察" 边）+ 题库中同知识点题
        candidates = []  # (problem_id, concepts, text)
        seen = set()
        for w in weak[:8]:
            for pid in self.graph.related_questions(w["concept"], k=6):
                if pid not in seen and pid not in done:
                    seen.add(pid)
                    text = (self.bank.get(pid) or {}).get("text", "") if self.bank else ""
                    candidates.append((pid, [w["concept"]], text))
        if self.bank:
            for q in self.bank.questions:
                qid = q.get("id")
                if qid in done or qid in seen:
                    continue
                cons = set(q.get("concepts") or []) & {w["concept"] for w in weak}
                if cons:
                    candidates.append((qid, list(cons), q.get("text", "")))
        if not candidates:
            return {"user_id": student_id, "recommendations": [], "weak_concepts": weak,
                    "note": "暂无最近发展区内的候选题（先多积累几道作答）"}
        scored = []
        for pid, cons, text in candidates[:40]:
            p = self.predict_student(student_id, pid, allow_llm=False)
            pv = p.get("prob")
            if pv is None:
                continue
            band = 0.5 <= pv <= 0.8
            scored.append({"problem_id": pid, "concepts": cons, "text": text[:160],
                           "p_acc": round(pv, 3), "in_band": band, "err": round(abs(pv - 0.65), 3),
                           "difficulty": round(1 - pv, 2),
                           "vectorized": bool(p.get("vectorized", False))})
        scored.sort(key=lambda x: (not x["in_band"], x["err"]))
        kept = []
        for x in scored:
            if len(kept) >= top_k:
                break
            if x["in_band"] or len(kept) < max(top_k // 2, 1):
                kept.append(x)
        return {"user_id": student_id, "recommendations": kept, "weak_concepts": weak,
                "strategy": "最近发展区: 0.5 ≤ 预测正确率 ≤ 0.8（用户题库题，KT+图谱）"}

    def recommend_strategic(self, student_id: str, top_k: int = 5) -> dict:
        """兼容入口：路由到统一推荐（按 student_id 字符串调用）。"""
        return self.recommend_student(student_id, top_k)


if __name__ == "__main__":
    ag = Agent.build()
    # 冷启动学生（无任何交互）：画像应给出友好提示，预测走空历史
    p = ag.analyst("U_demo")
    print("analyst:", json.dumps({k: v for k, v in p.items() if k not in ("weak", "strong")}, ensure_ascii=False)[:260])
    pid = ag.predictor.mappings["items"][0]
    pred = ag.predict("U_demo", pid)
    print("predict:", json.dumps(pred, ensure_ascii=False)[:300])
    print("explain(student):", ag.explain("student", pred)[:150])
