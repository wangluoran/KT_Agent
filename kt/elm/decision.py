"""Turn retrieved ELM records into compact, actionable tutoring support.

Retrieval scores and storage metadata stay in the bundle for audit. This module
renders only the evidence and constraints that can change a tutoring action.
It does not infer or promote learner mastery.
"""
from __future__ import annotations

import json


_STATUS_ACTION = {
    "unseen": "没有作答证据：先用一个短问题了解学生从哪里开始，不要假定会或不会。",
    "attempted": "有作答记录但独立掌握尚未确认：先检查当前思路，再给针对下一步的提示。",
    "assisted": "记录主要来自提示后的表现：不要当作独立掌握，先让学生尝试一个小步骤。",
    "independent": "已有多次独立成功记录：优先让学生先尝试，不重复基础讲解；当前仍需核验。",
    "transferred": "已有跨题情境成功记录：可减少提示，仍根据当前作答确认。",
    "retained": "已有延迟复习成功记录：先让学生独立作答，再决定是否补讲。",
    "unstable": "历史曾有成功但近期出现失败：不要沿用稳定掌握判断，先做针对性诊断。",
}


def _ids(values) -> list[str]:
    return [str(x) for x in (values or []) if str(x).strip()][-8:]


def teaching_context(bundle: dict, *, max_evidence: int = 4) -> dict:
    """Build a decision-facing view while preserving source IDs for audit."""
    state = bundle.get("learning_state") or {}
    beliefs = []
    for row in state.get("beliefs") or bundle.get("beliefs") or []:
        status = str(row.get("status") or "unseen")
        beliefs.append({
            "skill": row.get("subject", ""),
            "status": status,
            "independent_successes": row.get("independent"),
            "transfer_successes": row.get("transfer"),
            "hint_events": row.get("hints"),
            "recent_failures": row.get("consecutive_fail"),
            "historical_misconception": row.get("misconceptions") or row.get("historical_misconception"),
            "evidence_ids": _ids(row.get("provenance")),
            "action_guidance": _STATUS_ACTION.get(status, "状态证据不充分：先核查当前作答，再决定教学动作。"),
        })

    facts = []
    for row in state.get("facts") or bundle.get("facts") or []:
        text = str(row.get("text") or "").strip()
        if not text:
            continue
        facts.append({"kind": row.get("kind"), "status": row.get("status"),
                      "evidence_state": row.get("evidence_state"), "statement": text[:800],
                      "epistemic_type": row.get("epistemic_type"),
                      "interpretation": ("学生自述，尚未独立验证" if row.get("epistemic_type") == "self_report"
                                         else "有来源的历史记录，需结合当前表现"),
                      "evidence_ids": _ids(row.get("provenance"))})

    methods = []
    for row in state.get("interventions") or bundle.get("procedures") or []:
        failures = int(row.get("failures", 0) or 0)
        successes = int(row.get("successes", 0) or 0)
        methods.append({
            "method_id": row.get("id"), "trigger": row.get("trigger", ""),
            "conditions": (row.get("conditions") or [])[:5],
            "action_steps": (row.get("steps") or [])[:6],
            "observed_successes": successes, "observed_failures": failures,
            "applicability_limits": (row.get("failure_boundaries") or [])[:5],
            "evidence_ids": _ids(row.get("provenance") or row.get("evidence_ids")),
            "use_rule": ("有失败记录；本次符合条件时先避开原样重复，并可说明这是该学生的观察记录，不代表普遍无效。"
                         if failures and not successes else
                         "仅在触发条件吻合时参考；记录的成功次数不证明因果，先观察本次效果。"),
        })

    excerpts = []
    for row in (bundle.get("retrieved_evidence") or [])[:max_evidence]:
        text = str(row.get("text") or "").strip()
        if text:
            excerpts.append({"role": row.get("role", "record"),
                             "source_ids": _ids(row.get("provenance") or [row.get("event_id")]),
                             "text": text[:1200]})

    status = state.get("status", "insufficient_structured_evidence")
    if status == "insufficient_structured_evidence" and not beliefs and not facts and not methods:
        overall = "没有足够的结构化学习状态；检索到的原话只作为线索，不可直接视为掌握或错因结论。先观察当前作答。"
    else:
        overall = str(state.get("message") or "以下是带来源的历史估计；以当前作答为准，并允许新证据修正旧判断。")
    # Select one explicit next teaching move before response generation. More
    # specific skill evidence takes precedence over broad concept estimates.
    selected = next((b for b in beliefs if b.get("evidence_ids")), beliefs[0] if beliefs else None)
    applicable_methods = methods[:3]
    failed_only = next((m for m in applicable_methods
                        if m["observed_failures"] and not m["observed_successes"]), None)
    if selected and selected["status"] == "unstable":
        plan = {"target": selected["skill"], "move": "针对性诊断",
                "instruction": "先让学生独立说明关键一步，定位近期失败点；暂不沿用过去的掌握判断。",
                "reason": "历史有成功后又出现失败的证据。", "evidence_ids": selected["evidence_ids"]}
    elif failed_only:
        plan = {"target": selected["skill"] if selected else failed_only["trigger"],
                "move": "避开已失败讲法并检查困难",
                "instruction": "本次触发条件吻合时，不原样重复记录中的失败步骤；先用一个不同表征或短诊断确认卡点。",
                "reason": "该教学尝试有明确失败结果，但单次失败不证明方法普遍无效。",
                "evidence_ids": failed_only["evidence_ids"]}
    elif selected and selected["status"] in ("independent", "transferred", "retained"):
        plan = {"target": selected["skill"], "move": "独立尝试后核验",
                "instruction": "避免重复基础讲解；请学生先独立完成当前问题的一步，再根据作答补充最小提示。",
                "reason": selected["action_guidance"], "evidence_ids": selected["evidence_ids"]}
    elif selected and selected["status"] in ("assisted", "attempted"):
        plan = {"target": selected["skill"], "move": "最小提示并观察",
                "instruction": "不要直接给结论；围绕当前子技能给一个最小提示，让学生完成下一步。",
                "reason": selected["action_guidance"], "evidence_ids": selected["evidence_ids"]}
    else:
        plan = {"target": selected["skill"] if selected else "当前问题对应的子技能",
                "move": "短诊断",
                "instruction": "历史证据不足以决定讲解深度；先问一个能暴露当前思路的短问题，再选择解释或提示。",
                "reason": overall,
                "evidence_ids": selected["evidence_ids"] if selected else []}
    return {"status": status, "decision_note": overall, "recommended_teaching_move": plan,
            "learning_states": beliefs,
            "student_facts": facts, "teaching_experiences": methods,
            "supporting_excerpts": excerpts}


def render_teaching_context(bundle: dict) -> str:
    """Render decision support without retrieval rank/score/storage metadata."""
    data = teaching_context(bundle)
    if data["status"] == "insufficient_structured_evidence" and not any(
            data[k] for k in ("learning_states", "student_facts", "teaching_experiences", "supporting_excerpts")):
        return ""
    return "[ELM 已先生成教学动作建议；请检查它与当前问题是否匹配，再组织自然回复。不要向学生展示内部字段]\n" + \
        json.dumps(data, ensure_ascii=False, separators=(",", ":"))
