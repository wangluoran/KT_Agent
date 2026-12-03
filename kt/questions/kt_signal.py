"""KT 特征：只为出题提供 P(correct)，不写学生状态。"""
from __future__ import annotations


def predict_for_targets(agent, sid: str, items: list[dict], targets: list[dict],
                        limit: int = 160) -> dict[str, float]:
    """对与目标概念相关的题预测 P(correct)；返回 {problem_id: p}。

    - 只读该生交互历史；
    - 未向量化/异常题跳过；
    - 每轮最多 limit 道，避免一次计划做过多前向。
    """
    try:
        predictor = agent.predictor
    except Exception:  # noqa: BLE001
        return {}
    concepts = set()
    for t in targets or []:
        for c in (t.get("concept_ids") or [t.get("concept")]):
            if c:
                concepts.add(str(c))
    if not concepts:
        return {}
    pool = []
    for q in items or []:
        qs = {str(c) for c in (q.get("concept_ids") or q.get("concepts") or [])}
        if qs & concepts:
            pool.append(q)
        if len(pool) >= limit:
            break
    if not pool:
        return {}
    try:
        mem = agent._mem(sid)
        hist = mem.recent_interactions(predictor.history_length)
        events = [h for h in hist if h.get("item") is not None]
    except Exception:  # noqa: BLE001
        events = []
    out: dict[str, float] = {}
    for q in pool:
        pid = str(q.get("id") or "")
        if not pid:
            continue
        try:
            idx = predictor.bank_index_for(pid)
            if idx is None:
                continue
            r = predictor.predict_with_history(events, idx)
            p = float(r.get("prob_correct"))
            if 0.0 <= p <= 1.0:
                out[pid] = round(p, 4)
        except Exception:  # noqa: BLE001
            continue
    return out
