"""候选事实抽取。

两条路径：
1. 规则抽取（离线可用、确定性）：重复错误选项 → 错因候选；提示层级有效 → 策略候选；学生自述 → 目标/偏好候选。
2. LLM 抽取（可选）：只产出 candidate，需通过禁用词与 schema 校验。
"""
from __future__ import annotations

import re

from kt.elm import facts as facts_mod

_BANNED = re.compile(r"(答案是|正确答案|标准答案|选\s*[A-DＡ-Ｄ]\b|api[_-]?key|token)", re.I)

# 默认规则抽取的置信度（低于 LLM 候选，需再次出现才确认）
RULE_OMEGA = 0.55
LLM_OMEGA = 0.45


def is_banned(text: str) -> bool:
    return bool(_BANNED.search(str(text or "")))


def _wrong_option(event: dict) -> str:
    p = event.get("payload") or {}
    for key in ("response", "selected", "answer", "choice"):
        val = p.get(key)
        if isinstance(val, str) and val.strip():
            return val.strip().upper()[:12]
    return ""


def _median(nums: list[int]) -> float:
    if not nums:
        return 0.0
    s = sorted(nums)
    return float(s[len(s) // 2])


def candidates_from_episode(ep: dict, events: list[dict], now: int | None = None) -> list[dict]:
    now = int(now if now is not None else ep.get("ended") or 0)
    out: list[dict] = []
    seen: set[str] = set()

    def add(f: dict) -> None:
        if f["id"] in seen or is_banned(f["text"]):
            return
        seen.add(f["id"])
        out.append(f)

    answers = [e for e in events if e.get("type") in ("answer", "review")]
    correct = [e for e in answers if (e.get("payload") or {}).get("correct")]
    hints = [e for e in events if e.get("type") == "hint"]
    max_hint = max([int((h.get("payload") or {}).get("level") or 1) for h in hints] or [0])

    # A/B/C/D only identify positions within one item. They do not identify
    # a misconception across questions. Require an explicit semantic signal.
    wrong_by: dict[tuple[str, str, str], list[dict]] = {}
    for e in answers:
        p = e.get("payload") or {}
        if p.get("correct"):
            continue
        misconception_id = str(p.get("misconception_id") or "").strip()
        misconception_text = str(p.get("misconception_text") or p.get("misconception") or "").strip()
        if not misconception_id or not misconception_text or is_banned(misconception_text):
            continue
        for c in p.get("concepts") or ([p["concept"]] if p.get("concept") else []):
            wrong_by.setdefault((str(c), misconception_id, misconception_text), []).append(e)
    for (concept, misconception_id, misconception_text), evs in wrong_by.items():
        item_versions = {(str((e.get("payload") or {}).get("item") or ""),
                          str((e.get("payload") or {}).get("item_version") or "")) for e in evs}
        if len(item_versions) < 2 or any(not item_id or not version for item_id, version in item_versions):
            continue
        fact = facts_mod.make_fact(
            "misconception", concept,
            f"在「{concept}」上反复出现：{misconception_text[:100]}",
            ts=now, omega=RULE_OMEGA, provenance=[e["id"] for e in evs][-10:],
            source={"kind": "rule", "rule": "repeat_explicit_misconception"},
            misconception_id=misconception_id,
        )
        fact["count"] = len(item_versions)
        add(fact)

    # 2) 提示层级有效：用到第 2 层及以上后仍能自己完成
    concepts = list(ep.get("concepts") or [])
    if max_hint >= 2 and correct and concepts:
        c = concepts[0]
        add(facts_mod.make_fact(
            "strategy", c,
            f"遇到「{c}」时，第 {max_hint} 层提示后能自行完成",
            ts=now, omega=RULE_OMEGA, provenance=[e["id"] for e in hints][-10:],
            source={"kind": "rule", "rule": "hint_level_effective"},
            scope=ep.get("scope", "private"),
        ))

    # 3) 学生自述
    for e in events:
        if e.get("type") not in ("self_report", "teacher_note"):
            continue
        p = e.get("payload") or {}
        text = str(p.get("text") or "").strip()
        subject = str(p.get("concept") or p.get("subject") or (concepts[0] if concepts else ""))
        if not text or not subject:
            continue
        if e.get("type") == "teacher_note":
            # Teacher-authored changes are versioned evidence, not a student trait.
            # Keep them as a strategy candidate and retain the event citation.
            kind = "strategy"
        else:
            kind = ("goal" if p.get("kind") == "goal" else "preference" if p.get("kind") == "preference"
                    else "self_assessment")
        add(facts_mod.make_fact(
            kind, subject, text[:120], ts=int(e["ts"]), omega=0.6,
            scope=e.get("scope", "private"),
            provenance=[e["id"]], source={"kind": "teacher_note" if e.get("type") == "teacher_note" else "self_report"},
        ))
    return out


def cross_session_misconceptions(events: list[dict]) -> list[dict]:
    """Re-derive explicit error facts from effective events, never option letters.

    Re-computation avoids accumulating counts on replay and naturally removes
    retracted evidence. Later independent successes are counterevidence, not proof
    of permanent mastery of every error family under the same concept.
    """
    from kt.elm.schema import SCOPE_RANK
    grouped = {}
    for e in events:
        p = e.get("payload") or {}
        if e.get("type") not in ("answer", "review") or p.get("correct"):
            continue
        mid, text = p.get("misconception_id"), p.get("misconception_text")
        if not mid or not text or is_banned(text) or not p.get("item") or not p.get("item_version"):
            continue
        labels = p.get("concepts") or p.get("concept") or []
        labels = [labels] if isinstance(labels, str) else labels
        for c in labels:
            grouped.setdefault((str(c), str(mid)), []).append(e)
    output = []
    for (concept, mid), supports in grouped.items():
        # Revising one item or repeating it does not become independent evidence.
        if len({e["payload"]["item"] for e in supports}) < 2:
            continue
        last = max(supports, key=lambda e: (e["ts"], e.get("seq", 0)))
        later = [e for e in events if e.get("seq", 0) > last.get("seq", 0)
                 and e.get("type") in ("answer", "review")
                 and concept in ((e.get("payload") or {}).get("concepts") or
                                 [(e.get("payload") or {}).get("concept")])]
        successes = [e for e in later if e["payload"].get("correct")
                     and not e["payload"].get("hints_used") and not e["payload"].get("seen_answer")]
        improved = len({e["payload"].get("item") for e in successes if e["payload"].get("item")}) >= 3
        scope = min((e.get("scope", "private") for e in supports + successes), key=lambda s: SCOPE_RANK.get(s, 0))
        f = facts_mod.make_fact("misconception", concept,
            f"在「{concept}」上反复出现：{last['payload']['misconception_text'][:100]}",
            ts=last["ts"], scope=scope, status="dormant" if improved else "confirmed",
            omega=RULE_OMEGA, provenance=[e["id"] for e in supports],
            source={"kind": "rule", "rule": "cross_session_explicit_misconception"}, misconception_id=mid)
        f.update(count=len({e["payload"]["item"] for e in supports}),
                 evidence_state="improving" if improved else "needs_check",
                 counterevidence=[e["id"] for e in successes][-20:],
                 support_sessions=list(dict.fromkeys(e.get("session", "") for e in supports)))
        if improved:
            f["dormant_reason"] = "later_independent_successes_not_permanent_mastery"
        output.append(f)
    return output


def candidates_from_llm(items: list[dict], allowed_subjects: set[str], now: int | None = None) -> list[dict]:
    """校验 LLM 输出：只接受白名单主题与合法类型，全部为 candidate。"""
    out = []
    for item in items or []:
        try:
            kind = str(item.get("kind") or "").strip()
            subject = str(item.get("subject") or "").strip()
            text = str(item.get("text") or "").strip()
        except AttributeError:
            continue
        if kind not in facts_mod.FACT_KINDS or subject not in allowed_subjects:
            continue
        if not text or len(text) > 160 or is_banned(text):
            continue
        out.append(facts_mod.make_fact(
            kind, subject, text, ts=now, omega=LLM_OMEGA,
            provenance=list(item.get("provenance") or []),
            source={"kind": "llm_extract", "model": str(item.get("model") or "")},
            misconception_id=str(item.get("misconception_id") or ""),
        ))
    return out[:5]
