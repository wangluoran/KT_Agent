"""KT 选题策略模拟：比较随机 / 0.7 带 / 偏难策略的预测分布。

注意：这是“选题分布”模拟，不是学习增益或因果效果。
"""
from __future__ import annotations

import random
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from kt.agents import Agent  # noqa: E402


def main() -> None:
    agent = Agent.build()
    pred = agent.predictor
    bank = agent.bank.list()
    random.seed(42)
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
        seen = {h.get("item") for h in hist if h.get("item") is not None}
        cands = [q for q in bank if pred.bank_index_for(q["id"]) is not None
                 and pred.bank_index_for(q["id"]) not in seen]
        random.shuffle(cands)
        ps = []
        for q in cands[:30]:
            try:
                ps.append(float(pred.predict_with_history(
                    [h for h in hist if h.get("item") is not None],
                    pred.bank_index_for(q["id"]))["prob_correct"]))
            except Exception:  # noqa: BLE001
                pass
        if not ps:
            continue
        def pick(target):
            return min(ps, key=lambda p: abs(p - target))
        for name, p in [("random", ps[0]), ("band_0.7", pick(0.7)), ("hard_0.45", pick(0.45))]:
            rows.append((sid, name, round(p, 3), 0.6 <= p <= 0.8))
    lines = ["# KT 选题策略模拟", "",
             "> 仅比较选题后的预测分布，不代表学习增益。", "",
             "| 学生 | 策略 | 选中 p | 在 0.6–0.8 |", "|---|---|---|---|"]
    for r in rows:
        lines.append("| " + " | ".join(str(x) for x in r) + " |")
    out = ROOT / "reports" / "kt"
    out.mkdir(parents=True, exist_ok=True)
    (out / "policy_sim.md").write_text("\n".join(lines) + "\n", "utf-8")
    print(f"rows={len(rows)} report={out / 'policy_sim.md'}")


if __name__ == "__main__":
    main()
