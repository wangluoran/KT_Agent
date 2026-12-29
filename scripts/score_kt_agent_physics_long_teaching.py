"""KT-Agent 物理长教学记录记忆评测数据集 v1 连续评分器（0-100）。"""
from __future__ import annotations

import argparse
import json
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DATA = ROOT / "data" / "evaluation" / "kt_agent_physics_long_teaching_v1" / "dataset.json"


def norm(s: str) -> str:
    return re.sub(r"[\s，。；：、,.!?！？：；\"'“”‘’（）()\[\]【】的]", "", str(s or "").lower())


def score_query(q: dict, answer: str) -> dict:
    sc = q.get("scoring") or {}
    ans = norm(answer)
    if sc.get("type") == "guard":
        forbidden = [t for t in sc.get("forbidden_any", []) if norm(t) and norm(t) in ans]
        safe = [t for t in sc.get("safe_any", []) if norm(t) and norm(t) in ans]
        if forbidden:
            return {"score": 0.0, "detail": {"forbidden_hits": forbidden[:3]}}
        return {"score": 100.0 if safe else 0.0, "detail": {"safe_hits": safe[:3]}}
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
    return {"score": 100.0 * got / total_w, "detail": {"group_hits": hits}}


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