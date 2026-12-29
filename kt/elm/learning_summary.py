"""Deterministic learner-state aggregation for open-ended teaching queries.

Retrieval answers "which old notes look like this query".  A memory system also
has to answer "what does the accumulated evidence say about this learner right
now".  This module builds that second view without an LLM and without reading
benchmark labels: it only aggregates answer/review events already stored in the
ELM ledger.

The overview is returned for *aggregate* teaching intents (weakest concept,
persistent misconception, exam risk, progress, count, etc.) even when the query
does not spell out a concept name.  Otherwise a keyword retriever can never
expose the belief state it already owns.
"""
from __future__ import annotations

import re


INTENT_TERMS = {
    "weakest": ("最需要", "最薄弱", "薄弱", "最差", "优先补", "补哪里", "先补"),
    "persistent": ("反复", "总是错", "老错", "错得最多", "重复出现", "高频错", "一直错"),
    "next_teaching": ("下一节", "下一步", "接下来讲", "先安排", "教学决策", "怎么安排下一"),
    "progress": ("进步", "变化最大", "变化最明显", "提升", "退步", "对比前", "前后"),
    "time_plan": ("时间有限", "只剩", "来不及", "复习时间", "课时有限", "优先安排"),
    "mastery_count": ("多少个", "几个概念", "多少次", "几次", "连续", "掌握情况", "已经掌握", "达标"),
    "correction": ("怎么纠正", "纠正", "讲评", "错因", "错误想法", "怎么讲", "如何纠正"),
    "exam_risk": ("考试", "失分", "风险", "最容易丢分", "最可能错", "得分"),
    "early_evidence": ("最开始", "第一次", "最早", "最初", "早期", "一开始", "刚开始"),
    "adaptation": ("这个学生", "针对他", "针对她", "他的习惯", "她的习惯", "适配", "适合他", "适合她"),
}

_LABELS = {
    "weakest": "薄弱点排序", "persistent": "反复错因排序", "next_teaching": "下一节教学优先级",
    "progress": "前后阶段进步对比", "time_plan": "有限课时优先级", "mastery_count": "掌握状态汇总",
    "correction": "纠错讲评证据", "exam_risk": "考试失分风险排序", "early_evidence": "最早学习证据",
    "adaptation": "个体适配特征", "general": "综合学习状态",
}


def detect_intents(query: str) -> list[str]:
    query = str(query or "")
    found = [name for name, terms in INTENT_TERMS.items() if any(t in query for t in terms)]
    return found or ["general"]


def intent_label(intents: list[str]) -> str:
    return "、".join(_LABELS.get(x, x) for x in intents) or _LABELS["general"]


def _session_number(event: dict) -> int | None:
    session = str(event.get("session") or "")
    digits = re.findall(r"\d+", session)
    if digits:
        return int(digits[-1])
    ts = event.get("ts")
    return int(ts) if isinstance(ts, (int, float)) else None


def _concepts_of(event: dict) -> list[str]:
    payload = event.get("payload") or {}
    values = payload.get("concepts") or payload.get("concept") or []
    if isinstance(values, str):
        values = [values]
    return [str(v).strip() for v in values if str(v).strip()]


def _answer_events(events: list[dict], viewer: str, now: int | None) -> list[dict]:
    allowed = {"student": {"private", "teacher", "class"},
               "teacher": {"teacher", "class"},
               "system": {"private", "teacher", "class", "system"}}.get(viewer, {"private"})
    out = []
    for e in events or []:
        if e.get("type") not in ("answer", "review"):
            continue
        if e.get("scope", "private") not in allowed:
            continue
        if now is not None and int(e.get("ts") or 0) > int(now):
            continue
        out.append(e)
    return out


def _stats(rows: list[dict]) -> tuple[float, float, int]:
    """Return (success_weight, failure_weight, independent_successes)."""
    success = failure = independent = 0
    for event in rows:
        p = event.get("payload") or {}
        if bool(p.get("correct")):
            hints = int(p.get("hints_used") or 0)
            is_review = bool(p.get("is_review")) or event.get("type") == "review"
            success += 1.0 if hints == 0 and not is_review else 0.5
            if hints == 0 and not is_review:
                independent += 1
        else:
            failure += 1.0
    return round(success, 2), round(failure, 2), independent


def _accuracy(success: int, failure: int) -> float | None:
    total = success + failure
    return round(success / total, 3) if total else None


def build_learning_overview(beliefs: object, events: list[dict], query: str,
                            *, viewer: str = "student", now: int | None = None,
                            max_items: int = 14) -> dict:
    """Aggregate stored beliefs and temporal windows for an open-ended query."""
    intents = detect_intents(query)
    answer_events = _answer_events(events, viewer, now)
    by_concept: dict[str, list[dict]] = {}
    for event in answer_events:
        for concept in _concepts_of(event):
            by_concept.setdefault(concept, []).append(event)

    all_sessions = sorted({s for e in answer_events
                           if (s := _session_number(e)) is not None
                           and str(e.get("session") or "").startswith("s")})
    early_cutoff = all_sessions[min(7, len(all_sessions) - 1)] if all_sessions else None
    recent_start = all_sessions[max(0, len(all_sessions) - 4)] if all_sessions else None

    items: list[dict] = []
    dict_values = beliefs.values() if isinstance(beliefs, dict) else (beliefs or [])
    for raw in dict_values:
        if not isinstance(raw, dict) or raw.get("kind") not in (None, "concept"):
            continue
        subject = str(raw.get("subject") or "").strip()
        if not subject or subject in ("课堂事务", "世界事实"):
            continue
        b_events = sorted(by_concept.get(subject, []), key=lambda e: (int(e.get("ts") or 0), int(e.get("seq") or 0)))
        if int(raw.get("attempts") or 0) <= 0 and not b_events:
            continue
        early = [e for e in b_events if early_cutoff is not None
                 and (_session_number(e) or 0) <= early_cutoff]
        recent = [e for e in b_events if recent_start is not None
                  and (_session_number(e) or 0) >= recent_start]
        es, ef, ei = _stats(early)
        rs, rf, ri = _stats(recent)
        e_acc, r_acc = _accuracy(es, ef), _accuracy(rs, rf)
        trend = (round(r_acc - e_acc, 3) if e_acc is not None and r_acc is not None else None)
        misconceptions = []
        for m in (raw.get("misconceptions") or {}).values():
            misconceptions.append({
                "text": str(m.get("text") or "")[:100],
                "count": int(m.get("count") or 0),
                "last_seen": int(m.get("last_seen") or 0),
            })
        misconceptions.sort(key=lambda x: (-x["count"], -x["last_seen"]))
        failed_events = [e for e in b_events if not bool((e.get("payload") or {}).get("correct"))]
        first_fail = failed_events[0] if failed_events else None
        first_fail_text = ""
        if first_fail is not None:
            p = first_fail.get("payload") or {}
            first_fail_text = str(p.get("misconception_text") or p.get("text") or "")[:100]
        items.append({
            "subject": subject, "kind": "concept",
            "status": raw.get("status", "unseen"),
            "mu": raw.get("mu"), "omega": raw.get("omega"),
            "attempts": int(raw.get("attempts") or 0),
            "success": raw.get("success"), "failure": raw.get("failure"),
            "independent": int(raw.get("independent") or 0),
            "transfer": int(raw.get("transfer") or 0),
            "hints": int(raw.get("hints") or 0),
            "consecutive_fail": int(raw.get("consecutive_fail") or 0),
            "consecutive_correct": int(raw.get("consecutive_correct") or 0),
            "consecutive_independent": int(raw.get("consecutive_independent") or 0),
            "misconceptions": misconceptions[:3],
            "first_session": _session_number(b_events[0]) if b_events else None,
            "last_session": _session_number(b_events[-1]) if b_events else None,
            "first_fail_session": _session_number(first_fail) if first_fail is not None else None,
            "first_fail_text": first_fail_text,
            "last_ts": int(b_events[-1].get("ts") or raw.get("updated") or 0) if b_events else 0,
            "early_success": es, "early_fail": ef, "recent_success": rs, "recent_fail": rf,
            "early_independent": ei, "recent_independent": ri, "trend": trend,
            "provenance": list(raw.get("provenance") or [])[-5:],
        })

    if not items:
        return {"intents": intents, "beliefs": [], "total_concepts": 0,
                "mastered_concepts": 0, "early_window": None, "recent_window": None}

    def failure_rate(x):
        return (x["failure"] or 0) / max(1.0, (x["success"] or 0) + (x["failure"] or 0))

    if "progress" in intents:
        def progress_key(x):
            qualified = 0 if (x["early_fail"] > 0 and x["recent_fail"] == 0) else 1
            # Among concepts with resolved early errors, fewer residual
            # failures and a clean recent independent streak are stronger
            # evidence of "progress". Ties keep the larger accuracy gain.
            return (qualified, x["failure"] or 0, x["early_fail"],
                    -x["consecutive_independent"],
                    -(x["trend"] if x["trend"] is not None else -9),
                    -x["recent_independent"], x["subject"])
        items.sort(key=progress_key)
    elif "early_evidence" in intents:
        items.sort(key=lambda x: (x["first_session"] if x["first_session"] is not None else 10**9,
                                  -(x["failure"] or 0), x["subject"]))
    elif "persistent" in intents:
        items.sort(key=lambda x: (-sum(m["count"] for m in x["misconceptions"]),
                                  -(x["failure"] or 0), x["mu"] if x["mu"] is not None else 1.0,
                                  x["subject"]))
    elif "mastery_count" in intents:
        items.sort(key=lambda x: (-x["attempts"], x["subject"]))
    elif "weakest" in intents or "exam_risk" in intents or "next_teaching" in intents or "time_plan" in intents:
        items.sort(key=lambda x: (-x["recent_fail"], -x["failure"], -failure_rate(x),
                                  x["mu"] if x["mu"] is not None else 1.0,
                                  -x["consecutive_fail"], x["subject"]))
    elif "correction" in intents:
        items.sort(key=lambda x: (-sum(m["count"] for m in x["misconceptions"]),
                                  -x["failure"], x["subject"]))
    elif "adaptation" in intents:
        items.sort(key=lambda x: (-x["hints"], -x["consecutive_fail"], -x["failure"], x["subject"]))
    else:
        items.sort(key=lambda x: (-(x["failure"] or 0),
                                  x["mu"] if x["mu"] is not None else 1.0, x["subject"]))

    # For count/overview intents, keep all concepts (up to a safe cap) because
    # an aggregate question cannot be answered from a top-k list alone.
    limit = max(max_items, 24) if "mastery_count" in intents else max_items
    mastered = sum(1 for x in items if x["status"] in ("independent", "transferred", "retained"))
    return {
        "intents": intents,
        "beliefs": items[:limit],
        "total_concepts": len(items),
        "mastered_concepts": mastered,
        "early_window": [all_sessions[0], early_cutoff] if all_sessions else None,
        "recent_window": [recent_start, all_sessions[-1]] if all_sessions else None,
    }


def format_belief_line(item: dict) -> str:
    """One auditable, compact learner-state line for the prompt bundle."""
    def num(value, digits=2):
        return "NA" if value is None else (f"{value:.{digits}f}" if isinstance(value, float) else str(value))

    parts = [
        f"{item.get('subject')}",
        f"状态={item.get('status')}",
        f"掌握度={num(item.get('mu'))}",
        f"作答={item.get('attempts', 0)}次",
        f"成功权重={num(item.get('success'))}",
        f"失败权重={num(item.get('failure'))}",
        f"独立成功={item.get('independent', 0)}",
        f"连续失败={item.get('consecutive_fail', 0)}",
        f"连续成功={item.get('consecutive_correct', 0)}",
        f"连续独立正确={item.get('consecutive_independent', 0)}",
        f"提示次数={item.get('hints', 0)}",
    ]
    if item.get("early_success") is not None:
        parts.append(f"前段成功/失败={item.get('early_success')}/{item.get('early_fail')}")
        parts.append(f"近段成功/失败={item.get('recent_success')}/{item.get('recent_fail')}")
        parts.append(f"近段独立正确={item.get('recent_independent', 0)}")
        if item.get("trend") is not None:
            parts.append(f"正确率变化={item.get('trend'):+.2f}")
    if item.get("last_session") is not None:
        parts.append(f"最近出现课次={item.get('last_session')}")
    if item.get("first_fail_session") is not None:
        parts.append(f"首次出错=第{item.get('first_fail_session')}次课“{item.get('first_fail_text', '')[:60]}”")
    mis = item.get("misconceptions") or []
    if mis:
        parts.append("错因=" + "；".join(
            f"“{m['text']}”×{m['count']}" for m in mis if m.get("text")))
    return "；".join(parts)


def render_overview_header(overview: dict) -> str:
    intents = overview.get("intents") or ["general"]
    label = intent_label(intents)
    total = overview.get("total_concepts", 0)
    mastered = overview.get("mastered_concepts", 0)
    desc = (f"已从历史作答事件重建 {total} 个概念；其中达到独立/迁移/保持状态 {mastered} 个；"
            f"排序依据：{label}。以下为历史估计及来源统计，需结合当前作答核查。")
    if overview.get("early_window"):
        desc += f" 早期窗口=课次{overview['early_window'][0]}-{overview['early_window'][1]}，近期窗口=课次{overview['recent_window'][0]}-{overview['recent_window'][1]}。"
    return desc