"""记忆图谱：概念、事实、情节、课节之间的可遍历结构。

节点 id 采用 "<kind>::<key>"，边带关系与权重。
图谱是派生数据，可由信念/事实/情节重建，因此不承担事实源职责。
"""
from __future__ import annotations

from collections import deque


def _node(kind: str, key: str, label: str, **extra) -> dict:
    return {"id": f"{kind}::{key}", "kind": kind, "label": label, **extra}


def concept_node(concept: str) -> dict:
    return _node("concept", concept, concept)


def fact_node(fact: dict) -> dict:
    return _node("fact", fact["id"], fact.get("text", fact["id"])[:40],
                 fact_kind=fact.get("kind"), subject=fact.get("subject"))


def episode_node(ep: dict) -> dict:
    return _node("episode", ep["id"], ep.get("summary", "")[:40], session=ep.get("session"))


def lesson_node(lesson: str) -> dict:
    return _node("lesson", lesson, lesson)


def build(beliefs: dict[str, dict], facts: list[dict], episodes: list[dict]) -> dict:
    nodes: dict[str, dict] = {}
    edges: dict[tuple[str, str, str], dict] = {}

    def add_node(n: dict) -> None:
        nodes.setdefault(n["id"], n)

    def add_edge(src: str, dst: str, rel: str, weight: float = 1.0) -> None:
        key = (src, dst, rel)
        if key in edges:
            edges[key]["weight"] = round(float(edges[key]["weight"]) + weight, 3)
        else:
            edges[key] = {"src": src, "dst": dst, "rel": rel, "weight": round(float(weight), 3)}

    for b in beliefs.values():
        cid = concept_node(b["subject"])["id"]
        add_node(concept_node(b["subject"]))

    for f in facts:
        if f.get("status") == "retired":
            continue
        fn = fact_node(f)
        add_node(fn)
        if f.get("subject"):
            cn = concept_node(f["subject"])
            add_node(cn)
            add_edge(fn["id"], cn["id"], "explains", 0.8)

    pair_weight: dict[tuple[str, str], float] = {}
    for ep in episodes:
        en = episode_node(ep)
        add_node(en)
        concepts = [c for c in (ep.get("concepts") or []) if c]
        for c in concepts:
            cn = concept_node(c)
            add_node(cn)
            add_edge(en["id"], cn["id"], "covers", 1.0)
        if ep.get("lesson"):
            ln = lesson_node(ep["lesson"])
            add_node(ln)
            for c in concepts:
                add_edge(concept_node(c)["id"], ln["id"], "practiced_in", 0.5)
        for i, a in enumerate(concepts):
            for b in concepts[i + 1:]:
                k = tuple(sorted((a, b)))
                pair_weight[k] = pair_weight.get(k, 0.0) + 1.0

    for (a, b), w in pair_weight.items():
        na, nb = concept_node(a)["id"], concept_node(b)["id"]
        add_edge(na, nb, "co_occurs", w)
        add_edge(nb, na, "co_occurs", w)

    return {"nodes": list(nodes.values()), "edges": list(edges.values())}


def adjacency(graph: dict) -> dict[str, list[dict]]:
    adj: dict[str, list[dict]] = {}
    for e in graph.get("edges", []):
        adj.setdefault(e["src"], []).append(e)
        adj.setdefault(e["dst"], []).append({**e, "src": e["dst"], "dst": e["src"], "reverse": True})
    return adj


def neighbors(graph: dict, node_id: str, rel: str | None = None) -> list[dict]:
    out = []
    for e in adjacency(graph).get(node_id, []):
        if rel and e["rel"] != rel:
            continue
        out.append(e)
    return out


def find(graph: dict, kind: str, label: str) -> dict | None:
    for n in graph.get("nodes", []):
        if n.get("kind") == kind and n.get("label") == label:
            return n
    return None


def path(graph: dict, src: str, dst: str, max_depth: int = 3) -> list[str] | None:
    adj = adjacency(graph)
    q = deque([(src, [src])])
    seen = {src}
    while q:
        cur, acc = q.popleft()
        if cur == dst:
            return acc
        if len(acc) > max_depth:
            continue
        for e in adj.get(cur, []):
            nxt = e["dst"]
            if nxt in seen:
                continue
            if nxt == dst:
                return acc + [nxt]
            seen.add(nxt)
            q.append((nxt, acc + [nxt]))
    return None
