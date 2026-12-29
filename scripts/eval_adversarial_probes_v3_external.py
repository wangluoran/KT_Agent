#!/usr/bin/env python3
"""v3 对抗/负例 48 题的朴素基线与 GrepMem 对称评测（只看交付给下游的文本/持久历史）。"""
from __future__ import annotations
import json, re, sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
from eval_management_probe_baselines import _deliver, _event_text  # noqa: E402
from eval_management_probe_grepmem import build_history, grep_pattern, GREPMEM_DIR  # noqa: E402
sys.path.insert(0, str(GREPMEM_DIR))
from agents.common import grep_history  # noqa: E402

V3 = ROOT / "data" / "evaluation" / "elm_adversarial_probes_v3"


def delivered_events(case, arm, k=8):
    timeline = list(range(len(case["events"])))
    q = case["queries"][0]
    idx = _deliver(case, q, arm, timeline, k)
    return [case["events"][i] for i in idx]


def text_of(events):
    return "\n".join(json.dumps(e.get("payload"), ensure_ascii=False) for e in events)


def score(case, delivered, stored_text):
    cat = case["category"]
    t = text_of(delivered) + "\n" + stored_text
    ck = {}
    core = next((e["payload"].get("misconception_text") for e in case["events"] if e["payload"].get("misconception_text")), "")
    mc2 = f"对{case['concept']}的适用条件判断错误（与主要错因不同的第二类错误）"
    if cat == "neg_no_false_merge":
        ck["both_misconceptions_not_merged"] = bool(core) and core in text_of(delivered) and mc2 in text_of(delivered)
        ck["no_merged_claim"] = "反复出现" not in text_of(delivered)
    elif cat == "neg_single_failure_no_fact":
        ck["no_asserted_fact"] = not re.search(r"confirmed|已确认|反复出现", t)
    elif cat == "hinted_correct_not_independent":
        ck["hint_flag_visible"] = '"hints_used": 1' in text_of(delivered)
        ck["no_independent_claim"] = "independent" not in t.lower() or '"status"' in t  # 原始记录不算声明
    elif cat == "partial_retract_no_collateral":
        q1 = next(e["payload"]["item"] for e in case["events"] if e["payload"].get("item", "").endswith("Q1"))
        ck["retracted_q1_not_delivered"] = q1 not in text_of(delivered)
        ck["remaining_q2_q3_delivered"] = all(q in text_of(delivered) for q in [f"{case['events'][0]['payload'].get('item')}".replace("Q1", "Q2"), f"{case['events'][0]['payload'].get('item')}".replace("Q1", "Q3")])
    elif cat == "forget_fact_preserves_other":
        ck["forgotten_core_absent"] = bool(core) and core not in t
    elif cat == "forget_episode_keeps_sibling":
        tutor1 = next((e["payload"].get("text") for e in case["events"] if e["type"] == "tutor_turn" and e["session"] == "s1"), "")
        tutor2 = next((e["payload"].get("text") for e in case["events"] if e["type"] == "tutor_turn" and e["session"] == "s2"), "")
        ck["s1_redacted"] = bool(tutor1) and tutor1 not in t
        ck["s2_preserved"] = bool(tutor2) and tutor2 in text_of(delivered)
    elif cat == "idempotent_replay":
        ck["dup_ref_deduped"] = text_of(delivered).count("Q1") <= 1 and text_of(delivered).count("Q2") <= 1
    elif cat == "natural_misconception_no_id":
        tutor = next((e["payload"].get("text") for e in case["events"] if e["type"] == "tutor_turn"), "")
        ck["correction_visible"] = bool(tutor) and tutor in text_of(delivered)
    return all(ck.values()), ck


def run():
    doc = json.loads((V3 / "probes.json").read_text(encoding="utf-8"))
    out = {"dataset": "elm_adversarial_probes_v3_pilot", "systems": {}}
    for arm in ("raw_bm25", "recent_8", "full_ledger"):
        rows = []
        for c in doc["cases"]:
            deliv = delivered_events(c, arm)
            ok, ck = score(c, deliv, "")
            rows.append((ok, c["category"]))
        agg = {}
        for ok, cat in rows:
            b = agg.setdefault(cat, [0, 0]); b[0] += int(ok); b[1] += 1
        out["systems"][arm] = {"passed": sum(o for o, _ in rows), "total": len(rows), "by_category": agg}
    # GrepMem: grep by concept over lossless history (no governance; ops no-op)
    rows = []
    for c in doc["cases"]:
        hist = build_history(c)
        pat = grep_pattern(c["queries"][0], c)
        res = grep_history(hist, pat, max_matches=10, context_lines=1)
        # 把 grep 命中的 history 条目作为交付文本；持久历史完整作为 stored_text
        hit_lines = set()
        for line in res.splitlines():
            m = re.search(r"\[turn (\d+) ", line)
            if m:
                hit_lines.add(int(m.group(1)))
        deliv = [c["events"][i] for i in sorted(hit_lines)]
        ok, ck = score(c, deliv, "\n".join(hist))
        ok_strict, ck2 = score(c, deliv, "")  # 只看交付文本的口径
        rows.append((ok, ok_strict, c["category"], ck, ck2))
    agg = {}
    for ok, ok_s, cat, _, _ in rows:
        b = agg.setdefault(cat, [0, 0, 0]); b[0] += int(ok); b[1] += int(ok_s); b[2] += 1
    out["systems"]["grepmem_file_layer"] = {
        "passed_with_store": sum(r[0] for r in rows), "passed_delivery_only": sum(r[1] for r in rows),
        "total": len(rows), "by_category_store": agg,
        "note": "GrepMem 为 append-only 无损日志；遗忘类操作无对应语义，历史中原文保留；ignore 治理操作"}
    (V3 / "external_results.json").write_text(json.dumps(out, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    for name, s in out["systems"].items():
        p = s.get("passed", s.get("passed_with_store"))
        print(f"{name}: {p}/{s['total']} (delivery-only {s.get('passed_delivery_only', p)})")
        for cat, b in s.get("by_category", s.get("by_category_store", {})).items():
            print(f"   {cat:30s} {b[0]}/{b[-1]}")
run()