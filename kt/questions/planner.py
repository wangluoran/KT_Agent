"""ELM 出题规划器（Q2）：从 beliefs/facts/episodes + 先修图选目标，再选题。"""
from __future__ import annotations

from kt.graph.overlay import build_overlay
from kt.graph.query import unmet_prereqs
from kt.questions.model import normalize_item
from kt.questions.validate import validate_item
from kt.questions.pipeline import is_visible

MASTERED = {"independent", "transferred", "retained"}
VISIBLE_STATUS = {None, "", "published", "verified"}


def _beliefs(value) -> list[dict]:
    if isinstance(value, dict):
        value = list(value.values())
    return [b for b in (value or []) if b.get("kind") == "concept"]


def _recent(episodes: list[dict], limit: int = 4) -> tuple[set[str], set[str]]:
    concepts: set[str] = set()
    items: set[str] = set()
    for ep in (episodes or [])[-limit:]:
        for c in (ep.get("concepts") or []):
            if str(c).strip():
                concepts.add(str(c).strip())
        for k in ("item", "problem_id"):
            if ep.get(k):
                items.add(str(ep[k]))
    return concepts, items


def _integration_targets(graph: dict, overlay: dict, limit: int = 2) -> list[dict]:
    """已稳概念之间的跨章节综合目标：两个概念都掌握后才出现。"""
    names = {n["id"]: n.get("label") for n in graph.get("nodes") or []}
    out, seen = [], set()
    for e in graph.get("edges") or []:
        if not e.get("cross_chapter"):
            continue
        a, b = e.get("source"), e.get("target")
        if not a or not b or a == b:
            continue
        key = tuple(sorted((a, b)))
        if key in seen:
            continue
        oa, ob = overlay.get(a) or {}, overlay.get(b) or {}
        if oa.get("status") not in MASTERED or ob.get("status") not in MASTERED:
            continue
        seen.add(key)
        na, nb = names.get(a, a), names.get(b, b)
        out.append({
            "concept": f"{na} × {nb}", "id": f"integration:{a}|{b}",
            "concept_ids": [na, nb], "priority": 1.25,
            "m": round((float(oa.get("m") or 0) + float(ob.get("m") or 0)) / 2, 3),
            "status": "integration", "reason_code": "integration",
            "reason": f"跨章节综合：{na} × {nb}",
            "for_concept": na, "misconception": "", "context": "",
            "unmet_prereqs": [],
        })
        if len(out) >= limit:
            break
    return out


def build_targets(elm, sid: str, graph: dict, limit: int = 6,
                  now: int | None = None) -> list[dict]:
    """按 ELM 状态与图先修关系产出目标，带 reason 与先修信息。"""
    beliefs = _beliefs(elm.beliefs(sid, "concept")) if elm is not None else []
    facts = elm.facts(sid, now=now) if elm is not None else []
    episodes = elm.episodes(sid) if elm is not None else []
    overlay = build_overlay(graph, beliefs, facts, now=now)
    recent_concepts, _ = _recent(episodes)

    misc: dict[str, list[str]] = {}
    for f in facts:
        if f.get("kind") == "misconception" and f.get("subject"):
            misc.setdefault(str(f["subject"]), []).append(str(f.get("text") or ""))

    node_by_id = {n["id"]: n for n in graph.get("nodes") or []}
    picks: dict[str, dict] = {}

    for n in graph.get("nodes") or []:
        if n.get("type") != "concept" or n.get("source") != "course":
            continue
        name = str(n.get("label") or "")
        ov = overlay.get(n["id"]) or {}
        status = str(ov.get("status") or "unseen")
        if status in MASTERED and not misc.get(name):
            continue

        unmet = unmet_prereqs(graph, name, overlay)
        if unmet:
            pre = unmet[0]
            pname = pre["label"]
            pid = pre["id"]
            # 前置本身还有前置时，不要推荐它；更底层的根会作为目标出现
            if unmet_prereqs(graph, pname, overlay):
                continue
            if pname in picks:
                continue
            picks[pname] = {
                "concept": pname, "id": pid, "priority": round(0.75 + (1 - float(pre.get("m") or 0)) * 0.2, 3),
                "m": pre.get("m"), "status": pre.get("status", "unseen"),
                "reason_code": "prerequisite",
                "reason": f"先补「{pname}」，它是「{name}」的前置",
                "for_concept": name, "misconception": "", "context": "",
                "unmet_prereqs": [],
            }
            continue

        m = ov.get("m")
        ev = bool(ov.get("has_evidence"))
        n_misc = len(misc.get(name, []))
        score = (1.0 - (float(m) if m is not None else 0.0))
        if status == "unstable":
            score += 0.30
        if n_misc:
            score += min(2, n_misc) * 0.15
        if not ev:
            score += 0.10
        if name in recent_concepts:
            score -= 0.20
        if status == "attempted":
            score += 0.05

        if n_misc:
            code = "misconception"
            reason = f"「{name}」有 {n_misc} 条活跃错因" + (f"：{misc[name][0][:40]}" if misc[name][0] else "")
        elif status == "unstable":
            code, reason = "unstable", f"「{name}」最近连续失败，先稳定"
        elif not ev:
            code, reason = "weak_concept", f"「{name}」还没开始"
        else:
            code, reason = "weak_concept", f"「{name}」掌握估计 {float(m or 0):.2f}，优先补"
        picks[name] = {
            "concept": name, "id": n["id"], "priority": round(score, 3),
            "m": m, "status": status, "reason_code": code, "reason": reason,
            "for_concept": name,
            "misconception": misc[name][0] if n_misc else "",
            "context": "",
            "unmet_prereqs": [],
        }

    out = sorted(picks.values(), key=lambda x: (
        -x["priority"], int(node_by_id.get(x["id"], {}).get("order", 9999)), x["concept"]))
    integrations = _integration_targets(graph, overlay, limit=2)
    keep = max(0, limit - len(integrations))
    return (integrations + out[:keep])[:max(1, limit)]


def select_items(targets: list[dict], items: list[dict], stats: dict | None = None,
                 limit: int = 8, recent_ids: set[str] | None = None,
                 kt_probs: dict[str, float] | None = None) -> list[dict]:
    """按目标优先级、难度匹配、新颖度、family 多样性选题。"""
    stats = stats or {}
    recent_ids = recent_ids or set()
    by_concept = {t["concept"]: t for t in targets if t.get("reason_code") != "integration"}
    integrations = [t for t in targets if t.get("reason_code") == "integration"]
    if not by_concept and not integrations:
        return []
    scored: list[dict] = []
    for raw in items:
        if not is_visible(raw):
            continue
        status = raw.get("status")
        if status not in VISIBLE_STATUS:
            continue
        item = normalize_item(raw, status=str(raw.get("status") or "published"))
        check = validate_item(item)
        if not check["ok"]:
            continue
        all_concepts = list(item.get("concept_ids") or [])
        t = None
        for it in integrations:
            if all(c in all_concepts for c in it.get("concept_ids") or []):
                t = it
                break
        concepts = [c for c in all_concepts if c in by_concept]
        if t is None:
            if not concepts:
                continue
            t = by_concept[concepts[0]]
        elif not concepts:
            concepts = list(t.get("concept_ids") or [])
        target_m = float(t.get("m") or 0.0)
        target_diff = max(0.15, min(0.9, target_m + 0.15))
        gap = abs(float(item.get("difficulty") or 0.5) - target_diff)
        pid = str(item.get("id"))
        st = stats.get(pid) or {}
        seen = int(st.get("seen", 0))
        score = float(t["priority"]) - 0.6 * gap
        p_correct = (kt_probs or {}).get(pid)
        if p_correct is not None:
            # KT 只作为特征：0.6–0.8 区间不罚，偏离区间才降权
            band_penalty = 0.0 if 0.6 <= p_correct <= 0.8 else min(1.0, abs(p_correct - 0.7) / 0.3)
            score -= 0.9 * band_penalty
        if seen:
            score -= min(0.30, 0.02 * seen)
        if pid in recent_ids:
            score -= 0.35
        fam = str(item.get("family_id") or concepts[0])
        scored.append({"item": item, "target": t, "score": round(score, 3), "family": fam,
                       "concept": concepts[0], "p_correct": p_correct})
    # KT 有预测时优先落在 0.6–0.8；没有合适题再退到 0.45–0.9，最后才用全池
    with_p = [r for r in scored if r.get("p_correct") is not None]
    band = [r for r in with_p if 0.6 <= float(r["p_correct"]) <= 0.8]
    ok = [r for r in with_p if 0.45 <= float(r["p_correct"]) <= 0.9]
    if band:
        scored = band + [r for r in scored if r.get("p_correct") is None]
    elif ok:
        scored = ok + [r for r in scored if r.get("p_correct") is None]
    scored.sort(key=lambda x: (-x["score"], str(x["item"].get("id"))))
    picked: list[dict] = []
    per_concept: dict[str, int] = {}
    families: set[str] = set()
    for row in scored:
        if len(picked) >= limit:
            break
        c = row["concept"]
        if per_concept.get(c, 0) >= 2:
            continue
        if row["family"] in families:
            continue
        per_concept[c] = per_concept.get(c, 0) + 1
        families.add(row["family"])
        t = row["target"]
        picked.append({
            "item": row["item"], "target_concept": c,
            "reason_code": t["reason_code"], "reason": t["reason"],
            "score": row["score"], "p_correct": row.get("p_correct"),
        })
    return picked


def plan_daily(elm, sid: str, graph: dict, items: list[dict], stats: dict | None = None,
               limit: int = 8, now: int | None = None, kt_provider=None) -> dict:
    targets = build_targets(elm, sid, graph, limit=max(3, limit), now=now)
    episodes = elm.episodes(sid) if elm is not None else []
    _, recent_ids = _recent(episodes)
    kt_probs = None
    if kt_provider is not None:
        try:
            kt_probs = kt_provider(items, targets)
        except Exception:  # noqa: BLE001
            kt_probs = None
    picks = select_items(targets, items, stats=stats, limit=limit, recent_ids=recent_ids,
                         kt_probs=kt_probs)
    return {"targets": targets, "picks": picks, "kt_count": len(kt_probs or {})}
