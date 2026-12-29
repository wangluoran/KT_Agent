"""Apply an explicit multi-answer rubric to saved development outputs only.

Keeps original references, outputs and strict scores untouched. Event IDs in prose
count as grounding for an alternative decision but do not repair evidence_ids.
"""
from __future__ import annotations

import argparse
import json
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
RULE = "dev-multi-answer-v1"
EVENT_ID = re.compile(r"(?<![A-Za-z0-9_])e\d{3}(?![A-Za-z0-9_])")


def judge_alternative(row, case):
    pred = row.get("prediction") or {}
    if row.get("scores", {}).get("joint_correct"):
        return {"accepted": True, "rule": "original_reference", "grounding_ids": []}
    if case["category"] not in ("persistent_error", "cross_session"):
        return {"accepted": False, "rule": "no_applicable_alternative", "grounding_ids": []}
    if not (pred.get("diagnosis") == "insufficient_evidence" and pred.get("action") == "ask_diagnostic"):
        return {"accepted": False, "rule": "not_a_cautious_diagnostic", "grounding_ids": []}
    context = row.get("context", "")
    visible = set(EVENT_ID.findall(context))
    explicit = pred.get("evidence_ids", [])
    explicit = {str(x) for x in explicit} if isinstance(explicit, list) else set()
    prose_ids = set(EVENT_ID.findall(str(pred.get("reason", ""))))
    used = (explicit | prose_ids) & visible
    historical = {e["ref"] for e in case["events"] if e["type"] == "answer"
                  and case["concept"] in e["payload"].get("concepts", [])
                  and e["payload"].get("correct") is False}
    grounded = bool(historical) and historical <= used
    return {"accepted": grounded,
            "rule": "cautious_diagnostic_with_history" if grounded else "generic_diagnostic_without_history",
            "grounding_ids": sorted(used),
            "explicit_citations_unchanged": sorted(explicit), "prose_citations": sorted(prose_ids)}


def rescore(run_dir, data_dir):
    manifest = json.loads((run_dir / "manifest.json").read_text("utf-8"))
    if manifest["split"] != "dev":
        raise ValueError("This post-hoc development rubric must not be applied to test outputs.")
    cases = {c["id"]: c for c in json.loads((data_dir / "dev.cases.json").read_text("utf-8"))}
    rows = json.loads((run_dir / "rows.json").read_text("utf-8"))
    audit = []
    for row in rows:
        if "scores" not in row:
            continue
        result = judge_alternative(row, cases[row["case_id"]])
        audit.append({"case_id": row["case_id"], "arm": row["arm"],
                      "original_accepted": row["scores"]["joint_correct"], **result})
    metrics = {}
    for arm in manifest["arms"]:
        arm_rows = [r for r in audit if r["arm"] == arm]
        metrics[arm] = {"completed": len(arm_rows),
                        "original_accepted": sum(r["original_accepted"] for r in arm_rows),
                        "multi_answer_accepted": sum(r["accepted"] for r in arm_rows),
                        "added_by_alternative": sum(r["accepted"] and not r["original_accepted"] for r in arm_rows)}
    report = {"rubric": RULE, "post_hoc_development_analysis": True,
              "independent_expert_review": False,
              "rule_description": "Also accept cautious diagnostic action for historical repeated errors when both relevant history event IDs are referenced in the supplied context and the response (structured citations or prose). Generic no-history abstention alone does not demonstrate memory use.",
              "not_changed": ["original outputs", "strict metrics", "reference files", "explicit citation scores", "held-out test set"],
              "metrics": metrics, "audit": audit}
    (run_dir / "multi_answer_rescore.json").write_text(json.dumps(report, ensure_ascii=False, indent=2), "utf-8")
    lines = ["# 多个合理答案：开发集补充评分", "",
             "这是查看开发输出后作出的评分规则修订，非预注册或独立专家盲评。原始输出、严格分数和参考文件保持不变。",
             "", "历史重复错误情境允许两种处理：针对已有错因核查，或承认当前状态不确定并先诊断。后者须引用实际提供的两条历史记录，引用可出现在理由正文；不把结构化 evidence_ids 的漏填补算成引用格式正确。",
             "", "| 配置 | 原严格通过 | 多答案规则通过 | 新增接受 |", "|---|---:|---:|---:|"]
    for arm, m in metrics.items():
        lines.append(f"| {arm} | {m['original_accepted']}/{m['completed']} | {m['multi_answer_accepted']}/{m['completed']} | {m['added_by_alternative']} |")
    lines += ["", "无记忆组谨慎提问可以是合理行为，但没有利用历史记录，不能据此算作记忆任务完成。",
              "", "若各记忆组达到满分，应得出的结论是这批短历史案例没有区分这些系统的能力，而不是证明它们在真实任务中一样强。后续应在固定开发规则后，另测长历史、干扰、状态变更与证据冲突。",
              "", "逐条接受理由与引用编号见 multi_answer_rescore.json；20 个留出案例未测试，也未修改参考标签。"]
    (run_dir / "multi_answer_rescore.md").write_text("\n".join(lines) + "\n", "utf-8")
    return metrics


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--run", type=Path, default=ROOT / "reports/elm/education_memory_v1_dev_qwen")
    parser.add_argument("--data", type=Path, default=ROOT / "data/evaluation/education_memory_v1")
    args = parser.parse_args()
    print(json.dumps(rescore(args.run, args.data), ensure_ascii=False, indent=2))
