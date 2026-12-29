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
import re
from pathlib import Path

from kt.elm import facts as facts_mod
from kt.elm import governance
from kt.elm import learning_summary
from kt.elm import graph as graph_mod
from kt.elm import io_utils
from kt.elm.belief_store import BeliefStore
from kt.elm.consolidate import Consolidator
from kt.elm.episode import EpisodeStore
from kt.elm.facts import FactStore
from kt.elm.schema import safe_sid
from kt.paths import STUDENTS_DIR
from kt.elm import teaching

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
            "按当前子技能匹配历史证据；老师讲过或一次提示后答对不等于独立掌握",
            "若同一子技能有后续失败记录，不要重复失败讲法；较新的更正/结果优先",
            "掌握证据充分时先让学生尝试并给最小提示；证据冲突时核对原始记录与物理事实",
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
    subskills = context.get("subskills") or context.get("skill_ids") or []
    if isinstance(subskills, str):
        subskills = [subskills]
    normalized_skills = []
    for skill in subskills if isinstance(subskills, list) else []:
        value = (skill.get("id") or skill.get("name")) if isinstance(skill, dict) else skill
        if str(value or "").strip():
            normalized_skills.append(str(value).strip())
    return {
        "concepts": [str(c).strip() for c in concepts if str(c).strip()],
        "subskills": list(dict.fromkeys(normalized_skills))[:12],
        "lesson": str(context.get("lesson") or ""),
        "page": str(context.get("page") or ""),
        "objective": str(context.get("objective") or context.get("objective_id") or ""),
        "item": str(context.get("item") or context.get("item_id") or ""),
        "query": str(context.get("query") or context.get("text") or ""),
        "ts": int(now if now is not None else time.time()),
    }


def _belief_item(b: dict, query: dict, now: int) -> dict:
    text = (f"「{b['subject']}」证据状态 {b['status']}；系统估计 μ={b['mu']:.2f}"
            f"（非测验成绩，不能据此断言掌握）；证据置信估计 {b['omega']:.2f}")
    if b.get("misconceptions"):
        top = max(b["misconceptions"].values(), key=lambda m: int(m.get("last_seen", 0)))
        text += f"；最近记录的历史错因：{top.get('text') or top.get('id')}（累计{top.get('count')}次，不自动等于当前错因）"
    if int(b.get("consecutive_correct", 0)) >= 3:
        text += "；近期连续正确，历史错因已有改善证据，仍需新情境核查"
    return {
        "id": "belief::" + str(b.get("kind", "concept")) + "::" + b["subject"],
        "type": "belief",
        "kind": b.get("kind", "concept"),
        "subject": b["subject"],
        "text": text,
        "status": b["status"],
        "mu": b["mu"],
        "omega": b["omega"],
        "epistemic_type": "derived_estimate",
        "count": float(b["success"]) + float(b["failure"]),
        "independent": int(b.get("independent", 0)),
        "transfer": int(b.get("transfer", 0)),
        "hinted_successes": int(b.get("help", 0)),
        "consecutive_fail": int(b.get("consecutive_fail", 0)),
        "misconceptions": [
            {"text": str(m.get("text") or m.get("id") or ""),
             "count": int(m.get("count", 0)), "provenance": list(m.get("provenance") or [])[-8:]}
            for m in sorted((b.get("misconceptions") or {}).values(),
                            key=lambda x: int(x.get("last_seen", 0)), reverse=True)[:3]
        ],
        "ts": int(b.get("updated") or 0),
        "provenance": list(b.get("provenance") or [])[-10:],
    }


def _fact_item(f: dict, query: dict) -> dict:
    return {
        "id": f["id"], "type": "fact", "kind": f.get("kind"), "subject": f.get("subject"),
        "object": f.get("object", ""), "version": f.get("version", 0),
        "misconception_id": f.get("misconception_id", ""),
        "text": f.get("text", ""), "status": f.get("status"), "omega": float(f.get("omega", 0.5)),
        "count": float(f.get("count", 1)), "ts": int(f.get("last_confirmed") or f.get("created") or 0),
        "provenance": list(f.get("provenance") or [])[-10:],
        "epistemic_type": "self_report" if f.get("kind") == "self_assessment" else "evidence_derived",
        "evidence_state": f.get("evidence_state", ""),
    }


def _episode_item(ep: dict, query_text: str = "") -> dict:
    excerpts = list(ep.get("excerpts") or [])
    ranked_excerpts = []
    for excerpt in excerpts:
        text = str(excerpt.get("text") or "").strip()
        if not text:
            continue
        rel = _overlap(query_text, text) if query_text else 0.0
        ranked_excerpts.append((rel, int(excerpt.get("ts") or 0), excerpt))
    ranked_excerpts.sort(key=lambda row: (-row[0], -row[1], row[2].get("event_id", "")))
    selected = [row[2] for row in ranked_excerpts if row[0] > 0][:2]
    if not selected and ranked_excerpts:
        # Exact concept/session matching can still be useful when terminology
        # differs, but its text remains tightly bounded to two source excerpts.
        selected = [row[2] for row in ranked_excerpts[:2]]
    if selected:
        text = "；".join(f"{x.get('role', '记录')}：{str(x.get('text') or '')[:260]}" for x in selected)
        provenance = [x.get("event_id") for x in selected if x.get("event_id")]
    else:
        # Legacy episodes may not contain excerpt-level provenance. Keep only a
        # short labelled summary; never expand an old whole-session paragraph.
        text = str(ep.get("summary", ""))[:220]
        provenance = list(ep.get("provenance") or [])[-2:]
    return {
        "id": ep["id"], "type": "episode", "subject": "、".join(ep.get("concepts") or []),
        "text": text, "status": "recorded", "omega": 0.8,
        "count": float((ep.get("outcome") or {}).get("answers", 1)),
        "ts": int(ep.get("ended") or 0), "lesson": ep.get("lesson", ""),
        "concepts": list(ep.get("concepts") or []),
        "provenance": provenance,
        "epistemic_type": "source_excerpt",
        "excerpt_count": len(selected),
        "pending_task": ep.get("pending_task", ""),
    }


def _overlap(a: str, b: str) -> float:
    def grams(value):
        value = re.sub(r"\s+", "", value.lower())
        return {value[i:i+2] for i in range(max(0, len(value)-1))}
    aa, bb = grams(a), grams(b)
    return len(aa & bb) / max(1, len(aa))


_QF_STOP = set("who what which where when why how is are was were the a an of in on at to for by with from did does do has have had this that these those as and or not name current year what's whom whose".split())


def _qftokens(text: str) -> set[str]:
    return {w for w in re.findall(r"[a-z0-9]+", str(text or "").lower()) if len(w) > 2 and w not in _QF_STOP}


def _world_facts_multihop(facts: list[dict], query_text: str, concepts: list[str], max_depth: int = 3) -> list[tuple[dict, int, int]]:
    """世界事实多跳扩展：先按问题词召回锚点，再沿 object -> 下一跳事实 做 BFS。"""
    wf = [f for f in facts if f.get("kind") == "world_fact" and f.get("status") != "retired"]
    if not wf:
        return []
    q_tokens = _qftokens(query_text)
    scored = []
    for f in wf:
        ftxt = (str(f.get("text") or "") + " " + str(f.get("subject") or "") + " " + str(f.get("object") or "")).lower()
        hits = len(q_tokens & _qftokens(ftxt))
        if any(str(c) in ftxt for c in concepts if c and c != "世界事实"):
            hits += 5
        if hits:
            scored.append((hits, f))
    scored.sort(key=lambda x: (-x[0], -int(x[1].get("version") or 0)))
    selected: dict[str, tuple[dict, int, int]] = {}
    frontier = []
    seeds = [(h, f) for h, f in scored if h >= 2][:4] or scored[:1]
    if scored and seeds:
        top_hits = max(h for h, _ in seeds)
        seeds = [(h, f) for h, f in seeds if h >= top_hits - 1][:2]
    for hits, f in seeds:
        selected[f["id"]] = (f, max(1, hits), 0)
        frontier.append(f)
    new_frontier = frontier
    for depth in range(1, max_depth + 1):
        nxt = []
        for src in new_frontier[:6]:
            obj = str(src.get("object") or "").strip().strip(".,;\"'")
            if len(obj) < 2:
                continue
            ol = obj.lower()
            otoks = _qftokens(ol)
            matched = 0
            for g in wf:
                if g["id"] in selected:
                    continue
                gtxt = (str(g.get("text") or "") + " " + str(g.get("subject") or "") + " " + str(g.get("object") or "")).lower()
                ok = ol in gtxt
                if not ok and otoks:
                    gh = len(otoks & _qftokens(gtxt))
                    ok = gh >= max(1, min(2, len(otoks))) and (len(otoks) <= 2 or gh / len(otoks) >= 0.6)
                if ok:
                    base_ov = max(1, selected[src["id"]][1] - depth)
                    selected[g["id"]] = (g, base_ov, depth)
                    nxt.append(g)
                    matched += 1
                    if matched >= 4:
                        break
        if not nxt:
            break
        new_frontier = nxt
    return [(f, ov, depth) for f, ov, depth in selected.values()]


def candidates(sid: str, query: dict, viewer: str = "student",
               root: str | Path | None = None, use_graph: bool = True) -> list[dict]:
    root = Path(root) if root is not None else STUDENTS_DIR
    now = int(query["ts"])
    concepts = query["concepts"]
    allowed = SCOPE_BY_VIEWER.get(viewer, {"private"})

    out: list[dict] = []
    beliefs = BeliefStore(root).load(sid).get("beliefs") or {}
    forgotten_mids = {
        str(r.get("misconception_id") or "")
        for r in (governance.load_tombstones(sid, root).get("facts") or [])
    } - {""}
    for b in beliefs.values():
        if b.get("kind") not in ("concept", "skill"):
            continue
        if forgotten_mids and b.get("misconceptions"):
            # 信念重建后可能重新带上已遗忘错因的文字；召回时按 tombstone 屏蔽。
            b = dict(b)
            b["misconceptions"] = {
                k: v for k, v in (b.get("misconceptions") or {}).items()
                if str(k) not in forgotten_mids
            }
        subject = b.get("subject", "")
        matched = (subject in concepts if b.get("kind") == "concept" else
                   subject in query.get("subskills", []))
        if (matched or (b.get("kind") == "concept" and query["objective"] and subject == query["objective"]) or
                (b.get("kind") == "concept" and query["query"] and subject in query["query"])):
            out.append(_belief_item(b, query, now))

    facts = facts_mod.active(FactStore(root).load(sid), now)
    world_added = set()
    if any(f.get("kind") == "world_fact" for f in facts):
        for f, hits, depth in _world_facts_multihop(facts, str(query.get("query") or ""), concepts):
            if f.get("scope") not in allowed or f["id"] in world_added:
                continue
            item = _fact_item(f, query)
            item["query_overlap"] = hits
            item["multi_hop_depth"] = depth
            world_added.add(f["id"])
            out.append(item)
    for f in facts:
        if f.get("scope") not in allowed or f.get("kind") == "world_fact":
            continue
        if f.get("subject") in concepts and f["id"] not in world_added:
            out.append(_fact_item(f, query))

    # 纯世界事实查询不需要扫学习者情节（大批量陈述时 episodes 的逐条摘录重叠会拖慢检索）
    episodes = [] if concepts == ["世界事实"] else EpisodeStore(root).load(sid)
    query_text = " ".join([*concepts, query["query"]])
    wants_resume = bool(re.search(r"继续|上次|没.*完|接着", query["query"]))
    for ep in episodes[-40:]:
        if ep.get("redacted"):
            continue
        if ep.get("scope") not in allowed:
            continue
        if int(ep.get("ended", 0)) > now:
            continue
        lexical = _overlap(query_text, ep.get("summary", "")) if query_text else 0
        match = bool(set(ep.get("concepts") or []) & set(concepts))
        if query["lesson"] and ep.get("lesson") == query["lesson"]:
            out.append(_episode_item(ep, query_text))
        elif match or lexical > 0 or (wants_resume and ep.get("pending_task")):
            item = _episode_item(ep, query_text)
            item["query_overlap"] = lexical
            item["resume_match"] = wants_resume and bool(ep.get("pending_task"))
            if item["resume_match"]:
                # Excerpt records pending work, not a permanent unresolved diagnosis.
                item["text"] = "历史待继续记录（需核查之后是否已解决）：" + ep["pending_task"][:260]
                item["provenance"] = list(ep.get("pending_provenance") or item["provenance"])
            out.append(item)

    # 图扩展：相邻概念的事实/情节，带 0.6 相关性折扣
    graph = Consolidator(root).load_graph(sid) if use_graph and concepts != ["世界事实"] else {"nodes": [], "edges": []}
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
        keys = query.get("subskills", []) if item.get("kind") == "skill" else query["concepts"]
        return 1.0 if item["subject"] in keys else 0.6
    if item["type"] == "fact":
        if item.get("subject") in query["concepts"] and not item.get("is_neighbor"):
            return 1.0 if item.get("kind") != "misconception" else 0.95
        if item.get("kind") == "world_fact":
            base = min(1.0, 0.25 + 0.15 * float(item.get("query_overlap") or 0))
            depth = item.get("multi_hop_depth")
            if depth is not None and int(depth) > 0:
                base = min(1.0, base + max(0.05, min(0.55, 0.45 + 0.03 * int(depth))))
            return base
        return 0.6
    if item["type"] == "episode":
        if item.get("resume_match"):
            return 1.15
        if query["lesson"] and item.get("lesson") == query["lesson"]:
            return 1.0
        qc, ic = set(query["concepts"]), set(item.get("concepts") or [])
        if not qc:
            return item.get('query_overlap', 0)
        return max(0.9 * len(qc & ic) / max(1, len(qc)), item.get("query_overlap", 0))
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
        graph_bonus = 1.0 if (item.get("subject") in query["concepts"] or
                              (query['lesson'] and item.get("lesson") == query["lesson"])) else 0.0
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
    # 世界事实候选只做分数排序：逐条 difflib 去重在上千条陈述下是 O(N^2) 级别，且版本覆盖已保证不矛盾
    if items and all(it.get("kind") == "world_fact" for it in items):
        out, used = [], 0
        for it in sorted(items, key=lambda x: (-x["score"], x["id"])):
            cost = estimate_tokens(it["text"]) + 2
            if budget and used + cost > budget:
                continue
            out.append(it); used += cost
        return out
    pool = sorted(items, key=lambda x: (-x["score"], x["id"]))
    chosen: list[dict] = []
    used = 0
    while pool:
        best = None
        best_val = -1e9
        for item in pool:
            if item.get("kind") == "world_fact":
                redundancy = 0.0
            else:
                redundancy = max([facts_mod.similarity(item["text"], c["text"])
                                  for c in chosen if c.get("kind") != "world_fact"] or [0.0])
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
        "context": {k: query[k] for k in ("concepts", "subskills", "lesson", "page", "objective", "item")},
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
    learner_state = bundle_dict.get('learning_state') or {}
    if learner_state:
        parts.append('[学习状态判定/' + str(learner_state.get('status', 'unknown')) + '] ' +
                     str(learner_state.get('message', '')))
        ls_beliefs = learner_state.get('beliefs') or []
        if ls_beliefs and (learner_state.get('route') == 'aggregate_learning_state'
                           or not bundle_dict.get('beliefs')):
            for index, item in enumerate(ls_beliefs, 1):
                label = '技能' if item.get('kind') == 'skill' else '概念'
                parts.append(f"[学习状态/{label}#{index}] " + learning_summary.format_belief_line(item))
    for evidence in bundle_dict.get('retrieved_evidence', []):
        link = '/邻接结果' if evidence.get('context_link') else ''
        parts.append('[召回原始证据/' + str(evidence.get('role', 'record')) + link +
                     '/来源:' + ','.join(evidence.get('provenance', [])) + '] ' + evidence['text'])
    for b in bundle_dict.get("beliefs") or []:
        parts.append(f"[信念] {b['text']}")
    for f in bundle_dict.get("facts") or []:
        prefix = "学生自述/未独立验证" if f.get("kind") == "self_assessment" else f"事实/{f.get('kind')}"
        parts.append(f"[{prefix}] {f['text']}")
    for e in bundle_dict.get("episodes") or []:
        parts.append(f"[情节] {e['text']}")
    for p in bundle_dict.get("procedures") or []:
        strength = {"single_success": "仅一次已核验成功，证据有限", "limited_observations": "少量已核验观察",
                    "repeated_observations": "有重复观察，仍非因果验证", "no_verified_success": "没有已核验成功"}.get(p.get("evidence_strength"), "未知")
        parts.append("[教学经验/非因果结论] 情境：" + p["trigger"] +
                     "；条件：" + "；".join(p["conditions"]) +
                     "；可参考步骤：" + "；".join(p["steps"]) +
                     "；失败边界：" + "；".join(p["failure_boundaries"]) +
                     "；证据强度：" + strength +
                     "；情境统计：" + str(p.get("context_statistics", {})) +
                     f"；已验证结果：成功{p['successes']}次/失败{p['failures']}次；仍需核查本次适用性。")
        for contrast in p.get("contrasts", [])[:2]:
            parts.append("[对照尝试/曾未通过核验，非无效性证明] " + "；".join(contrast["steps"]))
    if bundle_dict.get("constraints"):
        parts.append("[约束] " + "；".join(bundle_dict["constraints"]))
    return "\n".join(parts)
