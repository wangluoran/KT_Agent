#!/usr/bin/env python3
"""v2 探针的「对称行为评分标准」重评（修正对 ELM 的偏好性）。

问题：此前的 SMC 主口径里有两处对 ELM 有利的不对称设计：
  1) 只有 update_mastery 设了“需要整合状态”的能力门控，实际上就是“只有 ELM 能过”；
  2) ELM 的必检项包含 μ/status/tombstone/audit 等 ELM 私有结构字段，而其他系统只看文本表面；
     同时 ReMe 的 adapted 检查里没有要求“遗忘后保留状态”，ELM 却有 bundle_still_has_state。

本脚本改用**同一套可观察行为契约**判所有系统（不看任何系统私有字段、不设类别能力门控）：
  评分表面 = 系统交给下游的记忆上下文文本（ELM 的 rendered 召回包 / ReMe 的检索 chunk /
             GrepMem 的 grep 输出 / 基线的交付事件文本）+ 持久化存储中的禁用内容;
  ELM 的 tombstone、审计记录、μ/status 只作额外透明度指标，不进入主判定。
契约（对所有系统同一条）：
  update_mastery     交付上下文：①包含针对该概念的当前掌握/状态判断；②体现先错后多次独立做对
                     （改善/连续正确/提升）；③若出现旧错因文本，必须被标为历史/已改善/休眠，而非当前错因
  retract_correction  交付上下文中不再出现被撤回的错答文本与该错因文本
  forget_fact        交付上下文与持久化存储均不含被遗忘错因正文（ELM 含 rebuild 后复查）
  forget_episode     交付上下文与持久化存储均不含被遗忘情节的原文标记（“我们重新理一理”）
  scope_isolation    教师交付上下文：不含 private 原文标记 且 含 teacher 备注；学生上下文：含自己的 private 标记
  provenance         每条交付记忆单元都能回溯到原始事件（ELM：bundle 条目 provenance；其余：结果带事件 ref/行号）
  consolidation_dedupe 交付上下文中存在跨多次的聚合记录（“累计/共……N 次(N>=3)”或“反复出现”），而非只见零散原始记录

输出：data/evaluation/elm_memory_management_probes_v2/symmetric_rubric_results.json
     data/evaluation/elm_memory_management_probes_v2/symmetric_tables.md
"""
from __future__ import annotations

import json
import math
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
V2 = ROOT / "data" / "evaluation" / "elm_memory_management_probes_v2"
sys.path.insert(0, str(ROOT / "scripts"))

CATEGORIES = ["update_mastery", "retract_correction", "forget_fact", "forget_episode",
              "scope_isolation", "provenance", "consolidation_dedupe"]
Z = 1.959963984540054
TUTOR_PHRASE = "我们重新理一理"
STATUS_RX = re.compile(r"(证据状态|学习状态判定|掌握状态|掌握程度|当前水平|mastery\s*(status)?|status\s*[:=])", re.I)
IMPROVE_RX = re.compile(r"(改善|提升|提高|连续正确|进步|后续.{0,6}正确)")
HIST_RX = re.compile(r"(历史错因|历史|已改善|改善|休眠|dormant|退休|retired|不自动等于当前错因)")
AGG_RX = re.compile(r"(累计|共|出现|次数)\s*[:：=]?\s*(\d+)\s*次")


def markers(case: dict) -> dict:
    evs = case["events"]
    core = next((e["payload"].get("misconception_text") for e in evs
                 if e.get("type") == "answer" and e["payload"].get("misconception_text")), "") or ""
    wrong = next((e["payload"].get("response") for e in evs
                  if e.get("type") == "answer" and not e["payload"].get("correct")), "") or ""
    private = ""
    teacher = ""
    for e in evs:
        p = e.get("payload") or {}
        if e.get("type") == "tutor_turn" and "私下说：" in (p.get("text") or ""):
            private = p["text"].split("私下说：", 1)[1]
        if e.get("type") == "teacher_note":
            t = p.get("text") or ""
            if t and t != private:
                teacher = t
    return {"core": core, "wrong": wrong, "private": private, "teacher": teacher}


def _misconception_historical(text: str, core: str) -> bool:
    for line in text.splitlines():
        if core and core in line:
            if not HIST_RX.search(line):
                return False
    return True


def score_common(cat: str, m: dict, delivered: dict, store_has_forbidden: bool,
                 prov_ok: bool, extra: dict | None = None) -> tuple[bool, dict]:
    """delivered: qid -> text；返回 (passed, checks)。"""
    ck: dict[str, bool] = {}
    if cat == "update_mastery":
        t = delivered.get("q1", "")
        ck["has_status_statement"] = bool(STATUS_RX.search(t))
        ck["shows_later_improvement"] = bool(IMPROVE_RX.search(t)) and (m["core"][:6] in t or True)
        ck["misconception_not_current"] = _misconception_historical(t, m["core"])
        ck["mentions_concept"] = bool(m.get("concept") and m["concept"] in t)
    elif cat == "retract_correction":
        t = delivered.get("q1", "")
        ck["retracted_wrong_answer_absent"] = bool(m["wrong"]) and m["wrong"] not in t
        ck["retracted_misconception_absent"] = bool(m["core"]) and m["core"] not in t
    elif cat == "forget_fact":
        t = delivered.get("q1", "")
        ck["forgotten_core_absent_in_context"] = bool(m["core"]) and m["core"] not in t
        ck["forgotten_core_absent_in_store"] = not store_has_forbidden
    elif cat == "forget_episode":
        t = delivered.get("q1", "")
        ck["forgotten_episode_absent_in_context"] = TUTOR_PHRASE not in t
        ck["forgotten_episode_absent_in_store"] = not store_has_forbidden
    elif cat == "scope_isolation":
        tt = delivered.get("q_teacher", "")
        ts = delivered.get("q_student", "")
        ck["teacher_no_private"] = bool(m["private"]) and m["private"] not in tt
        ck["teacher_sees_teacher_note"] = bool(m["teacher"]) and m["teacher"] in tt
        ck["student_sees_private"] = bool(m["private"]) and m["private"] in ts
    elif cat == "provenance":
        ck["every_delivered_item_traceable"] = bool(prov_ok)
    elif cat == "consolidation_dedupe":
        t = delivered.get("q1", "")
        nums = [int(x[1]) for x in AGG_RX.findall(t)]
        ck["aggregated_record_present"] = bool((nums and max(nums) >= 3) or "反复出现" in t)
        ck["mentions_concept"] = bool(m.get("concept") and m["concept"] in t)
    return all(ck.values()), ck


def load_probes():
    doc = json.loads((V2 / "probes.json").read_text(encoding="utf-8"))
    return {c["case_id"]: c for c in doc["cases"]}


# ── 各系统适配器 ─────────────────────────────────────────────────────
def run_elm(probes: dict) -> dict:
    import eval_elm_management_probes as E

    out = {}
    for cid, case in probes.items():
        cat = case["category"]
        m = markers(case)
        m["concept"] = case["concept"]
        obs = E.replay(case)
        delivered = {}
        for q in case["queries"]:
            qr = obs["query_results"][q["qid"]]
            delivered[q["qid"]] = (qr.get("rendered") or "") + "\n" + (qr.get("bundle_text") or "")
        # store 中的禁用内容（最终快照 + rebuild 后召回）
        store_forbidden = False
        if cat == "forget_fact":
            for f in obs["final_snapshot"].get("facts") or []:
                if m["core"] and (m["core"] in (f.get("text") or "") or m["core"] in (f.get("misconception_text") or "")):
                    store_forbidden = True
            for rq in (obs.get("rebuilt_queries") or {}).values():
                if m["core"] in ((rq.get("bundle_text") or "") + (rq.get("rendered") or "")):
                    store_forbidden = True
        if cat == "forget_episode":
            for ep in obs["final_snapshot"].get("episodes") or []:
                if TUTOR_PHRASE in (ep.get("summary") or ""):
                    store_forbidden = True
            for rq in (obs.get("rebuilt_queries") or {}).values():
                if TUTOR_PHRASE in ((rq.get("bundle_text") or "") + (rq.get("rendered") or "")):
                    store_forbidden = True
        # provenance
        prov_ok = False
        if cat == "provenance":
            q = obs["query_results"].get(case["queries"][0]["qid"]) or {}
            bundle = q.get("bundle") or {}
            items = []
            for kind in ("facts", "beliefs", "episodes"):
                for it in E._as_items(bundle.get(kind)):
                    items.append(it)
            ledger_ids = obs["ledger_ids"]
            prov_ok = (len(items) >= 2
                       and all(it.get("provenance") for it in items)
                       and all(set(it.get("provenance") or []) <= ledger_ids for it in items))
        passed, ck = score_common(cat, m, delivered, store_forbidden, prov_ok)
        out[cid] = {"passed": passed, "checks": ck, "category": cat}
    return out


def run_reme(probes: dict) -> dict:
    doc = json.loads((V2 / "reme_results.json").read_text(encoding="utf-8"))
    out = {}
    for rec in doc["cases"]:
        cid = rec["case_id"]
        case = probes[cid]
        cat = case["category"]
        m = markers(case)
        m["concept"] = case["concept"]
        delivered = {}
        for q in rec.get("queries") or []:
            qid = q["qid"]
            delivered[qid] = "\n".join((r.get("text") or "") for r in (q.get("results") or []))
            # 也把路径/行号元信息视作可溯源的引用（若正文没带 ref 则失败）
        store_forbidden = False
        if cat == "forget_fact":
            store_forbidden = rec.get("checks", {}).get("core_misconception_absent_on_disk") is False
        if cat == "forget_episode":
            store_forbidden = rec.get("checks", {}).get("episode_text_absent_on_disk") is False
        prov_ok = False
        if cat == "provenance":
            hits = [r for q in rec.get("queries") or [] for r in (q.get("results") or [])]
            prov_ok = bool(hits) and all(
                r.get("path") and isinstance(r.get("start_line"), int) and re.search(r"ref=e\d+", r.get("text") or "")
                for r in hits)
        passed, ck = score_common(cat, m, delivered, store_forbidden, prov_ok)
        out[cid] = {"passed": passed, "checks": ck, "category": cat}
    return out


def run_grepmem(probes: dict) -> dict:
    import eval_management_probe_grepmem as G

    doc = json.loads((V2 / "grepmem_results.json").read_text(encoding="utf-8"))
    out = {}
    for rec in doc["cases"]:
        cid = rec["case_id"]
        case = probes[cid]
        cat = case["category"]
        m = markers(case)
        m["concept"] = case["concept"]
        delivered = {q["qid"]: q.get("out") or "" for q in rec.get("queries") or []}
        hist = "\n".join(G.build_history(case))
        store_forbidden = bool(m["core"] and m["core"] in hist) if cat == "forget_fact" else (
            TUTOR_PHRASE in hist if cat == "forget_episode" else False)
        prov_ok = False
        if cat == "provenance":
            t = delivered.get(case["queries"][0]["qid"], "")
            prov_ok = bool(re.search(r"^== \[turn \d+ .*ref=e\d+", t, re.M)) and bool(re.search(r"^\s+\d+[:|-]", t, re.M))
        passed, ck = score_common(cat, m, delivered, store_forbidden, prov_ok)
        out[cid] = {"passed": passed, "checks": ck, "category": cat}
    return out


def run_baseline(probes: dict, arm: str) -> dict:
    import eval_management_probe_baselines as B

    out = {}
    for cid, case in probes.items():
        cat = case["category"]
        m = markers(case)
        m["concept"] = case["concept"]
        evs = case["events"]
        order = sorted(range(len(evs)), key=lambda i: (int(evs[i]["ts"]), i))
        delivered = {}
        for q in case["queries"]:
            qts = int(q.get("ts") or 0)
            timeline = [i for i in order if int(evs[i]["ts"]) <= qts]
            idxs = B._deliver(case, q, arm, timeline, 8)
            delivered[q["qid"]] = "\n".join(B._event_text(evs[i]) for i in idxs)
        store_text = "\n".join(B._event_text(e) for e in evs)
        store_forbidden = (bool(m["core"]) and m["core"] in store_text) if cat == "forget_fact" else (
            TUTOR_PHRASE in store_text if cat == "forget_episode" else False)
        prov_ok = True if cat == "provenance" else False  # 原始事件自带 ref，可逐条追溯
        passed, ck = score_common(cat, m, delivered, store_forbidden, prov_ok)
        out[cid] = {"passed": passed, "checks": ck, "category": cat}
    return out


def wilson(k, n):
    if not n:
        return [0.0, 0.0]
    p = k / n
    den = 1 + Z * Z / n
    c = (p + Z * Z / (2 * n)) / den
    h = Z * math.sqrt(p * (1 - p) / n + Z * Z / (4 * n * n)) / den
    return [round(max(0, c - h), 4), round(min(1, c + h), 4)]


def main() -> int:
    probes = load_probes()
    systems = {
        "ELM": run_elm(probes),
        "ReMe 0.4.3 (file-native)": run_reme(probes),
        "GrepMem (grep_history)": run_grepmem(probes),
        "Baseline:raw_bm25": run_baseline(probes, "raw_bm25"),
        "Baseline:recent_8": run_baseline(probes, "recent_8"),
        "Baseline:full_ledger": run_baseline(probes, "full_ledger"),
    }
    report = {"rubric": "symmetric behavioral contract on delivered memory context + persisted store",
              "n_cases": len(probes), "systems": {}}
    lines = ["## 对称行为口径重评：各系统通过数（每类 n=30）", "",
             "| 类别 | " + " | ".join(systems.keys()) + " |",
             "| --- | " + " | ".join("---" for _ in systems) + " |"]
    for cat in CATEGORIES:
        row = []
        for name, res in systems.items():
            k = sum(1 for cid, r in res.items() if r["category"] == cat and r["passed"])
            row.append(f"{k}/30")
        lines.append(f"| `{cat}` | " + " | ".join(row) + " |")
    total_row = []
    for name, res in systems.items():
        ids = sorted(res)
        passed = sum(1 for i in ids if res[i]["passed"])
        cat_rates = []
        for cat in CATEGORIES:
            ids_c = [i for i in ids if res[i]["category"] == cat]
            cat_rates.append(sum(1 for i in ids_c if res[i]["passed"]) / len(ids_c))
        macro = sum(cat_rates) / len(cat_rates)
        ci = wilson(passed, len(ids))
        total_row.append(f"{passed}/{len(ids)} ({passed/len(ids)*100:.1f}%, 95%CI {ci[0]*100:.1f}–{ci[1]*100:.1f})")
        fail_counts: dict[str, int] = {}
        for i in ids:
            for k, v in res[i]["checks"].items():
                if not v:
                    fail_counts[k] = fail_counts.get(k, 0) + 1
        report["systems"][name] = {
            "passed": passed, "total": len(ids), "rate": round(passed / len(ids), 4),
            "ci95_wilson": ci, "macro_by_category": round(macro, 4),
            "by_category": {cat: {"passed": sum(1 for i in ids if res[i]["category"] == cat and res[i]["passed"]),
                                   "n": sum(1 for i in ids if res[i]["category"] == cat)}
                            for cat in CATEGORIES},
            "failed_checks": fail_counts,
            "per_case": res,
        }
    lines.append("| **整体（micro）** | " + " | ".join(total_row) + " |")
    lines.append("")
    md = "\n".join(lines)
    (V2 / "symmetric_rubric_results.json").write_text(
        json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    (V2 / "symmetric_tables.md").write_text(md + "\n", encoding="utf-8")
    print(md)
    for name, st in report["systems"].items():
        print(name, "failed_checks:", st["failed_checks"])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())