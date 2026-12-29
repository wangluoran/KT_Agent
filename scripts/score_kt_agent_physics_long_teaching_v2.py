"""KT-Agent 物理长教学记录记忆评测数据集 v2 连续评分器（0-100）。

结构化分项：概念判断 / 错因或表现 / 具体课次证据 / 教学动作；
并带反关键词堆砌惩罚：一次回答堆多个无关物理概念或超长灌水会被降权。
"""
from __future__ import annotations

import argparse
import json
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DATA = ROOT / "data" / "evaluation" / "kt_agent_physics_long_teaching_v2" / "dataset.json"
ALL_CONCEPTS = [
    "欧姆定律", "浮力", "杠杆平衡", "压强", "速度", "密度", "功和功率", "光的反射",
    "凸透镜成像", "物态变化", "比热容", "串并联电路", "机械效率", "电功率", "牛顿第一定律",
    "声音的特性", "电路故障", "光的折射", "大气压强", "能量守恒",
]


def norm(s: str) -> str:
    return re.sub(r"[\s，。；：、,.!?！？：；\"'“”‘’（）()\[\]【】的]", "", str(s or "").lower())


def score_query(q: dict, answer: str) -> dict:
    sc = q.get("scoring") or {}
    ans = norm(answer)
    groups = sc.get("groups") or []
    total_w = sum(float(g.get("weight", 0)) for g in groups) or 1.0
    got = 0.0
    hits = []
    for g in groups:
        aliases = [a for a in g.get("any_of", []) if norm(a)]
        if any(norm(a) in ans for a in aliases):
            got += float(g.get("weight", 0))
            hits.append(True)
        else:
            hits.append(False)
    raw = 100.0 * got / total_w
    # 反关键词堆砌：一次回答里出现多个非目标概念，或超长堆词，降权
    focus = [norm(x) for x in q.get("focus_concepts", [])]
    mentioned = []
    for c in ALL_CONCEPTS:
        if norm(c) in ans and not any(norm(f) in norm(c) or norm(c) in norm(f) for f in focus):
            mentioned.append(c)
    penalty = 1.0
    if len(mentioned) > 2:
        penalty *= 0.15
    elif len(mentioned) > 1:
        penalty *= 0.5
    if len(str(answer or "")) > 600:
        penalty *= 0.8
    score = max(0.0, raw * penalty)
    return {"score": score, "detail": {"group_hits": hits, "raw": round(raw, 2),
                                        "extra_concepts": mentioned[:8], "penalty": penalty}}


def load_preds(path: Path) -> dict:
    raw = json.loads(path.read_text(encoding="utf-8"))
    if isinstance(raw, dict) and "answers" in raw and isinstance(raw["answers"], dict):
        return raw["answers"]
    if isinstance(raw, dict):
        return raw
    if isinstance(raw, list):
        return {str(x.get("id") or x.get("query_id")): x.get("answer", "") for x in raw}
    raise ValueError("unsupported predictions format")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--dataset", default=str(DATA))
    ap.add_argument("--predictions", required=True)
    ap.add_argument("--out", default="")
    args = ap.parse_args()
    dataset = json.loads(Path(args.dataset).read_text(encoding="utf-8"))
    preds = load_preds(Path(args.predictions))
    rows, missing = [], 0
    for case in dataset["cases"]:
        for q in case["queries"]:
            qid = q["id"]
            if qid not in preds:
                missing += 1
            ans = preds.get(qid, "")
            r = score_query(q, ans)
            rows.append({"query_id": qid, "case_id": case["id"], "category": q["category"],
                         "score": round(r["score"], 2), "answer": ans, "detail": r["detail"]})
    n = len(rows)
    overall = sum(r["score"] for r in rows) / n if n else 0.0
    by_cat = {}
    for cat in sorted({r["category"] for r in rows}):
        sub = [r["score"] for r in rows if r["category"] == cat]
        by_cat[cat] = {"n": len(sub), "score": round(sum(sub) / len(sub), 2)}
    result = {"dataset": dataset["dataset_name"], "n_queries": n, "missing_predictions": missing,
              "overall_score": round(overall, 2), "by_category": by_cat, "rows": rows}
    if args.out:
        Path(args.out).write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps({k: v for k, v in result.items() if k != "rows"}, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()