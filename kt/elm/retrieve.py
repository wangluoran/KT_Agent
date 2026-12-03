"""检索：上下文 → 候选记忆 → 打分 → 预算内 Bundle。

打分（蓝图 §7.3）：
score = 0.45·rel + 0.20·imp + 0.15·rec + 0.10·conf + 0.10·graph − 0.15·redundancy
- rel：概念精确匹配 1.0，图邻居 0.6，嵌入余弦（若提供）；
- imp：证据量对数归一；
- rec：指数时间衰减（同日 1.2 倍）；
- conf：ω_rec；
- graph：与当前课节/目标直接相连；
- redundancy：与已选条目的最大文本相似度（MMR）。
"""
from __future__ import annotations

import math
import time
from pathlib import Path

from kt.elm import facts as facts_mod
from kt.elm import graph as graph_mod
from kt.elm import io_utils
from kt.elm.belief_store import BeliefStore
from kt.elm.consolidate import Consolidator
from kt.elm.episode import EpisodeStore
from kt.elm.facts import FactStore
from kt.elm.schema import safe_sid
from kt.paths import STUDENTS_DIR

WEIGHTS = {"rel": 0.45, "imp": 0.20, "rec": 0.15, "conf": 0.10, "graph": 0.10, "redundancy": 0.15}
TAU_HOURS = {"episode": 168.0, "fact": 720.0, "belief": 2160.0}
SAME_DAY_BOOST = 1.2
MMR_LAMBDA = 0.5

CONSUMERS = {
    "tutor": {
        "budget": 800,
        "types": ("belief", "fact", "episode"),
        "constraints": [
            "不得直接给出选项答案",
            "不得声称学生已经掌握",
            "不得引用其他学生的数据",
        ],
    },
    "coach": {
        "budget": 200,
        "types": ("belief", "episode"),
        "constraints": ["只说一两句", "不重复上一次开口的内容", "不替学生写完整答案"],
    },
    "lesson_gen": {
        "budget": 900,
        "types": ("belief", "fact"),
        "constraints": ["不得把记忆当作已审核内容", "难度不得低于学生当前独立完成水平"],
    },
    "report": {
        "budget": 1200,
        "types": ("belief", "fact", "episode"),
        "constraints": ["每个结论必须带引用", "不确定时标注证据不足"],
    },
    "kt_feed": {"budget": 0, "types": (), "constraints": []},
}

ABLATIONS = {
    "full": {},
    "no_graph": {"use_graph": False},
    "no_decay": {"use_decay": False},
    "beliefs": {"types": ("belief",)},
    "beliefs_facts": {"types": ("belief", "fact")},
    "flat": {"flat": True, "types": ("episode",)},
    "none": {"none": True},
}

SCOPE_BY_VIEWER = {
    "student": {"private", "teacher", "class"},
    "teacher": {"teacher", "class"},
    "system": {"private", "teacher", "class"},
}


def build_query(context: dict | None, now: int | None = None) -> dict:
    context = context or {}
    concepts = context.get("concepts") or context.get("concept") or []
    if isinstance(concepts, str):
        concepts = [concepts]
    return {
        "concepts": [str(c).strip() for c in concepts if str(c).strip()],
        "lesson": str(context.get("lesson") or ""),
        "page": str(context.get("page") or ""),
        "objective": str(context.get("objective") or context.get("objective_id") or ""),
        "item": str(context.get("item") or context.get("item_id") or ""),
        "ts": int(now if now is not None else time.time()),
    }


def _belief_item(b: dict, query: dict, now: int) -> dict:
    text = f"「{b['subject']}」当前状态 {b['status']}，掌握现值 {b['mu']:.2f}，记录置信 {b['omega']:.2f}"
    if b.get("misconceptions"):
        top = max(b["misconceptions"].values(), key=lambda m: int(m.get("count", 0)))
        text += f"；反复出现错因 {top.get('id')}（{top.get('count')} 次）"
    return {
        "id": "belief::" + b["subject"],
        "type": "belief",
        "subject": b["subject"],
        "text": text,
        "status": b["status"],
        "mu": b["mu"],
        "omega": b["omega"],
        "count": float(b["success"]) + float(b["failure"]),
        "ts": int(b.get("updated") or 0),
        "provenance": list(b.get("provenance") or [])[-10:],
    }


def _fact_item(f: dict, query: dict) -> dict:
    return {
        "id": f["id"], "type": "fact", "kind": f.get("kind"), "subject": f.get("subject"),
        "misconception_id": f.get("misconception_id", ""),
        "text": f.get("text", ""), "status": f.get("status"), "omega": float(f.get("omega", 0.5)),
        "count": float(f.get("count", 1)), "ts": int(f.get("last_confirmed") or f.get("created") or 0),
        "provenance": list(f.get("provenance") or [])[-10:],
    }


def _episode_item(ep: dict) -> dict:
    return {
        "id": ep["id"], "type": "episode", "subject": "、".join(ep.get("concepts") or []),
        "text": ep.get("summary", ""), "status": "recorded", "omega": 0.8,
        "count": float((ep.get("outcome") or {}).get("answers", 1)),
        "ts": int(ep.get("ended") or 0), "lesson": ep.get("lesson", ""),
        "concepts": list(ep.get("concepts") or []),
        "provenance": list(ep.get("provenance") or [])[-10:],
    }


def candidates(sid: str, query: dict, viewer: str = "student",
               root: str | Path | None = None, use_graph: bool = True) -> list[dict]:
    root = Path(root) if root is not None else STUDENTS_DIR
    now = int(query["ts"])
    concepts = query["concepts"]
    allowed = SCOPE_BY_VIEWER.get(viewer, {"private"})

    out: list[dict] = []
    beliefs = BeliefStore(root).load(sid).get("beliefs") or {}
    for b in beliefs.values():
        if b.get("kind") != "concept":
            continue
        subject = b.get("subject", "")
        if subject in concepts or (query["objective"] and subject == query["objective"]):
            out.append(_belief_item(b, query, now))

    facts = facts_mod.active(FactStore(root).load(sid), now)
    for f in facts:
        if f.get("scope") not in allowed:
            continue
        if f.get("subject") in concepts:
            out.append(_fact_item(f, query))

    episodes = EpisodeStore(root).load(sid)
    for ep in episodes[-40:]:
        if ep.get("redacted"):
            continue
        if ep.get("scope") not in allowed:
            continue
        if query["lesson"] and ep.get("lesson") == query["lesson"]:
            out.append(_episode_item(ep))
        elif set(ep.get("concepts") or []) & set(concepts):
            out.append(_episode_item(ep))

    # 图扩展：相邻概念的事实/情节，带 0.6 相关性折扣
    graph = Consolidator(root).load_graph(sid) if use_graph else {"nodes": [], "edges": []}
    seen = {item["id"] for item in out}
    for concept in concepts:
        cid = graph_mod.concept_node(concept)["id"]
        for edge in graph_mod.neighbors(graph, cid):
            nid = edge["dst"]
            if nid.startswith("fact::"):
                fid = nid.split("::", 1)[1]
                f = next((x for x in facts if x.get("id") == fid), None)
                if f and f["id"] not in seen and f.get("scope") in allowed:
                    item = _fact_item(f, query)
                    item["graph_neighbor"] = concept
                    out.append(item)
                    seen.add(f["id"])

    for item in out:
        item.setdefault("is_neighbor", bool(item.get("graph_neighbor")))
    return out


def _relevance(item: dict, query: dict) -> float:
    if item["type"] == "belief":
        return 1.0 if item["subject"] in query["concepts"] else 0.6
    if item["type"] == "fact":
        if item.get("subject") in query["concepts"] and not item.get("is_neighbor"):
            return 1.0 if item.get("kind") != "misconception" else 0.95
        return 0.6
    if item["type"] == "episode":
        if query["lesson"] and item.get("lesson") == query["lesson"]:
            return 1.0
        qc, ic = set(query["concepts"]), set(item.get("concepts") or [])
        if not qc:
            return 0.3
        return 0.9 * len(qc & ic) / max(1, len(qc))
    return 0.0


def _recency(item: dict, now: int, kind: str) -> float:
    ts = int(item.get("ts") or 0)
    if ts <= 0:
        return 0.5
    delta_h = max(0.0, (now - ts) / 3600.0)
    tau = TAU_HOURS.get(kind, 720.0)
    base = math.exp(-delta_h / tau)
    if delta_h < 30:
        base = min(1.0, base * SAME_DAY_BOOST)
    return base


def score_items(items: list[dict], query: dict, use_decay: bool = True) -> list[dict]:
    now = int(query["ts"])
    max_count = max([float(i.get("count") or 1) for i in items] or [1.0])
    max_count = max(max_count, 1.0)
    for item in items:
        rel = _relevance(item, query)
        imp = math.log1p(float(item.get("count") or 1)) / math.log1p(max_count)
        rec = _recency(item, now, item["type"]) if use_decay else 1.0
        conf = float(item.get("omega") or 0.5)
        graph_bonus = 1.0 if (item.get("subject") in query["concepts"] or item.get("lesson") == query["lesson"]) else 0.0
        item["score_parts"] = {"rel": round(rel, 3), "imp": round(imp, 3), "rec": round(rec, 3),
                               "conf": round(conf, 3), "graph": graph_bonus}
        item["score"] = round(
            WEIGHTS["rel"] * rel + WEIGHTS["imp"] * imp + WEIGHTS["rec"] * rec
            + WEIGHTS["conf"] * conf + WEIGHTS["graph"] * graph_bonus, 4)
    return items


def estimate_tokens(text: str) -> int:
    return max(4, len(str(text or "")))


def select(items: list[dict], budget: int) -> list[dict]:
    """MMR 贪心：兼顾分数与多样性，超预算即停。"""
    pool = sorted(items, key=lambda x: (-x["score"], x["id"]))
    chosen: list[dict] = []
    used = 0
    while pool:
        best = None
        best_val = -1e9
        for item in pool:
            redundancy = max([facts_mod.similarity(item["text"], c["text"]) for c in chosen] or [0.0])
            val = item["score"] - WEIGHTS["redundancy"] * redundancy
            if val > best_val:
                best, best_val = item, val
        pool.remove(best)
        if best is None:
            break
        cost = estimate_tokens(best["text"]) + 2
        if budget and used + cost > budget:
            continue
        best["mmr_score"] = round(best_val, 4)
        chosen.append(best)
        used += cost
    return chosen


def bundle(sid: str, context: dict, consumer: str = "tutor", viewer: str = "student",
           now: int | None = None, root: str | Path | None = None,
           ablation: str = "full") -> dict:
    cfg = CONSUMERS.get(consumer, CONSUMERS["tutor"])
    opts = ABLATIONS.get(ablation, {})
    query = build_query(context, now=now)
    if opts.get("none"):
        items, chosen = [], []
    else:
        types = tuple(opts.get("types") or cfg["types"])
        items = candidates(sid, query, viewer=viewer, root=root,
                           use_graph=bool(opts.get("use_graph", True)))
        items = [i for i in items if i["type"] in types]
        if opts.get("flat"):
            chosen = sorted(items, key=lambda i: -int(i.get("ts") or 0))[:5]
        else:
            items = score_items(items, query, use_decay=bool(opts.get("use_decay", True)))
            chosen = select(items, int(cfg["budget"]))
    citations: list[str] = []
    for item in chosen:
        for pid in item.get("provenance") or []:
            if pid not in citations:
                citations.append(pid)
    tokens = sum(estimate_tokens(i["text"]) + 2 for i in chosen)
    return {
        "sid": safe_sid(sid),
        "consumer": consumer,
        "context": {k: query[k] for k in ("concepts", "lesson", "page", "objective", "item")},
        "beliefs": [i for i in chosen if i["type"] == "belief"],
        "facts": [i for i in chosen if i["type"] == "fact"],
        "episodes": [i for i in chosen if i["type"] == "episode"],
        "constraints": list(cfg["constraints"]),
        "citations": citations[:40],
        "token_estimate": tokens,
        "candidate_count": len(items),
        "built_at": int(query["ts"]),
        "ablation": ablation,
        "deterministic": True,
    }


def render_bundle(bundle_dict: dict) -> str:
    """把 Bundle 渲染成可注入 prompt 的紧凑文本（确定性、无 LLM）。"""
    parts: list[str] = []
    for b in bundle_dict.get("beliefs") or []:
        parts.append(f"[信念] {b['text']}")
    for f in bundle_dict.get("facts") or []:
        parts.append(f"[事实/{f.get('kind')}] {f['text']}")
    for e in bundle_dict.get("episodes") or []:
        parts.append(f"[情节] {e['text']}")
    if bundle_dict.get("constraints"):
        parts.append("[约束] " + "；".join(bundle_dict["constraints"]))
    return "\n".join(parts)
