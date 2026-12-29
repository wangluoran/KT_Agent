"""Read-only stage breakdown of completed v2 experiment outputs."""
import argparse
import json
from pathlib import Path

DIMENSIONS = ("historical_fact_accuracy", "state_update", "evidence_support", "action_appropriateness")


def summarize(out):
    rows = json.loads((out / "rows.json").read_text("utf-8"))
    manifest = json.loads((out / "manifest.json").read_text("utf-8"))
    arms = manifest["arms"]
    stages = list(dict.fromkeys(r["stage"] for r in sorted(rows, key=lambda r: r["checkpoint_id"])))
    result = {}
    for stage in stages:
        result[stage] = {}
        for arm in arms:
            selected = [r for r in rows if r["stage"] == stage and r["arm"] == arm]
            scored = [r for r in selected if r.get("answer_schema_valid") and r.get("judge", {}).get("schema_valid")]
            item = {"attempted": len(selected), "scored": len(scored),
                    "context_chars_mean": round(sum(r["context_chars"] for r in selected) / max(1, len(selected)), 1)}
            if scored:
                item.update({d: round(sum(r["judge"]["parsed"][d] for r in scored) / len(scored), 3) for d in DIMENSIONS})
                item["invisible_citation_count"] = sum(len(r.get("invisible_citation_ids", [])) for r in scored)
            result[stage][arm] = item
    # Distinguish protocol coverage from quality; pending/error rows aren't zeros.
    expected = manifest["checkpoint_count"] * len(arms)
    payload = {"expected_rows": expected, "finished_rows": len(rows), "partial": len(rows) != expected,
               "dimensions_scale": "0 to 2, same-model judge; not expert evaluation", "by_stage": result}
    (out / "by_stage.json").write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", "utf-8")
    lines = ["# 多轮实验：分阶段结果", "", f"已记录 {len(rows)}/{expected} 组。各项为同模型裁判的0—2分，不是客观正确率。",
             "", "不同维度分别报告，不压成一个教学效果总分。样本来自同主题轨迹，不计算独立样本显著性。", ""]
    for stage in stages:
        lines += [f"## {stage}", "", "| 组别 | 评分数 | 历史事实 | 状态更新 | 证据支持 | 教学动作 | 平均输入字符 |",
                  "|---|---:|---:|---:|---:|---:|---:|"]
        for arm in arms:
            m = result[stage][arm]
            lines.append(f"| {arm} | {m['scored']}/{m['attempted']} | " +
                         " | ".join(str(m.get(d, "—")) for d in DIMENSIONS) + f" | {m['context_chars_mean']} |")
        lines.append("")
    (out / "by_stage.md").write_text("\n".join(lines) + "\n", "utf-8")
    return payload


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", type=Path)
    args = parser.parse_args()
    print(json.dumps(summarize(args.directory), ensure_ascii=False, indent=2))
