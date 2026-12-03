"""概念图谱构建：课程先修 + 题库概念索引 + 共现边。

KG1 只构建全局图，不改运行时；输出带 issues 与 stats，供审计与后续 API 使用。
"""
from __future__ import annotations

from collections import Counter, defaultdict

from kt.graph.schema import (
    GRAPH_VERSION,
    REL_ASSESSES,
    REL_PREREQ,
    REL_RELATED,
    SOURCE_BANK,
    SOURCE_COURSE,
    concept_id,
    content_hash,
    edge,
    node,
    question_id,
)
from kt.graph.validate import validate_graph


def _cooccurrence(questions: list[dict], modules: dict[str, str],
                  min_weight: int = 1, limit: int = 240) -> list[dict]:
    counts: Counter[tuple[str, str]] = Counter()
    for q in questions:
        concepts = sorted({str(c).strip() for c in (q.get("concepts") or []) if str(c).strip()})
        for i in range(len(concepts)):
            for j in range(i + 1, len(concepts)):
                counts[(concepts[i], concepts[j])] += 1
    pairs = [(a, b, w) for (a, b), w in counts.items() if w >= min_weight]
    pairs.sort(key=lambda x: (-x[2], x[0], x[1]))
    return [edge(concept_id(a), concept_id(b), REL_RELATED, w, undirected=True,
                 cross_chapter=modules.get(a) != modules.get(b))
            for a, b, w in pairs[:limit]]


def build_graph(courses: dict, questions: list[dict], *, include_questions: bool = True,
                version: str = GRAPH_VERSION,
                cross_links: list[dict] | None = None) -> dict:
    nodes: dict[str, dict] = {}
    edges: list[dict] = []
    issues: list[dict] = []

    # 课程概念（canonical）
    for order, c in enumerate(courses.get("concepts") or []):
        name = str(c.get("name") or "").strip()
        if not name:
            continue
        cid = concept_id(name)
        if cid in nodes:
            issues.append({"kind": "duplicate_concept", "id": cid})
            continue
        nodes[cid] = node("concept", name, name, module=str(c.get("module") or ""),
                          source=SOURCE_COURSE, has_items=False, item_count=0,
                          order=order,
                          prereqs=[str(p).strip() for p in (c.get("prereqs") or []) if str(p).strip()])

    # 题库概念（课程外补充）
    for q in questions:
        for name in (q.get("concepts") or []):
            name = str(name).strip()
            if not name:
                continue
            cid = concept_id(name)
            if cid not in nodes:
                nodes[cid] = node("concept", name, name, module="题库补充",
                                  source=SOURCE_BANK, has_items=False, item_count=0, prereqs=[])

    # 题目节点 + assesses 边
    for q in questions:
        qid = str(q.get("id") or "").strip()
        if not qid:
            continue
        concepts = [str(c).strip() for c in (q.get("concepts") or []) if str(c).strip()]
        if include_questions:
            qn = question_id(qid)
            nodes[qn] = node("question", qid, str(q.get("text") or "")[:60],
                             difficulty=q.get("difficulty"), concepts=concepts,
                             source=str(q.get("source") or ""))
        for name in concepts:
            cid = concept_id(name)
            if cid not in nodes:
                issues.append({"kind": "question_unknown_concept", "question": qid, "concept": name})
                continue
            nodes[cid]["has_items"] = True
            nodes[cid]["item_count"] = int(nodes[cid].get("item_count", 0)) + 1
            if include_questions:
                edges.append(edge(question_id(qid), cid, REL_ASSESSES, 1.0))

    # 先修边
    for c in courses.get("concepts") or []:
        target_name = str(c.get("name") or "").strip()
        if not target_name:
            continue
        for p in (c.get("prereqs") or []):
            p = str(p).strip()
            if not p:
                continue
            sid, tid = concept_id(p), concept_id(target_name)
            if sid not in nodes:
                issues.append({"kind": "unknown_prereq", "source": p, "target": target_name})
                continue
            if tid not in nodes:
                continue
            edges.append(edge(sid, tid, REL_PREREQ, 1.0,
                              provenance={"kind": "course", "version": version}))

    # 共现边（题库里出现过的概念对）
    modules = {n["label"]: str(n.get("module") or "") for n in nodes.values() if n["type"] == "concept"}
    edges.extend(_cooccurrence(questions, modules))

    # 跨章节关联（教师/课程维护，不是先修关系）
    for link in cross_links or []:
        a = str(link.get("a") or "").strip()
        b = str(link.get("b") or "").strip()
        if not a or not b or a == b:
            continue
        sid, tid = concept_id(a), concept_id(b)
        if sid not in nodes or tid not in nodes:
            issues.append({"kind": "cross_link_unknown", "a": a, "b": b})
            continue
        if modules.get(a) == modules.get(b):
            continue
        edges.append(edge(sid, tid, REL_RELATED, float(link.get("weight") or 1.2),
                          undirected=True, cross_chapter=True,
                          provenance={"kind": "curated_cross", "reason": link.get("reason", "")}))

    # 去重
    seen = set()
    uniq = []
    for e in edges:
        key = (e["source"], e["target"], e["rel"])
        if key in seen:
            continue
        seen.add(key)
        uniq.append(e)

    node_list = sorted(nodes.values(), key=lambda n: n["id"])
    edge_list = sorted(uniq, key=lambda e: (e["source"], e["target"], e["rel"]))
    hash_value = content_hash(node_list, edge_list)
    graph = {
        "version": version,
        "hash": hash_value,
        "nodes": node_list,
        "edges": edge_list,
        "issues": issues,
        "stats": _stats(node_list, edge_list, issues, questions),
    }
    graph["validation"] = validate_graph(graph)
    return graph


def _stats(nodes: list[dict], edges: list[dict], issues: list[dict], questions: list[dict]) -> dict:
    node_types = Counter(n["type"] for n in nodes)
    rels = Counter(e["rel"] for e in edges)
    concepts = [n for n in nodes if n["type"] == "concept"]
    course = [n for n in concepts if n.get("source") == SOURCE_COURSE]
    roots = [n for n in concepts if not n.get("prereqs")]
    course_roots = [n for n in course if not n.get("prereqs")]
    modules = {n.get("module") for n in concepts if n.get("module")}
    mapped = sum(1 for q in questions if any(str(c).strip() for c in (q.get("concepts") or [])))
    return {
        "nodes": len(nodes),
        "edges": len(edges),
        "node_types": dict(node_types),
        "edge_rels": dict(rels),
        "concepts": len(concepts),
        "course_concepts": len(course),
        "bank_only_concepts": len(concepts) - len(course),
        "roots": len(roots),
        "course_roots": len(course_roots),
        "modules": len(modules),
        "questions": len(questions),
        "mapped_questions": mapped,
        "mapping_rate": round(mapped / max(1, len(questions)), 4),
        "cross_chapter_edges": sum(1 for e in edges if e.get("cross_chapter")),
        "issues": len(issues),
    }
