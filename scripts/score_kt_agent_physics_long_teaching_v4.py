"""KT-Agent 物理长教学记录记忆评测数据集 v4 连续评分器（0-100）。

- 结构化分项：概念 / 错因或表现 / 具体课次证据 / 教学动作；
- 反关键词堆砌：一次回答堆多个非目标物理概念或超过 600 字会被大幅降权；
- 反课次灌水：一次回答列出过多不同课次会被降权；
- 按案例聚类 bootstrap 给出 95% 置信区间，避免同案例题目相关性导致的假显著。
"""
from __future__ import annotations

import argparse
import json
import random
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DATA = ROOT / "data" / "evaluation" / "kt_agent_physics_long_teaching_v4" / "dataset.json"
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
    focus = [norm(x) for x in q.get("focus_concepts", [])]
    mentioned = [c for c in ALL_CONCEPTS
                 if norm(c) in ans and not any(norm(f) in norm(c) or norm(c) in norm(f) for f in focus)]
    penalty = 1.0
    if len(mentioned) > 2:
        penalty *= 0.15
    elif len(mentioned) > 1:
        penalty *= 0.5
    cited_sessions = {int(x) for x in re.findall(r"第\s*(\d{1,2})\s*(?:次课|周|节课|次)", str(answer or ""))}
    if len(cited_sessions) > 6:
        penalty *= 0.2
    elif len(cited_sessions) > 3:
        penalty *= 0.5
    if len(str(answer or "")) > 600:
        penalty *= 0.8
    score = max(0.0, raw * penalty)
    return {"score": score, "detail": {"group_hits": hits, "raw": round(raw, 2),
                                        "extra_concepts": mentioned[:8],
                                        "cited_sessions": sorted(cited_sessions),
                                        "penalty": penalty}}


def cluster_bootstrap_ci(case_scores: dict, seed: int = 20261223, n_boot: int = 2000):
    ids = sorted(case_scores)
    if not ids:
        return [0.0, 0.0]
    rng = random.Random(seed)
    means = []
    for _ in range(n_boot):
        pick = [rng.choice(ids) for _ in ids]
        vals = [x for cid in pick for x in case_scores[cid]]
        means.append(sum(vals) / len(vals))
    means.sort()
    return [round(means[int(0.025 * n_boot)], 2), round(means[int(0.975 * n_boot) - 1], 2)]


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
    case_scores = {}
    for case in dataset["cases"]:
        for q in case["queries"]:
            qid = q["id"]
            if qid not in preds:
                missing += 1
            ans = preds.get(qid, "")
            r = score_query(q, ans)
            rows.append({"query_id": qid, "case_id": case["id"], "category": q["category"],
                         "score": round(r["score"], 2), "answer": ans, "detail": r["detail"]})
            case_scores.setdefault(case["id"], []).append(r["score"])
    n = len(rows)
    overall = sum(r["score"] for r in rows) / n if n else 0.0
    by_cat = {}
    for cat in sorted({r["category"] for r in rows}):
        sub = [r["score"] for r in rows if r["category"] == cat]
        by_cat[cat] = {"n": len(sub), "score": round(sum(sub) / len(sub), 2)}
    case_means = {cid: sum(v) / len(v) for cid, v in case_scores.items()}
    result = {"dataset": dataset["dataset_name"], "n_queries": n, "missing_predictions": missing,
              "overall_score": round(overall, 2),
              "case_cluster_bootstrap_ci95": cluster_bootstrap_ci(case_scores),
              "case_mean_min": round(min(case_means.values()), 2) if case_means else 0.0,
              "case_mean_max": round(max(case_means.values()), 2) if case_means else 0.0,
              "by_category": by_cat, "rows": rows}
    if args.out:
        Path(args.out).write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps({k: v for k, v in result.items() if k != "rows"}, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()