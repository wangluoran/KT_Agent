"""KT 分层偏差审计：按学生/历史长度分层看 Brier。"""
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
    classes = {}
    cp = ROOT / "data" / "classes.json"
    if cp.exists():
        try:
            for c in json.loads(cp.read_text("utf-8")):
                for sid in c.get("students") or []:
                    classes[str(sid)] = c.get("name") or c.get("id") or "班级"
        except Exception:  # noqa: BLE001
            pass
    groups = defaultdict(lambda: [0.0, 0])
    rows = []
    for d in sorted((ROOT / "data" / "students").iterdir()):
        if not d.is_dir():
            continue
        sid = d.name
        try:
            hist = list(agent._mem(sid).interactions)
        except Exception:  # noqa: BLE001
            continue
        if len(hist) < 2:
            continue
        b = []
        for i, rec in enumerate(hist):
            item = rec.get("item")
            if item is None:
                continue
            try:
                p = float(pred.predict_with_history([h for h in hist[:i] if h.get("item") is not None],
                                                    int(item))["prob_correct"])
            except Exception:  # noqa: BLE001
                continue
            b.append((p - float(rec.get("label") or 0)) ** 2)
        if not b:
            continue
        brier = sum(b) / len(b)
        bucket = "1-3" if len(hist) < 4 else ("4-9" if len(hist) < 10 else "10+")
        key = classes.get(sid) or f"history-{bucket}"
        groups[key][0] += sum(b)
        groups[key][1] += len(b)
        rows.append((sid, len(hist), bucket, round(brier, 4)))
    overall = sum(v[0] for v in groups.values()) / max(1, sum(v[1] for v in groups.values()))
    lines = ["# KT 分层偏差审计", "",
             f"- 总体 Brier：{overall:.4f}",
             "", "## 分层", "", "| 分组 | n | Brier |", "|---|---|---|"]
    for k, (s, n) in sorted(groups.items()):
        lines.append(f"| {k} | {n} | {s / max(1, n):.4f} |")
    lines += ["", "## 学生", "", "| 学生 | 交互 | 历史桶 | Brier |", "|---|---|---|---|"]
    for r in rows:
        lines.append("| " + " | ".join(str(x) for x in r) + " |")
    flags = [(k, s / max(1, n), n) for k, (s, n) in groups.items() if n >= 10 and s / max(1, n) > overall + 0.05]
    if flags:
        lines += ["", "## 需关注", ""] + [f"- {k}: Brier={b:.3f}, n={n}" for k, b, n in flags]
    out = ROOT / "reports" / "kt"
    out.mkdir(parents=True, exist_ok=True)
    (out / "fairness.md").write_text("\n".join(lines) + "\n", "utf-8")
    print(f"overall_brier={overall:.4f} report={out / 'fairness.md'}")


if __name__ == "__main__":
    main()
