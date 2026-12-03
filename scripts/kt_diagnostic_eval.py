"""诊断题评估：KT 诊断 5 题 vs 随机 5 题（合成学生）。

指标：覆盖学生概念数、掌握估计 MAE、选中题平均潜在正确率。
只评估“诊断选题”，不宣称学习增益。
"""
from __future__ import annotations

import importlib.util
import random
import statistics
import sys
import shutil
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from kt.agents import Agent  # noqa: E402
from kt.elm.service import ELMService  # noqa: E402
from kt.roles import diagnostic  # noqa: E402

spec = importlib.util.spec_from_file_location("elm_sim_mod", ROOT / "scripts" / "elm_sim.py")
sim = importlib.util.module_from_spec(spec)
spec.loader.exec_module(sim)


def run_policy(student, items, rng, root: Path) -> dict:
    svc = ELMService(root=root, enabled=True)
    p_sum = 0.0
    for i, q in enumerate(items):
        c = (q.get("concepts") or ["?"])[0]
        diff = float(q.get("difficulty") or 0.5)
        p = min(0.97, max(0.03, student.m.get(c, 0.3) + (0.5 - diff) * 0.5))
        p_sum += p
        correct = rng.random() < p
        opts = q.get("options") or []
        ci = sim.answer_index(q)
        if not opts:
            letter = "A"
        elif correct:
            letter = "ABCDEFGH"[ci]
        else:
            letter = "ABCDEFGH"[(ci + 1) % len(opts)]
        svc.write(student.sid, "answer",
                  {"concepts": [c], "correct": correct, "item": q["id"],
                   "response": letter, "family": c, "hints_used": 0},
                  session="diag", source={"app": "diag"}, ts=1000 + i)
    beliefs = svc.beliefs(student.sid, "concept")
    covered = 0
    errs = []
    for c in student.concepts:
        b = next((x for x in beliefs.values() if x.get("subject") == c), None)
        if b and b.get("attempts"):
            covered += 1
            errs.append(abs(float(b.get("mu") or 0.2) - float(student.m.get(c, 0.3))))
        else:
            errs.append(abs(0.2 - float(student.m.get(c, 0.3))))
    return {"coverage": covered, "mae": round(statistics.mean(errs), 4) if errs else 0,
            "mean_p": round(p_sum / max(1, len(items)), 3)}


def main() -> None:
    agent = Agent.build()
    bank = agent.bank.list()
    by_concept = sim.load_bank()
    concepts = sim.pick_concepts(by_concept, 12)
    diag = diagnostic(agent, "diag_eval", bank, size=5).get("items") or []
    if not diag:
        print("no diagnostic items"); return
    diag_items = [next(q for q in bank if q["id"] == x["problem_id"]) for x in diag]
    rows = []
    rng = random.Random(7)
    base = ROOT / "tmp_kt_diag"
    if base.exists():
        shutil.rmtree(base, ignore_errors=True)
    base.mkdir(parents=True, exist_ok=True)
    if True:
        for si in range(12):
            st = sim.SimStudent(si, concepts, by_concept)
            d = run_policy(st, diag_items, random.Random(100 + si), base / f"d{si}")
            randoms = []
            for k in range(20):
                picked = rng.sample(bank, 5)
                randoms.append(run_policy(st, picked, random.Random(200 + si * 20 + k), base / f"r{si}_{k}"))
            avg = {key: round(statistics.mean(x[key] for x in randoms), 4)
                   for key in ("coverage", "mae", "mean_p")}
            rows.append((st.sid, d["coverage"], d["mae"], d["mean_p"],
                         avg["coverage"], avg["mae"], avg["mean_p"]))
    out = ROOT / "reports" / "kt"
    out.mkdir(parents=True, exist_ok=True)
    lines = ["# KT 诊断题评估（合成学生）", "",
             "> 只评估诊断选题的概念覆盖与掌握估计误差，不代表真实学习增益。", "",
             f"- 诊断题：{len(diag_items)}；学生数：{len(rows)}",
             "", "| 学生 | 诊断覆盖 | 诊断 MAE | 诊断平均 p | 随机覆盖 | 随机 MAE | 随机平均 p |",
             "|---|---|---|---|---|---|---|"]
    for r in rows:
        lines.append("| " + " | ".join(str(x) for x in r) + " |")
    def avg(i): return round(statistics.mean(r[i] for r in rows), 3)
    lines += ["", "## 汇总", "",
              f"- 诊断平均覆盖：{avg(1)}；随机：{avg(4)}",
              f"- 诊断平均 MAE：{avg(2)}；随机：{avg(5)}",
              f"- 诊断平均潜在正确率：{avg(3)}；随机：{avg(6)}"]
    (out / "diagnostic_eval.md").write_text("\n".join(lines) + "\n", "utf-8")
    shutil.rmtree(base, ignore_errors=True)
    print("\n".join(lines[-4:]))
    print("report:", out / "diagnostic_eval.md")


if __name__ == "__main__":
    main()
