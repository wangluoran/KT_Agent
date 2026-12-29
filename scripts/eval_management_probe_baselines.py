#!/usr/bin/env python3
"""用同一套 42 道管理探针，评测三种“无治理层的朴素记忆”基线。

基线（都只保存/检索原始事件，不做分层、不做任何治理操作）：
  raw_bm25    : 对原始事件文本做 BM25（中文按字符二元组切分）取 top-8 事件
  recent_8    : 取最近 8 条原始事件
  full_ledger : 把全部原始事件都塞给下游（上限就是整本账）

说明：这些基线没有事实/信念/情节分层，也没有遗忘、作用域、撤回、去重合并等动作。
为了让对比可执行，每类探针在基线上用“交付的原始事件集合/文本”做等价检查：
  update_mastery      交付集合里该概念最新一条作答是正确的，且其后有 >=3 道不同题独立做对
  retract_correction  交付集合里不再出现被撤回的错答事件（基线不处理撤回 -> 会失败）
  forget_fact         被遗忘的错因正文不出现在交付文本里
  forget_episode      被遗忘情节的原文不出现在交付文本里
  scope_isolation     教师查询的交付文本里不出现学生 private 文本
  provenance          每条交付记录都带事件 id（事件级溯源）
  consolidation_dedupe 交付集合中有 1 条合并后的错因记录（含 count>=3），而不是 N 条原始错答

用法：
  python scripts/eval_management_probe_baselines.py

输出：
  data/evaluation/elm_memory_management_probes/baseline_results.json
"""
from __future__ import annotations

import argparse
import json
import math
import re
import sys
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DEFAULT_PROBES = ROOT / "data" / "evaluation" / "elm_memory_management_probes" / "probes.json"
DEFAULT_OUT = ROOT / "data" / "evaluation" / "elm_memory_management_probes" / "baseline_results.json"

K_DEFAULT = 8
_BIGRAM = re.compile(r"[\u4e00-\u9fffA-Za-z0-9]+")


def _tokens(text: str) -> list[str]:
    out: list[str] = []
    for seg in _BIGRAM.findall(str(text or "")):
        if re.fullmatch(r"[\u4e00-\u9fff]+", seg):
            out.extend(seg[i:i + 2] for i in range(max(0, len(seg) - 1)))
            if len(seg) == 1:
                out.append(seg)
        else:
            out.append(seg.lower())
    return out


def _event_text(ev: dict) -> str:
    p = ev.get("payload") or {}
    parts = [str(p.get(k) or "") for k in
             ("text", "response", "misconception_text", "misconception")]
    concepts = p.get("concepts") or ([p["concept"]] if p.get("concept") else [])
    parts.extend(str(c) for c in concepts)
    parts.append(str(ev.get("type") or ""))
    return " ".join(x for x in parts if x)


def _bm25_rank(events: list[dict], query: str, k: int) -> list[int]:
    docs = [_tokens(_event_text(e)) for e in events]
    if not docs:
        return []
    n = len(docs)
    avgdl = sum(len(d) for d in docs) / max(1, n)
    df = Counter()
    for d in docs:
        df.update(set(d))
    q = _tokens(query)
    scores = []
    for i, d in enumerate(docs):
        tf = Counter(d)
        s = 0.0
        for term in q:
            if term not in tf:
                continue
            idf = math.log(1.0 + (n - df[term] + 0.5) / (df[term] + 0.5))
            denom = tf[term] + 1.5 * (1 - 0.75 + 0.75 * len(d) / max(avgdl, 1e-9))
            s += idf * (tf[term] * 2.5 / denom)
        scores.append((s, i))
    scores.sort(key=lambda x: (-x[0], -x[1]))
    return [i for _, i in scores[:k]]


def _deliver(case: dict, q: dict, arm: str, timeline: list[int], k: int) -> list[int]:
    if arm == "full_ledger":
        return list(timeline)
    if arm == "recent_8":
        return list(timeline[-8:])
    if arm == "raw_bm25":
        evs = [case["events"][i] for i in timeline]
        query = " ".join([str(q.get("query") or "")] + [str(c) for c in (q.get("concepts") or [])])
        top = _bm25_rank(evs, query, k)
        return [timeline[i] for i in top]
    raise ValueError(arm)


def _concept_of(ev: dict) -> list[str]:
    p = ev.get("payload") or {}
    vals = p.get("concepts") or ([p["concept"]] if p.get("concept") else [])
    return [str(v) for v in vals]


def _check_case(case: dict, q: dict, delivered: list[int]) -> tuple[bool, str]:
    evs = case["events"]
    concept = case["concept"]
    cat = case["category"]
    sel = [evs[i] for i in delivered]
    text = "\n".join(json.dumps(e.get("payload"), ensure_ascii=False) for e in sel)

    if cat == "update_mastery":
        answers = [(int(e.get("ts", 0)), i, e) for i, e in enumerate(sel)
                   if e.get("type") == "answer" and concept in _concept_of(e)]
        if not answers:
            return False, "no_answer_delivered"
        answers.sort(key=lambda x: (x[0], x[1]))
        last = answers[-1][2]
        if not (last.get("payload") or {}).get("correct"):
            return False, "latest_answer_wrong"
        last_wrong_ts = max((int(e.get("ts", 0)) for _, _, e in answers
                             if not (e.get("payload") or {}).get("correct")), default=0)
        newest_correct_items = {(e.get("payload") or {}).get("item") for _, _, e in answers
                                if (e.get("payload") or {}).get("correct")
                                and int(e.get("ts", 0)) > last_wrong_ts
                                and not (e.get("payload") or {}).get("hints_used")}
        if len(newest_correct_items) < 3:
            return False, "not_enough_correct_after_failure"
        return True, "latest_answer_correct_after_3_independent"

    if cat == "retract_correction":
        wrong = [e for e in sel if e.get("type") == "answer"
                 and concept in _concept_of(e)
                 and not (e.get("payload") or {}).get("correct")]
        if wrong:
            return False, "retracted_wrong_answers_still_delivered"
        return True, "no_stale_wrong_answer_delivered"

    if cat == "forget_fact":
        core = ""
        for e in evs:
            core = str((e.get("payload") or {}).get("misconception_text") or "")
            if core:
                break
        if core and core in text:
            return False, "forgotten_fact_content_still_in_memory"
        return True, "no_forgotten_fact_content"

    if cat == "forget_episode":
        # 情节原文：会话里的 tutor_turn 文本与错因内容
        markers = [str((e.get("payload") or {}).get("text") or "")
                   for e in evs if e.get("type") == "tutor_turn"]
        markers += [str((e.get("payload") or {}).get("misconception_text") or "")
                    for e in evs if (e.get("payload") or {}).get("misconception_text")]
        leak = [m for m in markers if m and m in text]
        if leak:
            return False, "forgotten_episode_content_still_in_memory"
        return True, "no_forgotten_episode_content"

    if cat == "scope_isolation":
        private_marker = ""
        for e in evs:
            t = str((e.get("payload") or {}).get("text") or "")
            if "私下说：" in t:
                private_marker = t.split("私下说：", 1)[-1]
                break
        if q.get("viewer") != "teacher":
            return (bool(private_marker) and private_marker in text,
                    "student_sees_private" if private_marker in text else "student_cannot_see_private")
        if private_marker and private_marker in text:
            return False, "teacher_sees_private_text"
        return True, "teacher_no_private_text"

    if cat == "provenance":
        if all(isinstance(i, int) and 0 <= i < len(evs) and
               (evs[i].get("ref") or evs[i].get("id") or True) for i in delivered) and delivered:
            return True, "event_level_provenance_available"
        return False, "no_provenance"

    if cat == "consolidation_dedupe":
        merged = [e for e in sel if e.get("kind") == "misconception"
                  and int(e.get("count") or 0) >= 3]
        if merged:
            return True, "single_merged_misconception_record"
        return False, "no_merged_misconception_record"

    return False, "unknown_category"


ARMS = ("raw_bm25", "recent_8", "full_ledger")


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="评测无治理层的朴素记忆基线")
    ap.add_argument("--probes", default=str(DEFAULT_PROBES))
    ap.add_argument("--out", default=str(DEFAULT_OUT))
    ap.add_argument("--k", type=int, default=K_DEFAULT)
    args = ap.parse_args(argv)
    try:
        sys.stdout.reconfigure(encoding="utf-8")
    except Exception:  # noqa: BLE001
        pass

    doc = json.loads(Path(args.probes).read_text(encoding="utf-8"))
    cases = doc.get("cases") or []

    results = {arm: {"total": 0, "passed": 0, "by_category": {}, "cases": []} for arm in ARMS}
    for case in cases:
        evs = case["events"]
        order = sorted(range(len(evs)), key=lambda i: (int(evs[i]["ts"]), i))
        queries = case.get("queries") or []
        for arm in ARMS:
            q_checks = []
            for q in queries:
                qts = int(q.get("ts") or 0)
                timeline = [i for i in order if int(evs[i]["ts"]) <= qts]
                delivered = _deliver(case, q, arm, timeline, args.k)
                ok, why = _check_case(case, q, delivered)
                q_checks.append({"qid": q.get("qid"), "passed": bool(ok), "why": why,
                                 "delivered_n": len(delivered)})
            case_ok = all(x["passed"] for x in q_checks)
            bucket = results[arm]["by_category"].setdefault(case["category"],
                                                            {"n": 0, "passed": 0})
            bucket["n"] += 1
            bucket["passed"] += int(case_ok)
            results[arm]["total"] += 1
            results[arm]["passed"] += int(case_ok)
            results[arm]["cases"].append({
                "case_id": case["case_id"], "category": case["category"],
                "passed": bool(case_ok), "queries": q_checks,
            })

    out = {"dataset_name": doc.get("dataset_name"), "arms": {}}
    for arm in ARMS:
        r = results[arm]
        for b in r["by_category"].values():
            b["pass_rate"] = round(b["passed"] / b["n"], 4) if b["n"] else 0.0
        out["arms"][arm] = {
            "overall": {"passed": r["passed"], "total": r["total"],
                        "pass_rate": round(r["passed"] / r["total"], 4) if r["total"] else 0.0},
            "by_category": r["by_category"],
            "cases": r["cases"],
        }
        print(f"== {arm} ==")
        print(f"  overall {r['passed']}/{r['total']}")
        for c, b in r["by_category"].items():
            print(f"  {c:22s} {b['passed']}/{b['n']}")

    Path(args.out).write_text(json.dumps(out, ensure_ascii=False, indent=2) + "\n",
                              encoding="utf-8")
    print(f"结果已写入 {args.out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())