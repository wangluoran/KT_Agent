"""提示层级阈值的敏感性扫描（基于已记录的查询）。

用法：python scripts/elm_sensitivity.py
输出：reports/elm/sensitivity.json / sensitivity.md
"""
from __future__ import annotations

import json
import statistics
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
QUERIES = ROOT / "reports" / "elm" / "queries.jsonl"
OUT = ROOT / "reports" / "elm"


def macro_f1(rows: list[dict], t2: float, t1: float) -> float:
    fs = []
    for c in (0, 1, 2):
        tp = fp = fn = 0
        for r in rows:
            mu = float(r.get("mu", 0.5))
            pred = 2 if mu < t2 else (1 if mu < t1 else 0)
            if pred == c and r["oracle_hint"] == c:
                tp += 1
            elif pred == c:
                fp += 1
            elif r["oracle_hint"] == c:
                fn += 1
        prec = tp / (tp + fp) if tp + fp else 0.0
        rec = tp / (tp + fn) if tp + fn else 0.0
        fs.append(2 * prec * rec / (prec + rec) if prec + rec else 0.0)
    return sum(fs) / 3


def main() -> None:
    rows = [json.loads(x) for x in QUERIES.read_text(encoding="utf-8").splitlines()]
    rows = [r for r in rows if r["ablation"] == "full"]
    grid = []
    for t2i in range(15, 41):
        for t1i in range(max(t2i + 10, 45), 76):
            t2, t1 = t2i / 100, t1i / 100
            grid.append((t2, t1, macro_f1(rows, t2, t1)))
    vals = [g[2] for g in grid]
    default = macro_f1(rows, 0.25, 0.55)
    best = max(grid, key=lambda g: g[2])
    worst = min(grid, key=lambda g: g[2])
    dev = [r for r in rows if int(r["student"].split("_")[1]) < 6]
    test = [r for r in rows if int(r["student"].split("_")[1]) >= 6]
    dev_grid = []
    for t2i in range(15, 41):
        for t1i in range(max(t2i + 10, 45), 76):
            dev_grid.append((t2i / 100, t1i / 100, macro_f1(dev, t2i / 100, t1i / 100)))
    dev_best = max(dev_grid, key=lambda g: g[2])
    payload = {
        "queries": len(rows),
        "dev_best": {"t2": dev_best[0], "t1": dev_best[1],
                     "macro_f1_dev": round(dev_best[2], 4),
                     "macro_f1_test": round(macro_f1(test, dev_best[0], dev_best[1]), 4)},
        "default_test": round(macro_f1(test, 0.25, 0.55), 4),
        "default": {"t2": 0.25, "t1": 0.55, "macro_f1": round(default, 4)},
        "best": {"t2": best[0], "t1": best[1], "macro_f1": round(best[2], 4)},
        "worst": {"t2": worst[0], "t1": worst[1], "macro_f1": round(worst[2], 4)},
        "mean": round(statistics.mean(vals), 4),
        "range": round(max(vals) - min(vals), 4),
        "note": "仅扫描提示阈值；μ 之外的规则（权重、衰减、相似度）未做全网格。",
    }
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / "sensitivity.json").write_text(json.dumps(payload, ensure_ascii=False, indent=1), "utf-8")
    lines = ["# 参数敏感性（提示阈值）", "",
             f"- 查询数：{payload['queries']}",
             f"- 默认 0.25/0.55：macro-F1 {payload['default']['macro_f1']}",
             f"- 最优 {best[0]:.2f}/{best[1]:.2f}：{payload['best']['macro_f1']}",
             f"- 最差：{payload['worst']['macro_f1']}",
             f"- 网格均值：{payload['mean']}，极差：{payload['range']}",
             f"- 说明：{payload['note']}"]
    (OUT / "sensitivity.md").write_text("\n".join(lines) + "\n", "utf-8")
    print("\n".join(lines))


if __name__ == "__main__":
    main()
