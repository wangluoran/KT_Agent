"""KT 的四个只读角色：诊断、readiness、保持预测、不确定性。

所有函数只读交互历史与题库，不写 beliefs/facts/review_schedule。
"""
from __future__ import annotations

import time

from kt.questions.kt_signal import predict_for_targets


def _events(agent, sid: str) -> list[dict]:
    try:
        mem = agent._mem(sid)
        return [h for h in mem.recent_interactions(agent.predictor.history_length)
                if h.get("item") is not None]
    except Exception:  # noqa: BLE001
        return []


def _prob(agent, sid: str, item: dict, cutoff: int | None = None) -> float | None:
    pid = str(item.get("id") or "")
    if not pid:
        return None
    try:
        idx = agent.predictor.bank_index_for(pid)
        if idx is None:
            return None
        events = _events(agent, sid)
        r = agent.predictor.predict_with_history(events, idx, cutoff=cutoff)
        p = float(r.get("prob_correct"))
        return round(p, 4) if 0.0 <= p <= 1.0 else None
    except Exception:  # noqa: BLE001
        return None


def diagnostic(agent, sid: str, items: list[dict], size: int = 6) -> dict:
    """冷启动诊断：优先 P≈0.5，且每个概念最多一道。"""
    rows = []
    seen = set()
    try:
        for h in _events(agent, sid):
            pid = agent.predictor.problem_id_for_index(int(h["item"]))
            if pid:
                seen.add(str(pid))
    except Exception:  # noqa: BLE001
        pass
    for q in items[:160]:
        if str(q.get("id") or "") in seen:
            continue
        p = _prob(agent, sid, q)
        d = float(q.get("difficulty") or 0.5)
        info = (1.0 - abs((p if p is not None else d) - 0.5) / 0.5)
        rows.append({"item": q, "p": p, "info": info})
    rows.sort(key=lambda r: (-r["info"], str(r["item"].get("id"))))
    picked, concepts = [], set()
    for r in rows:
        c = str((r["item"].get("concepts") or ["其他"])[0])
        if c in concepts:
            continue
        concepts.add(c)
        picked.append(r)
        if len(picked) >= max(1, size):
            break
    return {
        "ok": True,
        "history": len(_events(agent, sid)),
        "items": [{
            "problem_id": r["item"].get("id"),
            "text": r["item"].get("text") or "",
            "options": r["item"].get("options") or [],
            "concepts": r["item"].get("concepts") or [],
            "difficulty": r["item"].get("difficulty"),
            "p_correct": r["p"],
            "reason": "诊断：预测接近 0.5，信息量最大" if r["p"] is not None else "诊断：按难度接近 0.5",
        } for r in picked],
    }


def readiness(agent, sid: str, items: list[dict], concept: str, days: int = 0) -> dict:
    """某概念（可用逗号传多个）的 readiness / 保持预测；days>0 预测未来。"""
    parts = [c.strip() for c in str(concept).split(",") if c.strip()]
    if len(parts) > 1:
        rs = [readiness(agent, sid, items, c, days=days) for c in parts]
        ps = [r["p_correct"] for r in rs if r.get("p_correct") is not None]
        avg = round(sum(ps) / len(ps), 4) if ps else None
        return {"ok": True, "concept": concept, "concepts": parts, "days": days,
                "p_correct": avg, "n_items": sum(r.get("n_items", 0) for r in rs),
                "n_predicted": sum(r.get("n_predicted", 0) for r in rs),
                "band": ("ready" if avg is not None and 0.6 <= avg <= 0.8
                         else "hard" if avg is not None and avg < 0.45
                         else "easy" if avg is not None and avg > 0.9 else "unknown"),
                "history": len(_events(agent, sid))}
    concept = parts[0] if parts else concept
    subset = [q for q in items if concept in (q.get("concepts") or [])]
    cutoff = int(time.time() + days * 86400) if days else None
    ps = [_prob(agent, sid, q, cutoff=cutoff) for q in subset]
    ps = [p for p in ps if p is not None]
    avg = round(sum(ps) / len(ps), 4) if ps else None
    return {
        "ok": True,
        "concept": concept,
        "days": days,
        "p_correct": avg,
        "n_items": len(subset),
        "n_predicted": len(ps),
        "band": ("ready" if avg is not None and 0.6 <= avg <= 0.8
                 else "hard" if avg is not None and avg < 0.45
                 else "easy" if avg is not None and avg > 0.9 else "unknown"),
        "history": len(_events(agent, sid)),
    }


def uncertainty(agent, sid: str, item: dict) -> dict:
    p = _prob(agent, sid, item)
    h = len(_events(agent, sid))
    return {"ok": True, "p_correct": p, "history": h,
            "confidence": "low" if h < 3 else ("medium" if h < 10 else "high")}


def concept_probabilities(agent, sid: str, items: list[dict], concepts: list[str],
                          days: int = 0) -> dict[str, float]:
    out = {}
    for c in concepts:
        r = readiness(agent, sid, items, c, days=days)
        if r.get("p_correct") is not None:
            out[c] = r["p_correct"]
    return out
