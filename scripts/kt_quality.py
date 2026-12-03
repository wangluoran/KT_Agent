"""KT 校准与题目残差报告。

用途：
- 学生层面：Brier / 校准；
- 题目层面：预测残差大的题，提示难度标注或题干可能有问题。
只读，不写学生状态。
"""
from __future__ import annotations

import json
import sys
from collections import defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from kt.agents import Agent  # noqa: E402


def main() -> None:
    agent = Agent.build()
    pred = agent.predictor
    students = sorted(p.name for p in (ROOT / "data" / "students").iterdir() if p.is_dir())
    per_item = defaultdict(list)
    briers = []
    rows = []
    for sid in students:
        try:
            mem = agent._mem(sid)
            hist = list(mem.interactions)
        except Exception:  # noqa: BLE001
            continue
        if len(hist) < 2:
            continue
        for i, rec in enumerate(hist):
            item = rec.get("item")
            if item is None:
                continue
            prefix = [h for h in hist[:i] if h.get("item") is not None]
            try:
                out = pred.predict_with_history(prefix, int(item))
                p = float(out.get("prob_correct"))
            except Exception:  # noqa: BLE001
                continue
            y = float(rec.get("label") or 0)
            per_item[str(item)].append((p, y))
            briers.append((p - y) ** 2)
        rows.append((sid, len(hist)))

    out_dir = ROOT / "reports" / "kt"
    out_dir.mkdir(parents=True, exist_ok=True)
    lines = [
        "# KT 校准与题目残差", "",
        f"- 参与学生：{len(rows)}",
        f"- 预测次数：{len(briers)}",
        f"- Brier：{sum(briers) / len(briers):.4f}" if briers else "- Brier：样本不足",
        "", "## 学生样本", "",
        "| 学生 | 交互数 |", "|---|---|",
    ]
    for sid, n in rows:
        lines.append(f"| {sid} | {n} |")
    lines += ["", "## 题目残差（n≥2）", "", "| item | n | 平均预测 | 实际正确率 | 平均绝对残差 |", "|---|---|---|---|---|"]
    flags = []
    for item, vals in per_item.items():
        if len(vals) < 2:
            continue
        mean_p = sum(p for p, _ in vals) / len(vals)
        mean_y = sum(y for _, y in vals) / len(vals)
        mae = sum(abs(p - y) for p, y in vals) / len(vals)
        if len(vals) >= 2:
            lines.append(f"| {item} | {len(vals)} | {mean_p:.3f} | {mean_y:.3f} | {mae:.3f} |")
        if len(vals) >= 3 and mae >= 0.35:
            flags.append((item, len(vals), mae))
    if flags:
        lines += ["", "## 需检查题目", ""] + [f"- item {i}: n={n}, MAE={m:.3f}" for i, n, m in flags]
    (out_dir / "quality.md").write_text("\n".join(lines) + "\n", "utf-8")
    print(f"students={len(rows)} preds={len(briers)} brier={sum(briers)/len(briers) if briers else 'n/a'}")
    print("report:", out_dir / "quality.md")


if __name__ == "__main__":
    main()
