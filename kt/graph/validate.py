"""图谱校验：DAG、端点、重复、覆盖率。"""
from __future__ import annotations

from collections import Counter, defaultdict

from kt.graph.schema import REL_ASSESSES, REL_PREREQ


def _prereq_cycles(nodes: dict[str, dict], edges: list[dict]) -> list[str]:
    adj: dict[str, list[str]] = defaultdict(list)
    indeg: Counter[str] = Counter()
    for e in edges:
        if e.get("rel") != REL_PREREQ:
            continue
        adj[e["source"]].append(e["target"])
        indeg[e["target"]] += 1
    queue = [nid for nid in nodes if nid.startswith("concept:") and indeg[nid] == 0]
    seen = 0
    while queue:
        cur = queue.pop()
        seen += 1
        for nxt in adj.get(cur, []):
            indeg[nxt] -= 1
            if indeg[nxt] == 0:
                queue.append(nxt)
    total = sum(1 for nid in nodes if nid.startswith("concept:"))
    if seen == total:
        return []
    return sorted(nid for nid in nodes if nid.startswith("concept:") and indeg[nid] > 0)


def validate_graph(graph: dict) -> dict:
    nodes = {n["id"]: n for n in graph.get("nodes") or []}
    edges = graph.get("edges") or []
    issues: list[dict] = list(graph.get("issues") or [])

    dup_nodes = [nid for nid, c in Counter(n["id"] for n in nodes.values()).items() if c > 1]
    if dup_nodes:
        issues.append({"kind": "duplicate_nodes", "ids": dup_nodes[:20]})

    bad_edges = [e for e in edges if e.get("source") not in nodes or e.get("target") not in nodes]
    if bad_edges:
        issues.append({"kind": "edge_unknown_endpoint", "count": len(bad_edges),
                       "sample": bad_edges[:5]})

    rels = Counter(e.get("rel") for e in edges)
    cycles = _prereq_cycles(nodes, edges)
    if cycles:
        issues.append({"kind": "prereq_cycle", "nodes": cycles[:20]})

    course = [n for n in nodes.values() if n.get("source") == "course"]
    isolated = [n["id"] for n in course if not n.get("has_items")]
    assessed_questions = {e["source"] for e in edges if e.get("rel") == REL_ASSESSES}
    mapped = len(assessed_questions)
    rate = mapped / max(1, len([n for n in nodes.values() if n["type"] == "question"]))

    return {
        "ok": not issues,
        "issues": issues,
        "cycles": cycles,
        "prereq_edges": rels.get(REL_PREREQ, 0),
        "assesses_edges": rels.get(REL_ASSESSES, 0),
        "course_concepts_without_items": len(isolated),
        "mapping_rate": round(rate, 4),
    }
