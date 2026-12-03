"""图谱布局：按先修深度分层，按模块分泳道。

前端只拿 level/lane 自己算坐标，避免把像素写进数据。
"""
from __future__ import annotations

from collections import defaultdict

from kt.graph.schema import REL_PREREQ


def compute_layout(graph: dict) -> dict:
    concepts = [n for n in graph.get("nodes") or [] if n.get("type") == "concept"]
    ids = {n["id"] for n in concepts}
    prereq_of: dict[str, list[str]] = defaultdict(list)   # target -> [prereqs]
    for e in graph.get("edges") or []:
        if e.get("rel") == REL_PREREQ and e["target"] in ids:
            prereq_of[e["target"]].append(e["source"])

    memo: dict[str, int] = {}

    def level(nid: str, seen: set[str] | None = None) -> int:
        if nid in memo:
            return memo[nid]
        seen = seen or set()
        if nid in seen:
            return 0
        seen.add(nid)
        parents = [p for p in prereq_of.get(nid, []) if p in ids]
        memo[nid] = 0 if not parents else 1 + max(level(p, seen) for p in parents)
        return memo[nid]

    modules = sorted({str(n.get("module") or "") for n in concepts if n.get("module")})
    lane_of = {m: i for i, m in enumerate(modules)}
    out = {}
    for n in concepts:
        out[n["id"]] = {
            "level": level(n["id"]),
            "lane": lane_of.get(str(n.get("module") or ""), len(modules)),
        }
    return {"levels": memo, "lanes": lane_of,
            "modules": modules,
            "nodes": out}
