"""Deterministic, evidence-backed teaching traces; excerpts are not inferred facts."""
from __future__ import annotations

import re

PENDING = re.compile(r"没[有]?讲完|没[有]?分析完|未完成|下次.{0,8}(继续|讨论|核查)|之后.{0,6}(检查|核查)|先.{0,6}(暂停|保存|保留)|稍后.{0,6}继续")
CLOSED = re.compile(r"没有别的问题|这[道个].{0,4}(完成了|弄懂了)|不用继续|已解决")


def text_of(event):
    p = event.get("payload") or {}
    patch = p.get("state_patch") or {}
    state = patch.get("state") or {}
    return str(p.get("text") or p.get("content") or p.get("message") or
               p.get("question") or p.get("work") or p.get("response") or
               patch.get("last_guidance") or state.get("question") or "").strip()


def labels_of(event):
    p = event.get("payload") or {}
    values = p.get("concepts") or p.get("concept") or p.get("subject") or []
    if isinstance(values, str):
        values = [values]
    return [str(c).strip() for c in values if str(c).strip()]


def describe(events):
    """Keep meaningful utterances with source and scope, including pending work."""
    excerpts = []
    for e in events:
        if e.get("type") not in ("tutor_turn", "self_report", "teacher_note", "help"):
            continue
        text = text_of(e)
        if not text:
            continue
        p = e.get("payload") or {}
        role = str(p.get("role") or p.get("speaker") or
                   ("student" if e["type"] == "self_report" else "teacher" if e["type"] == "teacher_note" else "record"))
        excerpts.append({"text": text[:360], "role": role, "event_id": e["id"],
                         "scope": e.get("scope", "private"), "ts": e["ts"]})
    pending, pending_ids = "", []
    for index, x in enumerate(excerpts):
        if CLOSED.search(x["text"]):
            pending, pending_ids = "", []
        if PENDING.search(x["text"]):
            context = excerpts[max(0, index - 2):index + 1]
            pending = "；".join(y["text"] for y in context)[:520]
            pending_ids = [y["event_id"] for y in context]
    # Guided tutoring exposes its lifecycle explicitly; prefer it to phrase cues.
    for e in events:
        p = e.get("payload") or {}
        patch = p.get("state_patch") or {}
        if p.get("action") == "start" and (patch.get("state") or {}).get("question"):
            pending = str(patch["state"]["question"])[:520]
            pending_ids = [e["id"]]
        if patch.get("phase") in ("completed", "complete", "closed"):
            pending, pending_ids = "", []
    # Preserve start/last, student statements, and pending evidence without copying
    # whole histories into every summary. Remaining original events remain in ledger.
    selected = excerpts[:1] + [x for x in excerpts if x["role"] in ("student", "user")][-3:] + excerpts[-2:]
    seen = set()
    selected = [x for x in selected if not (x["event_id"] in seen or seen.add(x["event_id"]))]
    return selected, pending, pending_ids


def summary(events, statistical_summary):
    excerpts, pending, pending_ids = describe(events)
    if not excerpts:
        return statistical_summary, excerpts, pending, pending_ids
    parts = [statistical_summary] if any(e.get("type") in ("answer", "review") for e in events) else ["本次有教学交流，尚无有效作答记录。"]
    parts.extend(f"{x['role']}记录：{x['text'][:130]}" for x in excerpts[:4])
    if pending:
        parts.append("待继续核查：" + pending[:180])
    return "；".join(parts), excerpts, pending, pending_ids
