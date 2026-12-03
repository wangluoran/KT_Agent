"""学生叠加层：把 ELM 的信念/事实叠加到概念节点上，不写回全局图。"""
from __future__ import annotations

import time

MASTERED = {"independent", "transferred", "retained"}


def build_overlay(graph: dict, beliefs: list[dict] | dict, facts: list[dict],
                  now: int | None = None, due: dict | None = None) -> dict:
    now = int(now if now is not None else time.time())
    if isinstance(beliefs, dict):
        beliefs = list(beliefs.values())
    bmap = {str(b.get("subject")): b for b in beliefs if b.get("kind") == "concept"}
    due = due or {}
    misc = {}
    for f in facts or []:
        if f.get("kind") != "misconception":
            continue
        subj = str(f.get("subject") or "")
        misc[subj] = misc.get(subj, 0) + 1

    overlay = {}
    for n in graph.get("nodes") or []:
        if n.get("type") != "concept":
            continue
        name = str(n.get("label") or "")
        b = bmap.get(name)
        if not b:
            overlay[n["id"]] = {
                "m": None, "status": "unseen", "omega": None,
                "has_evidence": False, "active_misconceptions": 0,
                "last_seen": 0, "reason": "未开始",
            }
            continue
        status = str(b.get("status") or "unseen")
        m = float(b.get("mu") or 0.0)
        reason = "有证据"
        if status == "unstable":
            reason = "连续失败，掌握不稳定"
        elif misc.get(name):
            reason = f"有 {misc[name]} 条活跃错因"
        elif status == "unseen":
            reason = "未开始"
        elif m < 0.45:
            reason = "掌握度偏低"
        elif status in MASTERED:
            reason = "已有独立/迁移/保持证据"
        item_due = due.get(name) or {}
        overlay[n["id"]] = {
            "m": round(m, 3), "status": status,
            "omega": round(float(b.get("omega") or 0.0), 3),
            "has_evidence": True,
            "active_misconceptions": misc.get(name, 0),
            "last_seen": int(b.get("updated") or 0),
            "due": bool(item_due),
            "review_interval": int(item_due.get("interval") or 0),
            "reason": reason,
        }
    return overlay
