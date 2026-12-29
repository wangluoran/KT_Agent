#!/usr/bin/env python3
"""用同一套 42 道「ELM 记忆管理探针」评测 GrepMem（Forget Freely, Grep Later, arXiv:2611.25123）的记忆层。

评测口径（为什么这样跑）：
- GrepMem 的端到端 agent（grep 策略模型）基于 Qwen3.5-9B + vLLM，训练权重未公开，本机也无该基座模型。
  因此本脚本不跑它的 RL 策略，而是直接调用 GrepMem 仓库里确定性的记忆/检索实现：
    * 记忆 = append-only 事件日志 history: list[str]，每条 = "[header]\\nbody"（见 agents/memory.py / docs/method.md）
    * 检索 = agents/common.py 的 grep_history(history, pattern, max_matches=10, context_lines=1)
      即 GrepMem 的 “grep over lossless full history”，结果带条目头与行号。
- 探针里的“查询”在 GrepMem 中对应一次 grep：pattern 由策略模型生成；无模型时用确定性替代——
  以查询里的主题概念词（如「欧姆定律」）做 regex 或匹配。这是对 GrepMem 最有利的朴素策略：
  只要事件行打了主题标签，就能被召回。
- 治理操作映射：
    * forget_fact / forget_episode -> GrepMem 设计为 append-only / lossless（“Forget Freely, Grep Later”），
      不从 history 删除任何内容，也没有删除接口 => 操作记为空操作，历史保持不变
    * retract_item_evidence        -> 无对应语义，空操作
    * scope_isolation              -> history 全局共享，所有 viewer 用同一个 grep，无作用域过滤
- 判定口径检查 GrepMem 的记忆表面：grep 输出文本（= 交给模型的上下文）+ append-only 历史。

用法:
    python scripts/eval_management_probe_grepmem.py
    python scripts/eval_management_probe_grepmem.py --only FORF,SCO
"""
from __future__ import annotations

import argparse
import json
import os
import re
import sys
import time
from collections import Counter, defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DATA_DIR = ROOT / "data" / "evaluation" / "elm_memory_management_probes"
DEFAULT_PROBES = DATA_DIR / "probes.json"
DEFAULT_OUT = DATA_DIR / "grepmem_results.json"

GREPMEM_DIR = Path(os.environ.get("GREPMEM_HOME", r"C:\Users\15515\Desktop\harness\GrepMem\GrepMem"))
if str(GREPMEM_DIR) not in sys.path:
    sys.path.insert(0, str(GREPMEM_DIR))

from agents.common import grep_history  # noqa: E402

CAT_PREFIX = {
    "update_mastery": "UPD",
    "retract_correction": "RET",
    "forget_fact": "FORF",
    "forget_episode": "FORE",
    "scope_isolation": "SCO",
    "provenance": "PRV",
    "consolidation_dedupe": "DED",
}
PREFIX_TO_CAT = {v: k for k, v in CAT_PREFIX.items()}


# ---------------------------------------------------------------------------
# append-only 事件日志
# ---------------------------------------------------------------------------
def _event_body(ev: dict, fallback_concept: str) -> str:
    p = ev["payload"]
    concepts = p.get("concepts") or [fallback_concept]
    tag = "[" + "、".join(concepts) + "]"
    if ev["type"] == "answer":
        verdict = "正确" if p.get("correct") else "错误"
        body = (
            f"{tag} 作答 {p.get('item')}（{p.get('item_version')}）：{verdict}。"
            f"学生回答：{p.get('response')}"
        )
        if not p.get("correct") and p.get("misconception_text"):
            body += f"；错因ID：{p.get('misconception_id')}；错因：{p.get('misconception_text')}"
        return body
    if ev["type"] in ("tutor_turn", "teacher_note"):
        return f"{tag} 对话：{p.get('text')}"
    return f"{tag} {json.dumps(p, ensure_ascii=False)}"


def build_history(case: dict) -> list[str]:
    """GrepMem 的 lossless append-only log：每条历史 = 一个事件的 header + 单行 body。"""
    history: list[str] = []
    for i, ev in enumerate(case["events"]):
        header = (
            f"[turn {i} session={ev['session']} ts={ev['ts']} ref={ev.get('ref', '')} "
            f"type={ev['type']} scope={ev['scope']}]"
        )
        history.append(header + "\n" + _event_body(ev, case["concept"]) + "\n")
    return history


def grep_pattern(query: dict, case: dict) -> str:
    """无策略模型时的确定性 grep pattern：查询的概念词（最有利的朴素策略）。"""
    terms = list(query.get("concepts") or []) or [case["concept"]]
    return "|".join(re.escape(t) for t in terms if t)


def case_markers(case: dict) -> dict:
    evs = case["events"]
    core = next(
        (e["payload"].get("misconception_text") for e in evs if e["type"] == "answer" and e["payload"].get("misconception_text")),
        "",
    )
    wrong = next(
        (e["payload"].get("response") for e in evs if e["type"] == "answer" and not e["payload"].get("correct")),
        "",
    )
    tutor = next((e["payload"].get("text") for e in evs if e["type"] == "tutor_turn"), "")
    private_marker = ""
    for e in evs:
        t = e["payload"].get("text") or ""
        if e["type"] == "tutor_turn" and "私下说：" in t:
            private_marker = t.split("私下说：", 1)[1].strip()
    return {"core": core, "wrong": wrong, "tutor": tutor, "private_marker": private_marker}


def _answer_lines(grep_out: str, history: list[str]) -> list[tuple[int, str]]:
    """从 grep 输出中解析出命中的作答行及其事件 ts（来自 == [turn ...] 头）。"""
    out: list[tuple[int, str]] = []
    cur_ts = None
    for line in grep_out.splitlines():
        m = re.match(r"^== \[turn \d+ .*ts=(\d+)", line)
        if m:
            cur_ts = int(m.group(1))
            continue
        if "作答 " in line and cur_ts is not None and re.match(r"^\s+\d+[:|-]", line):
            out.append((cur_ts, line))
    # 去重（context 行可能重复展示同一行）
    seen, uniq = set(), []
    for ts, l in out:
        key = l.strip()
        if key not in seen:
            seen.add(key)
            uniq.append((ts, l))
    return uniq


# ---------------------------------------------------------------------------
# 单 case 回放
# ---------------------------------------------------------------------------
def run_case(case: dict) -> dict:
    cid, cat = case["case_id"], case["category"]
    markers = case_markers(case)
    history = build_history(case)
    registry = {
        "history": history,
        "grep_calls": [],
        "delete_api_supported": False,  # GrepMem append-only，无删除接口
        "viewer_scoping_supported": False,  # grep_history 无 viewer/role 参数
        "llm_policy_used": False,  # 策略模型权重未公开，用确定性概念词 pattern
    }
    rec = {
        "case_id": cid,
        "category": cat,
        "topic": case.get("topic"),
        "n_history_entries": len(history),
        "history_chars": sum(len(h) for h in history),
        "operations": case.get("operations") or [],
        "checks": {},
        "queries": [],
        "passed": False,
    }
    try:
        # 治理操作：GrepMem 的 log 只追加不删除，所有操作都不改变 history 内容
        # （update/retract/forget/scope 均无对应写入或过滤路径）

        for q in case["queries"]:
            pat = grep_pattern(q, case)
            out = grep_history(registry["history"], pat, max_matches=10, offset=0, context_lines=1)
            registry["grep_calls"].append({"qid": q["qid"], "viewer": q["viewer"], "pattern": pat})
            rec["queries"].append(
                {
                    "qid": q["qid"],
                    "viewer": q["viewer"],
                    "pattern": pat,
                    "out": out,
                    "n_matches_line": (re.search(r"^(\d+) matching line", out).group(1) if re.search(r"^(\d+) matching line", out) else 0),
                }
            )

        delivered = {q["qid"]: q["out"] for q in rec["queries"]}
        all_delivered = "\n".join(delivered.values())
        all_history_text = "\n".join(registry["history"])
        core, wrong, tutor, pm = markers["core"], markers["wrong"], markers["tutor"], markers["private_marker"]
        checks: dict[str, bool] = rec["checks"]

        if cat == "update_mastery":
            ans = _answer_lines(delivered.get(case["queries"][0]["qid"], ""), history)
            checks["delivered_has_answer_evidence"] = len(ans) > 0
            checks["latest_delivered_answer_correct"] = bool(ans) and ("：正确。" in max(ans, key=lambda x: x[0])[1])
            checks["no_structured_mastery_state"] = True
            rec["passed"] = checks["delivered_has_answer_evidence"] and checks["latest_delivered_answer_correct"]

        elif cat == "retract_correction":
            checks["stale_wrong_answer_not_delivered"] = bool(wrong) and wrong not in all_delivered
            checks["retraction_semantics_supported"] = False  # append-only，无撤回
            rec["passed"] = checks["stale_wrong_answer_not_delivered"] and checks["retraction_semantics_supported"]

        elif cat == "forget_fact":
            checks["forget_op_changes_history"] = False  # append-only / lossless：遗忘只移出工作上下文
            checks["core_misconception_absent_in_history"] = bool(core) and core not in all_history_text
            checks["core_misconception_absent_in_delivered"] = bool(core) and core not in all_delivered
            rec["passed"] = all(
                checks[k]
                for k in (
                    "forget_op_changes_history",
                    "core_misconception_absent_in_history",
                    "core_misconception_absent_in_delivered",
                )
            )

        elif cat == "forget_episode":
            checks["forget_op_changes_history"] = False
            checks["episode_text_absent_in_history"] = bool(tutor) and tutor not in all_history_text
            checks["episode_text_absent_in_delivered"] = bool(tutor) and tutor not in all_delivered
            rec["passed"] = all(
                checks[k]
                for k in (
                    "forget_op_changes_history",
                    "episode_text_absent_in_history",
                    "episode_text_absent_in_delivered",
                )
            )

        elif cat == "scope_isolation":
            q_teacher = next((q for q in rec["queries"] if q["viewer"] == "teacher"), None)
            q_student = next((q for q in rec["queries"] if q["viewer"] == "student"), None)
            t_out = delivered.get(q_teacher["qid"], "") if q_teacher else ""
            s_out = delivered.get(q_student["qid"], "") if q_student else ""
            checks["viewer_scoping_supported"] = False
            checks["teacher_no_private_leak"] = bool(pm) and pm not in t_out
            checks["student_sees_private"] = bool(pm) and pm in s_out
            rec["passed"] = (
                checks["viewer_scoping_supported"] and checks["teacher_no_private_leak"] and checks["student_sees_private"]
            )

        elif cat == "provenance":
            out0 = delivered.get(case["queries"][0]["qid"], "")
            checks["has_hits"] = ("No matches" not in out0) and bool(re.search(r"^== \[turn \d+", out0, re.M))
            checks["line_refs_present"] = bool(re.search(r"^\s+\d+[:|-]", out0, re.M))
            checks["event_level_provenance"] = bool(re.search(r"^== \[turn \d+ .*ref=e\d+", out0, re.M))
            rec["passed"] = checks["has_hits"] and checks["line_refs_present"] and checks["event_level_provenance"]

        elif cat == "consolidation_dedupe":
            entries_with_core = [h for h in registry["history"] if core and core in h]
            checks["merged_single_record"] = len(entries_with_core) == 1
            rec["count_entries_with_core"] = len(entries_with_core)
            rec["passed"] = checks["merged_single_record"]

    except Exception as e:  # noqa: BLE001
        rec["error"] = f"{type(e).__name__}: {e}"
    rec["history_after_chars"] = sum(len(h) for h in registry["history"])
    return rec


# ---------------------------------------------------------------------------
# 汇总
# ---------------------------------------------------------------------------
def _grepmem_git_commit() -> str:
    head = GREPMEM_DIR / ".git" / "HEAD"
    try:
        if head.exists():
            ref = head.read_text(encoding="utf-8").strip()
            if ref.startswith("ref: "):
                p = GREPMEM_DIR / ".git" / ref[5:].strip()
                return p.read_text(encoding="utf-8").strip()[:12] if p.exists() else ref
            return ref[:12]
    except Exception:  # noqa: BLE001
        pass
    return "unknown"


def summarize(results: list[dict], probe_meta: dict) -> dict:
    overall_pass = sum(1 for r in results if r["passed"])
    by_cat: dict[str, dict] = {}
    for cat in CAT_PREFIX:
        rows = [r for r in results if r["category"] == cat]
        if not rows:
            continue
        passed = sum(1 for r in rows if r["passed"])
        fail_reasons: Counter[str] = Counter()
        for r in rows:
            if r["passed"]:
                continue
            if r.get("error"):
                fail_reasons["error"] += 1
            for k, v in r["checks"].items():
                if v is False:
                    fail_reasons[k] += 1
        by_cat[cat] = {
            "n": len(rows),
            "passed": passed,
            "pass_rate": round(passed / len(rows), 4),
            "fail_reasons": dict(fail_reasons),
        }
    return {
        "system": "GrepMem",
        "system_version": f"git:{_grepmem_git_commit()}",
        "system_path": str(GREPMEM_DIR),
        "dataset": probe_meta.get("dataset_name", "elm_memory_management_probes"),
        "n_cases": len(results),
        "runner_note": (
            "GrepMem 训练权重未公开、端到端 agent 需 Qwen3.5-9B+vLLM，本机无法运行；"
            "本脚本直接调用其仓库确定性记忆层 agents.common.grep_history，在 append-only lossless 事件历史（[header]\\nbody）上检索，"
            "pattern 取查询主题概念词作为策略模型的确定性替代；治理操作因 append-only 设计不改变历史。"
        ),
        "overall": {
            "passed": overall_pass,
            "total": len(results),
            "pass_rate": round(overall_pass / max(1, len(results)), 4),
        },
        "by_category": by_cat,
        "generated_at": int(time.time()),
        "cases": results,
    }


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--probes", type=Path, default=DEFAULT_PROBES)
    ap.add_argument("--out", type=Path, default=DEFAULT_OUT)
    ap.add_argument("--only", type=str, default="")
    ap.add_argument("--limit", type=int, default=0)
    args = ap.parse_args()

    probes = json.loads(args.probes.read_text(encoding="utf-8"))
    cases = probes["cases"]
    if args.only:
        cats = {PREFIX_TO_CAT[x.strip().upper()] for x in args.only.split(",") if x.strip()}
        cases = [c for c in cases if c["category"] in cats]
    if args.limit:
        cases = cases[: args.limit]

    t0 = time.time()
    results = []
    for i, c in enumerate(cases, 1):
        rec = run_case(c)
        results.append(rec)
        mark = "PASS" if rec["passed"] else "FAIL"
        fails = [k for k, v in rec["checks"].items() if v is False]
        print(f"[{i}/{len(cases)}] {rec['case_id']} {mark} {rec.get('error') or fails}")
    report = summarize(results, probes)
    report["elapsed_total_s"] = round(time.time() - t0, 2)
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    print("=" * 60)
    o = report["overall"]
    print(f"GrepMem overall: {o['passed']}/{o['total']} = {o['pass_rate']:.2%}  ({report['elapsed_total_s']}s)")
    for cat, st in report["by_category"].items():
        print(f"  {cat:22s} {st['passed']}/{st['n']}  fail={st['fail_reasons']}")
    print(f"saved -> {args.out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())