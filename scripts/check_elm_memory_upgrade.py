"""Replay only the recorded dev trajectories; compare memory traces, no LLM calls."""
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from kt.elm.service import ELMService
from scripts.eval_education_memory_multiturn import ingest
from scripts.validate_education_memory_multiturn import read


def main():
    data = ROOT / "data/evaluation/education_memory_v2"
    old = ROOT / "reports/elm/multiturn_v2_dev_medium_qwen/traces"
    out = ROOT / "reports/elm/framework_upgrade_v2"
    out.mkdir(parents=True, exist_ok=True)
    annotations = {a["trajectory_id"]: a["events"] for a in read(data / "dev.event_annotations.jsonl")}
    rows = []
    for t in read(data / "dev.trajectories.jsonl"):
        if t["difficulty"] != "medium" or t["variant"] != 1:
            continue
        svc = ELMService(root=out / "memory")
        cursor, source_map = 0, {}
        for cp in t["checkpoints"]:
            for session in t["sessions"][cursor:cp["session_count"]]:
                ingest(svc, t, session, annotations[t["id"]], source_map)
            cursor = cp["session_count"]
            now = 1780000000 + t["sessions"][cursor-1]["day"] * 86400 + 120
            bundle = svc.bundle(t["student_id"], {"concepts": [t["concept"]], "query": cp["query"]}, now=now)
            before = json.loads((old / f"{cp['id']}.json").read_text("utf-8"))["bundle"]
            row = {"checkpoint": cp["id"], "request": cp["query"], "before": before, "after": bundle,
                   "stored_facts": svc.fact_store.load(t["student_id"]),
                   "chain_ok": svc.store.verify_chain(t["student_id"])["ok"]}
            rows.append(row)
    (out / "trace_comparison.json").write_text(json.dumps(rows, ensure_ascii=False, indent=2), "utf-8")
    lines = ["# ELM 框架修改：开发轨迹重放检查", "", "未调用模型、未重新打分；旧实验报告原样保留。这里只比较从相同开发事件得到的记忆。", "",
             "| 检查点 | 原记忆条数 | 新记忆条数 | 原始事件链 |", "|---|---:|---:|---|"]
    for r in rows:
        count = lambda b: sum(len(b[k]) for k in ("beliefs", "facts", "episodes"))
        lines.append(f"| {r['checkpoint']} | {count(r['before'])} | {count(r['after'])} | {'通过' if r['chain_ok'] else '失败'} |")
    lines += ["", "条数增多不表示质量提高。重点核查：P1可召回对话、P2聚合跨会话错因、P3标记改善且保留历史、P4将自述与客观作答分开并优先提供待继续记录。",
              "", "完整前后内容、候选及打分项见 trace_comparison.json。规则识别的‘待继续’是历史线索，尚非可自动解决任意指代的任务追踪器。"]
    (out / "report.md").write_text("\n".join(lines) + "\n", "utf-8")
    print(f"Replayed {len(rows)} checkpoints; all chains valid: {all(r['chain_ok'] for r in rows)}")


if __name__ == "__main__":
    main()
