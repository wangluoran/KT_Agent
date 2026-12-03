"""图谱查询与 API payload：地图、节点详情、先修路径、下一步。"""
from __future__ import annotations

from collections import defaultdict, deque

from kt.graph.layout import compute_layout
from kt.graph.schema import REL_ASSESSES, REL_PREREQ, REL_RELATED
from kt.graph.overlay import MASTERED


def _names(graph: dict) -> dict[str, str]:
    return {n["id"]: str(n.get("label") or n["id"]) for n in graph.get("nodes") or []}


def _adj(graph: dict):
    pre_in = defaultdict(list)   # target -> prereqs
    pre_out = defaultdict(list)  # prereq -> successors
    related = defaultdict(list)
    assesses = defaultdict(list)  # concept -> questions
    for e in graph.get("edges") or []:
        rel = e.get("rel")
        if rel == REL_PREREQ:
            pre_in[e["target"]].append(e["source"])
            pre_out[e["source"]].append(e["target"])
        elif rel == REL_RELATED:
            related[e["source"]].append(e["target"])
            related[e["target"]].append(e["source"])
        elif rel == REL_ASSESSES:
            assesses[e["target"]].append(e["source"])
    return pre_in, pre_out, related, assesses


def concept_depth(graph: dict) -> dict[str, int]:
    layout = (graph.get("layout") or {}).get("nodes") or compute_layout(graph)["nodes"]
    return {nid: int((v or {}).get("level", 0)) for nid, v in layout.items()}


def prereq_path(graph: dict, source: str, target: str) -> dict:
    names = _names(graph)
    src, dst = f"concept:{source}", f"concept:{target}"
    pre_in, pre_out, _, _ = _adj(graph)
    q = deque([(src, [src])])
    seen = {src}
    while q:
        cur, acc = q.popleft()
        if cur == dst:
            return {"ok": True, "path": [names[i] for i in acc], "ids": acc,
                    "edges": len(acc) - 1}
        for nxt in pre_out.get(cur, []):
            if nxt in seen:
                continue
            seen.add(nxt)
            q.append((nxt, acc + [nxt]))
    return {"ok": False, "path": [], "ids": [], "msg": "没有先修路径"}


def unmet_prereqs(graph: dict, name: str, overlay: dict) -> list[dict]:
    names = _names(graph)
    pre_in, _, _, _ = _adj(graph)
    out = []
    for pid in pre_in.get(f"concept:{name}", []):
        ov = overlay.get(pid) or {}
        if ov.get("status") not in MASTERED:
            out.append({"id": pid, "label": names.get(pid, pid),
                        "status": ov.get("status", "unseen"),
                        "m": ov.get("m")})
    return out


def next_concepts(graph: dict, overlay: dict, limit: int = 3) -> list[dict]:
    names = _names(graph)
    node_by_id = {n["id"]: n for n in graph.get("nodes") or []}
    pre_in, _, _, _ = _adj(graph)
    picks = []
    for n in graph.get("nodes") or []:
        if n.get("type") != "concept" or n.get("source") != "course":
            continue
        ov = overlay.get(n["id"]) or {}
        if ov.get("status") in MASTERED:
            continue
        unmet = unmet_prereqs(graph, n["label"], overlay)
        if unmet:
            continue
        m = ov.get("m")
        score = (1.0 - (float(m) if m is not None else 0.0))
        if ov.get("status") == "unstable":
            score += 0.25
        if not ov.get("has_evidence"):
            score += 0.15
        if ov.get("active_misconceptions"):
            score += 0.10
        reason = ov.get("reason") or "前置已满足"
        picks.append({"id": n["id"], "label": n["label"], "module": n.get("module"),
                      "m": m, "status": ov.get("status", "unseen"),
                      "score": round(score, 3), "reason": reason,
                      "prereq_count": len(pre_in.get(n["id"], []))})
    picks.sort(key=lambda x: (-x["score"], int(node_by_id.get(x["id"], {}).get("order", 9999)), x["label"]))
    if not picks:
        # 全部掌握或全被前置卡住：给出薄弱概念作为“先补前置”目标
        for n in graph.get("nodes") or []:
            if n.get("type") != "concept" or n.get("source") != "course":
                continue
            ov = overlay.get(n["id"]) or {}
            if ov.get("status") in MASTERED:
                continue
            picks.append({"id": n["id"], "label": n["label"], "module": n.get("module"),
                          "m": ov.get("m"), "status": ov.get("status", "unseen"),
                          "score": 0.0, "reason": "前置未满足，先补前置",
                          "prereq_count": len(pre_in.get(n["id"], []))})
    return picks[:max(1, limit)]


def map_payload(graph: dict, overlay: dict, module: str = "",
                include_questions: bool = False) -> dict:
    layout = (graph.get("layout") or {}).get("nodes") or compute_layout(graph)["nodes"]
    nodes = []
    keep = set()
    for n in graph.get("nodes") or []:
        if n.get("type") == "concept":
            if module and n.get("module") != module:
                continue
        elif n.get("type") == "question":
            if not include_questions:
                continue
        else:
            continue
        item = {k: n.get(k) for k in ("id", "type", "label", "module", "source",
                                      "has_items", "item_count", "difficulty")}
        item["level"] = int((layout.get(n["id"]) or {}).get("level", 0))
        item["lane"] = int((layout.get(n["id"]) or {}).get("lane", 0))
        nodes.append(item)
        keep.add(n["id"])
    edges = [e for e in (graph.get("edges") or [])
             if e.get("source") in keep and e.get("target") in keep]
    return {
        "graph_version": graph.get("version", ""),
        "graph_hash": graph.get("hash", ""),
        "modules": sorted({n.get("module") for n in nodes if n.get("module")}),
        "nodes": nodes,
        "edges": [{"source": e["source"], "target": e["target"],
                   "rel": e["rel"], "weight": e.get("weight", 1.0),
                   "cross_chapter": bool(e.get("cross_chapter"))} for e in edges],
        "overlay": {k: v for k, v in overlay.items() if k in keep},
        "stats": {
            "nodes": len(nodes), "edges": len(edges),
            "concepts": sum(1 for n in nodes if n["type"] == "concept"),
            "questions": sum(1 for n in nodes if n["type"] == "question"),
        },
    }


def node_payload(graph: dict, node_id: str, overlay: dict) -> dict | None:
    names = _names(graph)
    node = next((n for n in graph.get("nodes") or [] if n["id"] == node_id), None)
    if not node:
        return None
    pre_in, pre_out, related, assesses = _adj(graph)
    payload = dict(node)
    payload["overlay"] = overlay.get(node_id, {})
    if node.get("type") == "concept":
        payload["prereqs"] = [{"id": i, "label": names.get(i, i)} for i in pre_in.get(node_id, [])]
        payload["successors"] = [{"id": i, "label": names.get(i, i)} for i in pre_out.get(node_id, [])]
        payload["related"] = [{"id": i, "label": names.get(i, i)} for i in related.get(node_id, [])]
        payload["questions"] = [{"id": i, "label": names.get(i, i)} for i in assesses.get(node_id, [])]
        payload["unmet_prereqs"] = [
            {"id": p["id"], "label": p["label"], "status": (overlay.get(p["id"]) or {}).get("status")}
            for p in payload["prereqs"]
            if (overlay.get(p["id"]) or {}).get("status") not in MASTERED
        ]
    else:
        payload["concepts"] = [{"id": e["target"], "label": names.get(e["target"], e["target"])}
                               for e in graph.get("edges") or []
                               if e.get("rel") == REL_ASSESSES and e.get("source") == node_id]
    return payload
