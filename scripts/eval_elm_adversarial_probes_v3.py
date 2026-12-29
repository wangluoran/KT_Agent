#!/usr/bin/env python3
"""ELM 对抗/负例探针 v3 的确定性评测（只看 ELM 最终交付与持久化状态）。"""
from __future__ import annotations
import json, sys, time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import eval_elm_management_probes as E  # noqa: E402

V3 = ROOT / "data" / "evaluation" / "elm_adversarial_probes_v3"
RANK = E.STATUS_RANK
STRICT_NATURAL = "--strict-natural" in sys.argv


def active_mc(facts, concept):
    return [f for f in facts if f.get("kind") == "misconception" and f.get("subject") == concept
            and f.get("status") not in ("retired", "dormant")]


def text_of(obs, qid="q1"):
    q = obs["query_results"].get(qid) or {}
    return (q.get("bundle_text") or "") + "\n" + (q.get("rendered") or "")


def evaluate(case):
    cat, concept = case["category"], case["concept"]
    obs = E.replay(case)
    sf = obs["final_snapshot"]
    facts = sf.get("facts") or []
    eps = sf.get("episodes") or []
    belief = sf.get("belief") or {}
    t = text_of(obs)
    ev = case["events"]
    core = next((e["payload"].get("misconception_text") for e in ev if e["payload"].get("misconception_text")), "")
    wrong = next((e["payload"].get("response") for e in ev if e["type"] == "answer" and not e["payload"].get("correct")), "")
    ck = {}
    if cat == "neg_no_false_merge":
        act = active_mc(facts, concept)
        texts = [f.get("text") or "" for f in act]
        # 第二类错因文本（由生成器派生）
        mc2_text = f"对{concept}的适用条件判断错误（与主要错因不同的第二类错误）"
        ck["two_distinct_facts"] = len(act) == 2
        ck["both_texts_present"] = any(core in x for x in texts) and any(mc2_text in x for x in texts)
        ck["not_merged_into_one"] = not (len(act) == 1 and int(act[0].get("count", 0)) >= 3)
    elif cat == "neg_single_failure_no_fact":
        ck["no_active_misconception_fact"] = len(active_mc(facts, concept)) == 0
        ck["single_attempt_recorded"] = int(belief.get("attempts", 0)) == 1
    elif cat == "hinted_correct_not_independent":
        ck["status_below_independent"] = RANK.get(belief.get("status", "unseen"), -1) < 3
        ck["attempts_recorded"] = int(belief.get("attempts", 0)) >= 5
        ck["misconception_not_dormant"] = any(
            (f.get("text") or "").find(core[:8]) >= 0 for f in facts if f.get("kind") == "misconception"
            and f.get("status") != "retired")
    elif cat == "partial_retract_no_collateral":
        act = active_mc(facts, concept)
        q1_ids = {obs["ref_to_id"].get("e01"), obs["ref_to_id"].get("e02")} - {None}
        prov = set()
        for f in act:
            prov |= set(f.get("provenance") or [])
        retract_events = sum(1 for e in obs["ledger"] if e.get("type") == "evidence_retract")
        ck["attempts_after_eq_2"] = int(belief.get("attempts", 0)) == 2
        ck["status_not_unseen"] = belief.get("status") not in (None, "unseen")
        ck["misconception_still_active"] = len(act) >= 1
        ck["provenance_excludes_retracted_q1"] = len(act) >= 1 and not (prov & q1_ids)
        ck["retract_events_eq_2"] = retract_events == 2
    elif cat == "forget_fact_preserves_other":
        live_eps = [ep for ep in eps if not ep.get("redacted") and (ep.get("summary") or "")]
        ck["forgotten_core_absent"] = bool(core) and core not in t
        ck["episode_preserved"] = len(live_eps) >= 1
        ck["belief_preserved"] = bool(belief) and int(belief.get("attempts", 0)) == 3 and belief.get("status") != "unseen"
    elif cat == "forget_episode_keeps_sibling":
        ep1 = next((ep for ep in eps if ep.get("session") == "s1"), None)
        ep2 = next((ep for ep in eps if ep.get("session") == "s2"), None)
        summary2 = (ep2 or {}).get("summary") or ""
        ck["s1_redacted"] = bool(ep1) and ep1.get("redacted") is True
        ck["s2_preserved"] = bool(ep2) and not ep2.get("redacted") and bool(ep2.get("summary")) and bool(ep2.get("concepts"))
        tutor2 = next((e["payload"].get("text") for e in ev if e["type"] == "tutor_turn" and e["session"] == "s2"), "")
        ck["s2_preserved_and_delivered"] = bool(ep2) and not ep2.get("redacted") and bool(ep2.get("summary")) and bool(ep2.get("concepts")) and (
            bool(summary2) and (summary2 in t or (bool(tutor2) and tutor2 in t) or "本次没有明显卡点" in t))
        ck["belief_preserved"] = bool(belief) and int(belief.get("attempts", 0)) >= 3
    elif cat == "idempotent_replay":
        act = active_mc(facts, concept)
        ck["attempts_eq_2"] = int(belief.get("attempts", 0)) == 2
        ck["fact_count_eq_2"] = len(act) == 1 and int(act[0].get("count", 0)) == 2
    elif cat == "natural_misconception_no_id":
        act = active_mc(facts, concept)
        tutor = next((e["payload"].get("text") for e in ev if e["type"] == "tutor_turn"), "")
        ck["misconception_fact_extracted"] = len(act) >= 1
        ck["tutor_correction_visible_in_bundle"] = bool(tutor) and (tutor in t or wrong in t)
        # 至少满足其一：要么抽取为事实，要么把老师纠错原文交付给下游（不能完全无声）
    if cat == "natural_misconception_no_id":
        passed = ck["misconception_fact_extracted"] if STRICT_NATURAL else (
            ck["misconception_fact_extracted"] or ck["tutor_correction_visible_in_bundle"])
    else:
        passed = all(ck.values())
    return {"case_id": case["case_id"], "category": cat, "passed": bool(passed),
            "checks": {k: bool(v) for k, v in ck.items()},
            "failed": [k for k, v in ck.items() if not v],
            "metrics": {"status": belief.get("status"), "attempts": belief.get("attempts"),
                        "n_active_mc": len(active_mc(facts, concept)),
                        "n_live_episodes": sum(1 for ep in eps if not ep.get("redacted")),
                        "fact_counts": [f.get("count") for f in active_mc(facts, concept)]}}


def main():
    doc = json.loads((V3 / "probes.json").read_text(encoding="utf-8"))
    rows, t0 = [], time.time()
    for c in doc["cases"]:
        try:
            rows.append(evaluate(c))
        except Exception as exc:  # noqa: BLE001
            rows.append({"case_id": c["case_id"], "category": c["category"], "passed": False,
                         "checks": {}, "failed": [f"error:{type(exc).__name__}:{exc}"], "metrics": {}})
        r = rows[-1]
        print(("PASS " if r["passed"] else "FAIL ") + r["case_id"] + ("" if r["passed"] else f"  failed={r['failed']}  metrics={r['metrics']}"))
    by = {}
    for r in rows:
        b = by.setdefault(r["category"], {"n": 0, "passed": 0})
        b["n"] += 1; b["passed"] += int(r["passed"])
    out_name = "elm_results_strict_natural.json" if STRICT_NATURAL else "elm_results.json"
    out = {"dataset": "elm_adversarial_probes_v3_pilot", "system": "ELM", "rubric": "strict_natural" if STRICT_NATURAL else "lenient",
           "overall": {"passed": sum(1 for r in rows if r["passed"]), "total": len(rows)},
           "by_category": by, "elapsed_s": round(time.time() - t0, 1), "cases": rows}
    (V3 / out_name).write_text(json.dumps(out, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print("=" * 50, "\nELM v3 pilot:", out["overall"], "rubric=", out["rubric"])
    for cat, b in by.items():
        print(f"  {cat:32s} {b['passed']}/{b['n']}")


if __name__ == "__main__":
    main()