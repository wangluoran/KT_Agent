"""知识图谱：根据【知识库 + 题库】生成，支持检索、学习路径规划与 LLM 关系抽取。

不再依赖内置数据集题目（MOOCRadar 的 Pm_* 已从应用图谱中移除）：
  - 概念节点：来源 = 题库题目的 concepts + 知识库章节标题 + LLM 抽取的关系端点
  - 题目节点：来源 = 用户题库（Q_*），经 --考察--> 连到其知识点
  - 概念间关系：同一题内共现、同一知识库来源共现、LLM 抽取（前置/后续/包含/相似/举例）
  - LLM 抽取的三元组单独存为 manual_edges，重建图谱时并入，幂等不重复。

输出 data/knowledge_graph.json：{nodes, edges, manual_edges, concept_counts, stats}
供 Graph RAG 检索、学习路径、查询链（先验后验 → 知识库+题库）使用。
"""
from __future__ import annotations

import json
import math
from collections import Counter, defaultdict
from kt.storage import StatePath as Path
from kt.storage import StorageUnavailable

from kt.paths import CONTENT_DIR

OUT = CONTENT_DIR / "knowledge_graph.json"


class KnowledgeGraph:
    """轻量内存图 + JSON 持久化。"""

    def __init__(self, data_dir: Path = CONTENT_DIR, out: Path = OUT, rebuild: bool = False):
        self.data_dir = Path(data_dir)
        self.out = Path(out)
        self.nodes: dict[str, dict] = {}
        self.edges: list[dict] = []
        self.adj: defaultdict[str, list[dict]] = defaultdict(list)
        self.manual_edges: list[dict] = []   # LLM 抽取的关系，重建时保留
        self.concept_counts: Counter = Counter()
        if self.out.exists() and not rebuild:
            g = json.loads(self.out.read_text("utf-8"))
            self.nodes = {n["id"]: n for n in g.get("nodes", [])}
            self.edges = g.get("edges", [])
            self.manual_edges = g.get("manual_edges", [])
            self.concept_counts = Counter(g.get("concept_counts", {}))
            self._rebuild_adj()

    # ── 内部 ──
    def _rebuild_adj(self) -> None:
        self.adj = defaultdict(list)
        for e in self.edges:
            self.adj[e["source"]].append(e)

    def _new(self) -> None:
        self.nodes = {}
        self.edges = []
        self.adj = defaultdict(list)
        self.concept_counts = Counter()

    def _add_node(self, nid: str, ntype: str, label: str, **attrs) -> None:
        if nid not in self.nodes:
            self.nodes[nid] = {"id": nid, "type": ntype, "label": label, **attrs}
        else:
            for k, v in attrs.items():
                self.nodes[nid].setdefault(k, v)

    def _add_edge(self, s: str, t: str, rel: str, weight: float = 1.0) -> None:
        # 幂等：同一 (source,target,rel) 不重复添加
        for e in self.edges:
            if e["source"] == s and e["target"] == t and e["rel"] == rel:
                return
        e = {"source": s, "target": t, "rel": rel, "weight": round(float(weight), 4)}
        self.edges.append(e)
        self.adj[s].append(e)

    # ── 从「知识库 + 题库」构建 ──
    def rebuild_from_content(self, bank_questions: list[dict], kb_chunks: list[dict]) -> None:
        """核心构建：清空重建，来源为 题库 + 知识库 + 既有 LLM 关系（manual_edges）。

        - 概念节点：题库 concepts + 知识库文档标题(作为主题) + manual_edges 端点
        - 题目节点：题库 Q_*，--考察--> 其概念
        - 共现边：同一题内概念全连接；同一知识库来源内概念全连接（粗粒度"相似/相邻"）
        """
        self._new()
        # 1) 题库 → 概念节点 + 题目节点 + 考察边 + 题内共现
        for q in bank_questions:
            qid = str(q.get("id") or "")
            text = (q.get("text") or q.get("question") or "")
            if not qid:
                continue
            concepts = [str(c).strip() for c in (q.get("concepts") or []) if str(c).strip()]
            cons = [c for c in concepts if c]
            for c in cons:
                self._add_node(c, "concept", c)
            self._add_node(qid, "question", f"题目 {text[:24]}" if text else f"题目 {qid}")
            for c in cons:
                self._add_edge(qid, c, "考察", 1.0)
            # 题内概念共现
            for i in range(len(cons)):
                for j in range(i + 1, len(cons)):
                    self.concept_counts[(cons[i], cons[j])] += 1

        # 2) 知识库 → 章节标题作概念主题 + 同源共现
        #    以每个文档(source)为单位：该文档内出现的题库概念 / 标题，视为同源共现
        sources: dict[str, list[str]] = defaultdict(list)
        kb_concepts = {str(c) for q in bank_questions for c in (q.get("concepts") or [])}
        for chunk in kb_chunks:
            src = str(chunk.get("source") or "")
            heading = str(chunk.get("heading") or "").strip()
            if heading:
                # 标题作为概念主题节点
                self._add_node(heading, "concept", heading)
                sources[src].append(heading)
            # 若题库概念出现在该分块文本中 → 作为该来源的同源共现线索
            text_blob = (str(chunk.get("text") or "") + " " + heading).lower()
            for c in kb_concepts:
                if c and str(c).lower() in text_blob:
                    sources[src].append(str(c))
        for src, items in sources.items():
            uniq = list(dict.fromkeys(items))
            for i in range(len(uniq)):
                for j in range(i + 1, len(uniq)):
                    self.concept_counts[(uniq[i], uniq[j])] += 1

        # 3) LLM 抽取的关系（manual_edges）并入
        for tr in self.manual_edges:
            s = str(tr.get("source", "")).strip()
            r = str(tr.get("relation", "")).strip()
            t = str(tr.get("target", "")).strip()
            if not s or not t:
                continue
            self._add_node(s, "concept", s)
            self._add_node(t, "concept", t)
            if r in ("前置知识", "后续知识", "包含", "相似", "举例"):
                self._add_edge(s, t, r, 1.0)
                if r == "前置知识":
                    self._add_edge(t, s, "后续知识", 1.0)
                elif r == "后续知识":
                    self._add_edge(t, s, "前置知识", 1.0)

        # 概念出题频度 / 重要性
        q_count: Counter = Counter()
        for e in self.edges:
            if e["rel"] == "考察" and self.nodes.get(e["target"], {}).get("type") == "concept":
                q_count[e["target"]] += 1
        for cid, cnt in q_count.items():
            if cid in self.nodes:
                self.nodes[cid]["question_count"] = int(cnt)
                self.nodes[cid]["importance"] = round(math.log1p(cnt), 3)
        # 概念间共现权重归一化
        if self.concept_counts:
            maxv = max(self.concept_counts.values())
            for (a, b), cnt in self.concept_counts.items():
                if a in self.nodes and b in self.nodes and a != b:
                    self._add_edge(a, b, "相似/相邻", cnt / maxv)
        self.save()

    # ── 增量同步：题库/知识库变化后局部更新 ──
    def sync_bank(self, bank_questions: list[dict]) -> dict:
        """全量对齐题库题目节点/考察边；移除已删除的题。"""
        qids = set()
        for q in bank_questions:
            qid = str(q.get("id") or "")
            text = (q.get("text") or q.get("question") or "")
            concepts = [str(c).strip() for c in (q.get("concepts") or []) if str(c).strip()]
            if not qid:
                continue
            qids.add(qid)
            for c in concepts:
                self._add_node(c, "concept", c)
            self._add_node(qid, "question", f"题目 {text[:24]}" if text else f"题目 {qid}")
            for c in concepts:
                self._add_edge(qid, c, "考察", 1.0)
        # 移除已删除的问节点及其考察边
        before_q = sum(1 for n in self.nodes.values() if n.get("type") == "question")
        self.edges = [e for e in self.edges
                      if not (self.nodes.get(e["source"], {}).get("type") == "question"
                              and e["source"] not in qids)]
        for qid in [n for n in self.nodes if self.nodes[n].get("type") == "question" and n not in qids]:
            del self.nodes[qid]
        self._rebuild_adj()
        self.save()
        return {"ok": True, "questions": len(qids), "removed": before_q - len(qids)}

    def sync_kb(self, kb_chunks: list[dict], bank_questions: list[dict] | None = None) -> dict:
        """知识库变化后按【题库+新知识库】重算图谱（保留 LLM manual_edges）。

        必须传入带 concepts 的真实题库列表，否则重建会丢失题→考察→知识点的
        考察边（此前曾从节点对象反推题库，节点不含 concepts 导致考察边全丢）。
        传 None 时退化为仅保留题库节点/考察边的轻量重算（由调用方导入真实题库）。
        """
        if bank_questions is None:
            bank_q = [{"id": n, "concepts": []} for n in self.nodes
                      if self.nodes[n].get("type") == "question"]
        else:
            bank_q = bank_questions
        self.rebuild_from_content(bank_q, kb_chunks)
        return {"ok": True, "nodes": len(self.nodes), "edges": len(self.edges)}

    # ── 持久化 ──
    def save(self) -> None:
        self.out.parent.mkdir(parents=True, exist_ok=True)
        self.out.write_text(json.dumps(
            {"nodes": list(self.nodes.values()), "edges": self.edges,
             "manual_edges": self.manual_edges,
             "concept_counts": {f"{a}__{b}": c for (a, b), c in self.concept_counts.items()},
             "stats": {"nodes": len(self.nodes), "edges": len(self.edges)}},
            ensure_ascii=False, indent=1), "utf-8")

    def _has_edge(self, s: str, t: str, rel: str) -> bool:
        return any(e["source"] == s and e["target"] == t and e["rel"] == rel for e in self.edges)

    # ── 检索 ──
    def neighbors(self, nid: str, rel: str | None = None) -> list[dict]:
        res = []
        for e in self.adj.get(nid, []):
            if rel is None or e["rel"] == rel:
                tgt = self.nodes.get(e["target"])
                if tgt:
                    res.append({"node": tgt, "rel": e["rel"], "weight": e["weight"]})
        return res

    def subgraph_for_question(self, problem_id: str, depth: int = 2, limit: int = 40) -> dict:
        """Graph-RAG：以题目为中心展开知识子图。"""
        if problem_id not in self.nodes:
            return {"nodes": [], "edges": []}
        seen_nodes = {problem_id}
        seen_edges: list[dict] = []
        frontier = [problem_id]
        for _ in range(depth):
            nxt = []
            for n in frontier:
                for e in self.adj.get(n, []):
                    pair = frozenset((e["source"], e["target"]))
                    if not any(frozenset((x["source"], x["target"])) == pair for x in seen_edges):
                        seen_edges.append(e)
                    if e["target"] not in seen_nodes:
                        seen_nodes.add(e["target"])
                        nxt.append(e["target"])
                    if len(seen_nodes) >= limit:
                        break
                if len(seen_nodes) >= limit:
                    break
            frontier = nxt
            if not frontier:
                break
        return {
            "nodes": [self.nodes[n] for n in seen_nodes],
            "edges": seen_edges[:limit * 3],
        }

    def learning_path(self, target_concept: str, start_concepts: list[str] | None = None) -> list[dict]:
        """路径规划：从已掌握(起点)概念走向目标概念。

        - 「相似/相邻」「属于」视为无向边；
        - LLM 抽取的「前置知识 / 后续知识」`manual_edges` 视为有向前进边（source 先于 target），
          使学习路径真正沿先修/后继顺序推进（否则图谱即便有先修关系也只报"未打通"）。
        """
        if target_concept not in self.nodes:
            return []
        adj = defaultdict(set)
        for e in self.edges:
            if e["rel"] in ("相似/相邻", "属于"):
                adj[e["source"]].add(e["target"])
                adj[e["target"]].add(e["source"])
        # 有向先修/后继：以 manual_edges 为基准（source 在前 → target 在后），不理会对称化产生的反向边
        for m in self.manual_edges:
            if m.get("relation") in ("前置知识", "后续知识") and m.get("source") and m.get("target"):
                adj[m["source"]].add(m["target"])
        from collections import deque
        start = start_concepts or []
        frontier = deque([(s, [s]) for s in start if s in adj])
        visited = set(start)
        best = None
        while frontier and best is None:
            node, path = frontier.popleft()
            for nb in adj.get(node, []):
                if nb == target_concept:
                    best = path + [nb]
                    break
                if nb not in visited:
                    visited.add(nb)
                    frontier.append((nb, path + [nb]))
        if best is None:
            return [{"concept": target_concept, "note": "未打通路径（图谱缺少前置知识边，需 LLM 抽取补充）"}]
        return [self.nodes.get(c, {"id": c, "label": c, "type": "concept"}) for c in best]

    def stats(self) -> dict:
        types = Counter(n["type"] for n in self.nodes.values())
        rels = Counter(e["rel"] for e in self.edges)
        return {"nodes": len(self.nodes), "edges": len(self.edges),
                "node_types": dict(types), "edge_rels": dict(rels)}

    # ── LLM 抽取实体关系入图（并入 manual_edges，幂等）──
    def extract_from_text(self, source: str, text: str, llm) -> dict:
        """用 LLM 从文本抽取三元组 (概念/实体, 关系, 概念/实体) 并合并入图谱。"""
        prompt = [
            {"role": "system", "content":
             "你是知识图谱抽取器。从给定教学文本中抽取知识点/概念之间的教学关系三元组。"
             "关系限定为: 前置知识、后续知识、包含、相似、举例 之一。"
             "输出 JSON 数组，每项 {source: 概念A, relation: 关系, target: 概念B}。只输出 JSON。"},
            {"role": "user", "content": f"来源《{source}》：\n{text[:6000]}"},
        ]
        try:
            raw = llm(prompt)
            triples = _load_json_array(raw)
            added_rel = 0
            for tr in triples:
                s = str(tr.get("source", "")).strip()
                r = str(tr.get("relation", "")).strip()
                t = str(tr.get("target", "")).strip()
                if not s or not t or r not in ("前置知识", "后续知识", "包含", "相似", "举例"):
                    continue
                if any(m.get("source") == s and m.get("relation") == r and m.get("target") == t
                       for m in self.manual_edges):
                    continue
                self.manual_edges.append({"source": s, "relation": r, "target": t})
                self._add_node(s, "concept", s)
                self._add_node(t, "concept", t)
                self._add_edge(s, t, r, 1.0)
                added_rel += 1
                # 对称化：前置知识 <=> 后续知识
                if r == "前置知识" and not self._has_edge(t, s, "后续知识"):
                    self._add_edge(t, s, "后续知识", 1.0)
                elif r == "后续知识" and not self._has_edge(t, s, "前置知识"):
                    self._add_edge(t, s, "前置知识", 1.0)
            if added_rel:
                self.save()
            return {"ok": True, "added_relations": added_rel, "total_nodes": len(self.nodes),
                    "total_edges": len(self.edges)}
        except StorageUnavailable:
            raise
        except Exception as e:  # noqa: BLE001
            return {"ok": False, "msg": str(e)[:200]}

    # ── 知识的先/后验与相关知识点（查询链） ──
    def _resolve_concepts(self, concept: str) -> list[str]:
        """把查询概念解析为一组图内概念节点 id。

        概念名与图内节点不必逐字相同：查询词可能是图内某个概念的省略/别称/上级概念
        （如「加速度」对应图内「加速度计算/加速度方向/加速度定义」，「电场」对应
        「电场强度/电场线/…」）。此处先精确命中，再退化为"包含匹配"的概念族聚合，
        使 Graph-RAG 对自然语言概念查询也能检索到内容。
        """
        concept = (concept or "").strip()
        if not concept:
            return []
        if concept in self.nodes:
            return [concept]
        # 别名表：常见省略/上级概念 → 图内规范名
        ALIASES = {
            "加速度": ["加速度计算", "加速度方向", "加速度定义", "合外力与加速度关系"],
            "电场": ["电场强度", "电场强度叠加", "电场线", "电场方向", "电场叠加",
                     "匀强电场", "电场力做功", "点电荷电场", "带电粒子在电场中运动",
                     "带电粒子在电场中的偏转"],
            "极限": ["极限", "数列极限", "函数极限"],
            "牛顿第二定律": ["牛顿第二定律", "合外力与加速度关系"],
            "能量守恒": ["能量守恒", "机械能守恒"],
        }
        if concept in ALIASES:
            hits = [c for c in ALIASES[concept] if c in self.nodes]
            if hits:
                return hits
        # 包含匹配：图内概念名包含查询词（如「加速度」⊂「加速度计算」）
        hits = [nid for nid, n in self.nodes.items()
                if n.get("type") == "concept" and concept in str(n.get("label") or nid)]
        return hits if hits else ["__missing__"]

    def concept_context(self, concept: str, depth: int = 1) -> dict:
        """给定知识点：返回 前置知识 / 后续知识 / 相关知识点 / 相关题库题目。

        查询概念无精确节点时，自动聚合其同概念族（别名/包含匹配）的上下文。
        """
        targets = self._resolve_concepts(concept)
        if targets == ["__missing__"] or not self._any_target(t for t in targets):
            return {"concept": concept, "prerequisites": [], "successors": [], "related": [], "question_ids": []}
        prereq, succ, related, questions = [], [], [], []
        for t in targets:
            if t not in self.nodes:
                continue
            for e in self.adj.get(t, []):
                tgt = self.nodes.get(e["target"])
                if not tgt:
                    continue
                if e["rel"] in ("前置知识", "包含"):
                    prereq.append({"concept": tgt["id"], "rel": e["rel"]})
                elif e["rel"] in ("后续知识",):
                    succ.append({"concept": tgt["id"], "rel": e["rel"]})
                elif e["rel"] in ("相似/相邻", "相似"):
                    related.append({"concept": tgt["id"], "rel": e["rel"], "weight": e["weight"]})
                elif e["rel"] == "考察" and tgt["type"] == "question":
                    questions.append(tgt["id"])
        # 反向：谁是目标概念的前置/后续（manual 对称边已补齐，这里兜底扫描）
        seen_targets = set(targets)
        for e in self.edges:
            if e["target"] in seen_targets and e["rel"] == "前置知识":
                src = self.nodes.get(e["source"])
                if src and e["source"] not in seen_targets:
                    prereq.append({"concept": src["id"], "rel": "前置知识"})
            if e["target"] in seen_targets and e["rel"] in ("后续知识",):
                src = self.nodes.get(e["source"])
                if src and e["source"] not in seen_targets:
                    succ.append({"concept": src["id"], "rel": "后续知识"})
            if e["rel"] == "考察" and e["target"] in seen_targets:
                src = self.nodes.get(e["source"])
                if src and src.get("type") == "question":
                    questions.append(src["id"])

        def uniq(items, key):
            seen, out = set(), []
            for it in items:
                k = it.get(key)
                if k not in seen:
                    seen.add(k); out.append(it)
            return out
        return {"concept": concept,
                "prerequisites": uniq(prereq, "concept")[:12],
                "successors": uniq(succ, "concept")[:12],
                "related": uniq(related, "concept")[:12],
                "question_ids": list(dict.fromkeys(questions))[:30]}

    @staticmethod
    def _any_target(it) -> bool:
        for t in it:
            if t != "__missing__":
                return True
        return False

    def concepts_for_question(self, problem_id: str) -> list[str]:
        if problem_id not in self.nodes:
            return []
        return [self.nodes[e["target"]]["id"] for e in self.adj.get(problem_id, [])
                if e["rel"] == "考察" and self.nodes.get(e["target"])]

    def related_questions(self, concept: str, exclude: str | None = None, k: int = 8) -> list[str]:
        """与某知识点相关的题库题目 ID（考察该知识点的题）。"""
        qs = []
        for e in self.edges:
            if e["rel"] == "考察" and e["target"] == concept:
                src = e["source"]
                node = self.nodes.get(src)
                if node and node.get("type") == "question" and src not in qs:
                    qs.append(src)
        if exclude in qs:
            qs.remove(exclude)
        return qs[:k]


def _load_json_array(s: str) -> list:
    s = s.strip()
    if s.startswith("```"):
        s = "\n".join(s.splitlines()[1:])
        if s.endswith("```"):
            s = s[:-3]
    i, j = s.find("["), s.rfind("]")
    if i >= 0 and j > i:
        try:
            return json.loads(s[i:j + 1])
        except json.JSONDecodeError:
            pass
    i, j = s.find("{"), s.rfind("}")
    if i >= 0 and j > i:
        try:
            v = json.loads(s[i:j + 1])
            return v if isinstance(v, list) else [v]
        except json.JSONDecodeError:
            pass
    return []


if __name__ == "__main__":
    import sys as _sys
    from kt.storage import StatePath as _P
    _sys.path.insert(0, str(_P(__file__).resolve().parent.parent.parent))
    from kt.knowledge.bank import QuestionBank
    g = KnowledgeGraph(rebuild=True)
    bank = QuestionBank()
    g.rebuild_from_content(bank.list(), [])
    print("built:", g.stats())
