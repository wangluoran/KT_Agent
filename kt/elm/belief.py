"""信念推导：事件 → 概念/目标状态。

全部是纯函数：给定事件序列必然得到同样的信念（可用哈希校验）。
LLM 不参与此过程，保证结论可解释、可重放。
"""
from __future__ import annotations

import math
from typing import Iterable

STATUS_RANK = {
    "unseen": 0,
    "attempted": 1,
    "assisted": 2,
    "independent": 3,
    "transferred": 4,
    "retained": 5,
}
# 展示顺序（unstable 是独立于等级的状态修饰）
STATUS_ORDER = ["unseen", "attempted", "assisted", "independent", "transferred", "retained"]

SUCCESS_WEIGHT = {
    "independent": 1.0,
    "assisted": 0.5,
    "review": 1.3,
    "transfer": 1.2,
    "seen_answer": 0.1,
    "self_report": 0.3,
}
FAILURE_WEIGHT = 0.8
MAX_ITEMS = 20
MAX_PROVENANCE = 40


def empty(kind: str, subject: str) -> dict:
    return {
        "kind": kind,
        "subject": subject,
        "mu": 0.2,
        "success": 0.0,
        "failure": 0.0,
        "attempts": 0,
        "hints": 0,
        "help": 0,
        "hint_max": 0,
        "independent": 0,
        "transfer": 0,
        "retain": 0,
        "consecutive_fail": 0,
        "consecutive_correct": 0,
        "consecutive_independent": 0,
        "status": "unseen",
        "omega": 0.5,
        "items": [],
        "last_item": "",
        "last_family": "",
        "last_correct": None,
        "durations": [],
        "misconceptions": {},
        "self_reports": [],
        "teacher_status": "",
        "kt_prior": {},
        "updated": 0,
        "provenance": [],
    }


def omega_of(b: dict) -> float:
    """记录可信度：随证据条数增长，与对错比例无关（三轴之一）。"""
    n = float(b["success"]) + float(b["failure"])
    return round(1.0 - math.exp(-n / 3.0), 4)


def mastery_of(b: dict) -> float:
    """掌握现值：加权 Beta 后验均值，先验 0.2（冷启动不冒充预测）。"""
    s_, f_ = float(b["success"]), float(b["failure"])
    return round((s_ + 0.4) / (s_ + f_ + 2.0), 4)


def _eta(attempts: int) -> float:
    if attempts <= 2:
        return 0.35
    if attempts <= 5:
        return 0.20
    return 0.12


def _update_mu(mu: float, weight: float, correct: bool, attempts: int) -> float:
    eta = _eta(attempts)
    if correct:
        mu = mu + eta * weight * (1.0 - mu)
    else:
        mu = mu - eta * weight * mu
    return round(min(0.99, max(0.0, mu)), 4)


def _raise_status(b: dict, candidate: str) -> None:
    if STATUS_RANK.get(candidate, -1) > STATUS_RANK.get(b["status"], -1):
        b["status"] = candidate


def _touch(b: dict, event: dict) -> None:
    b["updated"] = int(event["ts"])
    b["provenance"].append(event["id"])
    if len(b["provenance"]) > MAX_PROVENANCE:
        b["provenance"] = b["provenance"][-MAX_PROVENANCE:]


def _apply_answer(b: dict, event: dict) -> None:
    p = event["payload"]
    correct = bool(p.get("correct"))
    hints_used = int(p.get("hints_used") or 0)
    item = str(p.get("item") or p.get("item_id") or "")
    family = str(p.get("family") or b["subject"])
    seen_answer = bool(p.get("seen_answer"))
    is_review = bool(p.get("is_review")) or event["type"] == "review"
    duration = p.get("duration_ms")

    b["attempts"] += 1
    before_status = b["status"]

    if correct:
        if is_review:
            weight, kind = SUCCESS_WEIGHT["review"], "review"
        elif seen_answer:
            weight, kind = SUCCESS_WEIGHT["seen_answer"], "seen_answer"
        elif hints_used > 0:
            weight, kind = SUCCESS_WEIGHT["assisted"], "assisted"
        elif family and b["last_family"] and family != b["last_family"]:
            weight, kind = SUCCESS_WEIGHT["transfer"], "transfer"
        else:
            weight, kind = SUCCESS_WEIGHT["independent"], "independent"

        b["success"] = round(b["success"] + weight, 4)
        b["mu"] = mastery_of(b)
        b["consecutive_fail"] = 0
        b["consecutive_correct"] = int(b.get("consecutive_correct", 0)) + 1
        if kind in ("independent", "transfer") and hints_used == 0 and not seen_answer:
            b["consecutive_independent"] = int(b.get("consecutive_independent", 0)) + 1
        else:
            # A hinted/supported success or a review answer breaks the strict
            # "consecutive independent correct" streak while still counting as
            # a correct attempt for mastery/mu.
            b["consecutive_independent"] = 0

        if b["status"] == "unstable":
            b["status"] = "attempted"
        # 防“一次蒙对”：独立/迁移/保持都需要至少两次独立成功或已有独立证据
        if is_review and hints_used == 0:
            if b["independent"] >= 2 or b["status"] in ("independent", "transferred", "retained"):
                b["retain"] += 1
                _raise_status(b, "retained")
            else:
                _raise_status(b, "attempted")
        elif kind == "transfer" and hints_used == 0:
            b["transfer"] += 1
            if b["independent"] >= 2:
                _raise_status(b, "transferred")
            else:
                _raise_status(b, "attempted")
        elif kind == "independent" and hints_used == 0 and item and item != b["last_item"]:
            b["independent"] += 1
            if b["independent"] >= 2:
                _raise_status(b, "independent")
            else:
                _raise_status(b, "attempted")
        elif hints_used > 0:
            _raise_status(b, "assisted")
        elif b["status"] == "unseen":
            _raise_status(b, "attempted")
    else:
        b["failure"] = round(b["failure"] + FAILURE_WEIGHT, 4)
        b["mu"] = mastery_of(b)
        b["consecutive_fail"] += 1
        b["consecutive_correct"] = 0
        b["consecutive_independent"] = 0
        if before_status in ("independent", "transferred", "retained") and b["consecutive_fail"] >= 2:
            b["status"] = "unstable"
        else:
            _raise_status(b, "attempted")
        if p.get("misconception_id") and p.get("misconception_text"):
            key = str(p["misconception_id"])
            m = b["misconceptions"].get(key) or {"id": key, "count": 0, "last_seen": 0}
            m["count"] += 1
            m["last_seen"] = int(event["ts"])
            m["text"] = str(p["misconception_text"])[:160]
            m["item"] = str(p.get("item") or "")
            m["item_version"] = str(p.get("item_version") or "")
            m["provenance"] = list(dict.fromkeys([*(m.get("provenance") or []), event["id"]]))[-10:]
            b["misconceptions"][key] = m

    if hints_used:
        b["hints"] += hints_used
        b["hint_max"] = max(b["hint_max"], hints_used)

    if item:
        if item != b["last_item"] and item not in b["items"]:
            b["items"].append(item)
            if len(b["items"]) > MAX_ITEMS:
                b["items"] = b["items"][-MAX_ITEMS:]
        b["last_item"] = item
        b["last_family"] = family
    b["last_correct"] = correct
    if isinstance(duration, (int, float)) and duration > 0:
        b["durations"].append(int(duration))
        if len(b["durations"]) > MAX_ITEMS:
            b["durations"] = b["durations"][-MAX_ITEMS:]

    b["omega"] = omega_of(b)
    _touch(b, event)


def apply_event(b: dict, event: dict) -> dict:
    """把单个事件作用到单个信念上（纯函数：不修改原对象）。"""
    b = dict(b)
    b["provenance"] = list(b.get("provenance") or [])
    b["items"] = list(b.get("items") or [])
    b["durations"] = list(b.get("durations") or [])
    b["misconceptions"] = dict(b.get("misconceptions") or {})
    b["self_reports"] = list(b.get("self_reports") or [])

    t = event["type"]
    p = event.get("payload") or {}

    if t in ("answer", "review"):
        _apply_answer(b, event)
        b["mu"] = mastery_of(b)
    elif t == "hint":
        b["hints"] += 1
        b["hint_max"] = max(b["hint_max"], int(p.get("level") or 1))
        _touch(b, event)
    elif t == "help":
        b["help"] += 1
        _touch(b, event)
    elif t == "redo":
        _touch(b, event)
    elif t == "self_report":
        belief = str(p.get("belief") or "")
        b["self_reports"].append({"belief": belief, "text": str(p.get("text") or "")[:160],
                                  "at": int(event["ts"]), "event_id": event["id"]})
        b["self_reports"] = b["self_reports"][-20:]
        # Confidence is a learner assertion, not a scored success observation.
        _touch(b, event)
    elif t == "teacher_note":
        status = str(p.get("status") or "")
        if status in STATUS_RANK:
            b["status"] = status
            b["teacher_status"] = status
        _touch(b, event)
    return b


def subjects_of(event: dict) -> list[tuple[str, str]]:
    """事件影响哪些信念主体：[(kind, subject)]。"""
    p = event.get("payload") or {}
    out: list[tuple[str, str]] = []
    concepts = p.get("concepts")
    if isinstance(concepts, str):
        concepts = [concepts]
    if isinstance(concepts, list):
        out.extend(("concept", str(c).strip()) for c in concepts if str(c).strip())
    # Skill-level state is kept separately from broad concept state. Content
    # must provide authored skill identifiers; ELM never guesses a subskill from
    # free-form chat text.
    subskills = p.get("subskills") or p.get("skill_ids") or []
    if isinstance(subskills, (str, dict)):
        subskills = [subskills]
    if isinstance(subskills, list):
        for skill in subskills:
            if isinstance(skill, dict):
                sid = str(skill.get("id") or skill.get("name") or "").strip()
            else:
                sid = str(skill).strip()
            if sid:
                out.append(("skill", sid))
    for key in ("concept", "subject"):
        val = p.get(key)
        if isinstance(val, str) and val.strip():
            out.append(("concept", val.strip()))
    obj = p.get("objective") or p.get("objective_id")
    if isinstance(obj, str) and obj.strip():
        out.append(("objective", obj.strip()))
    # 去重且保序
    seen: set[tuple[str, str]] = set()
    uniq: list[tuple[str, str]] = []
    for pair in out:
        if pair not in seen:
            seen.add(pair)
            uniq.append(pair)
    return uniq


def key_of(kind: str, subject: str) -> str:
    return f"{kind}::{subject}"


def beliefs_from_events(events: Iterable[dict]) -> dict[str, dict]:
    beliefs: dict[str, dict] = {}
    for event in events:
        for kind, subject in subjects_of(event):
            k = key_of(kind, subject)
            b = beliefs.get(k) or empty(kind, subject)
            beliefs[k] = apply_event(b, event)
    return beliefs


def replay_digest(beliefs: dict[str, dict]) -> str:
    """信念集合的稳定摘要，用于验证重放确定性。"""
    import hashlib
    import json

    canonical = json.dumps(beliefs, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
    return hashlib.sha1(canonical.encode("utf-8")).hexdigest()
