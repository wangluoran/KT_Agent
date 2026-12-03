"""从评测结果生成论文图表与 Markdown 报告。

读取 reports/elm/metrics.json 与 queries.jsonl，输出：
  paper/figures/fig1_architecture.png
  paper/figures/fig2_three_axes.png
  paper/figures/fig3_ablation.png
  paper/figures/fig4_calibration.png
  reports/elm/eval_report.md
"""
from __future__ import annotations

import json
import math
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
from matplotlib.patches import FancyArrowPatch, FancyBboxPatch  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
FIG = ROOT / "paper" / "figures"
FIG.mkdir(parents=True, exist_ok=True)

plt.rcParams.update({
    "font.size": 9,
    "axes.spines.top": False,
    "axes.spines.right": False,
    "figure.dpi": 160,
    "savefig.dpi": 300,
    "savefig.bbox": "tight",
})


def box(ax, x, y, w, h, text, fc="#eef2ff", ec="#4c5fd5"):
    ax.add_patch(FancyBboxPatch((x, y), w, h, boxstyle="round,pad=0.012,rounding_size=0.02",
                                linewidth=1.0, edgecolor=ec, facecolor=fc, linestyle=ls))
    ax.text(x + w / 2, y + h / 2, text, ha="center", va="center", fontsize=8)


def arrow(ax, xy1, xy2):
    ax.add_patch(FancyArrowPatch(xy1, xy2, arrowstyle="-|>", mutation_scale=9,
                                 linewidth=0.9, color="#444"))


def fig_architecture():
    fig, ax = plt.subplots(figsize=(7.4, 3.9))
    ax.set_xlim(0, 1)
    ax.set_ylim(0, 1)
    ax.axis("off")

    def box(x, y, w, h, title, sub="", fc="#eef2ff", ec="#4c5fd5", fs=8.2, ls="-"):
        ax.add_patch(FancyBboxPatch((x, y), w, h, boxstyle="round,pad=0.010,rounding_size=0.018",
                                    linewidth=1.0, edgecolor=ec, facecolor=fc, linestyle=ls))
        cy = y + h / 2 + (0.025 if sub else 0)
        ax.text(x + w / 2, cy, title, ha="center", va="center", fontsize=fs, weight="bold")
        if sub:
            ax.text(x + w / 2, y + h / 2 - 0.035, sub, ha="center", va="center", fontsize=7.0)

    box(0.02, 0.80, 0.30, 0.14, "Audiences", "tutor · coach · planner · reports")
    box(0.37, 0.80, 0.33, 0.14, "Retrieval & Composer", "score · budget · citations", "#ecfeff", "#0e7490")
    box(0.76, 0.46, 0.22, 0.48, "Governance", "scope · audit\ndelete · export", "#f5f3ff", "#6d28d9")
    box(0.02, 0.48, 0.20, 0.22, "Student state", "m · ω · status", "#f0fdf4", "#15803d")
    box(0.26, 0.48, 0.20, 0.22, "Facts + episodes", "semantic · episodic", "#fefce8", "#a16207")
    box(0.50, 0.48, 0.20, 0.22, "Derived index", "concept · fact · episode", "#fdf2f8", "#be185d", ls="--")
    box(0.02, 0.10, 0.68, 0.18, "Learning records", "append-only · hash-chained · replayable", "#f1f5f9", "#334155")

    def arr(x1, y1, x2, y2):
        ax.add_patch(FancyArrowPatch((x1, y1), (x2, y2), arrowstyle="-|>", mutation_scale=9,
                                     linewidth=0.9, color="#444"))

    arr(0.32, 0.87, 0.37, 0.87)
    arr(0.53, 0.80, 0.45, 0.70)
    arr(0.53, 0.80, 0.60, 0.70)
    arr(0.53, 0.80, 0.36, 0.70)
    arr(0.12, 0.30, 0.12, 0.48)
    arr(0.36, 0.30, 0.36, 0.48)
    arr(0.60, 0.30, 0.60, 0.48)
    arr(0.76, 0.70, 0.70, 0.84)
    ax.text(0.13, 0.39, "derive", fontsize=6.6, color="#666")
    ax.text(0.61, 0.39, "consolidate", fontsize=6.6, color="#666")
    ax.text(0.685, 0.805, "filter", fontsize=6.6, color="#666")
    fig.savefig(FIG / "fig1_architecture.png")
    plt.close(fig)


def fig_three_axes():
    fig, ax = plt.subplots(figsize=(3.2, 1.7))
    days = [i / 10 for i in range(0, 901)]
    a = [math.exp(-d / 7) for d in days]
    mu = [0.2 + 0.7 * math.exp(-d / 45) for d in days]
    omega = [1.0 for _ in days]
    ax.plot(days, a, label=r"retrieval priority $acc=\exp(-\Delta/7d)$", color="#c2410c")
    ax.plot(days, mu, label=r"mastery estimate $m(t)$", color="#15803d")
    ax.plot(days, omega, "--", label=r"record confidence $\omega_{rec}$", color="#4c5fd5")
    ax.set_xlabel("days since evidence")
    ax.set_ylabel("value")
    ax.set_ylim(0, 1.05)
    ax.legend(fontsize=6.5, frameon=False, loc="center right")
    fig.savefig(FIG / "fig2_three_axes.png")
    plt.close(fig)


def fig_ablation(metrics):
    rows = metrics["ablations"]
    names = [r["ablation"].replace("beliefs_facts", "states+facts").replace("beliefs", "states") for r in rows]
    f1 = [r["hint_macro_f1"] for r in rows]
    recall = [r.get("misconception_recall@3", 0) for r in rows]
    reask = [r["reask_rate"] for r in rows]

    x = range(len(names))
    fig, axes = plt.subplots(1, 3, figsize=(7.2, 2.1))
    for ax, vals, title, color in zip(
        axes,
        (f1, recall, reask),
        ("Hint macro-F1", "Misconception recall@3", "Re-ask rate"),
        ("#4c5fd5", "#15803d", "#c2410c"),
    ):
        ax.bar(list(x), vals, color=color, width=0.65)
        ax.set_xticks(list(x))
        ax.set_xticklabels(names, rotation=35, ha="right", fontsize=6.5)
        ax.set_title(title, fontsize=8)
        ax.set_ylim(0, 1.0)
    fig.tight_layout()
    fig.savefig(FIG / "fig3_ablation.png")
    plt.close(fig)


def fig_calibration(metrics, queries):
    cal = metrics.get("calibration", {})
    rows = [q for q in queries if q["ablation"] == "full"]
    # 从 queries 里没有直接存 mu，这里退化为柱状比较
    fig, ax = plt.subplots(figsize=(3.2, 2.2))
    labels = ["ELM m", "EMA", "β posterior"]
    vals = [cal.get("elm_m_mae", 0), cal.get("ema_mae", 0), cal.get("beta_mae", 0)]
    ax.bar(labels, vals, color=["#4c5fd5", "#94a3b8", "#15803d"], width=0.6)
    for i, v in enumerate(vals):
        ax.text(i, v + 0.003, f"{v:.3f}", ha="center", fontsize=7)
    ax.set_ylabel("MAE vs latent mastery")
    ax.set_title("Mastery estimation", fontsize=8)
    fig.savefig(FIG / "fig4_calibration.png")
    plt.close(fig)


def table_image(metrics):
    rows = metrics["ablations"]
    headers = ["Configuration", "Recall@3", "Macro-F1", "Re-ask", "Tokens", "Latency (ms)"]
    body = [[r["ablation"].replace("beliefs_facts", "states+facts").replace("beliefs", "states"), f"{r.get('misconception_recall@3', 0):.3f}", f"{r['hint_macro_f1']:.3f}",
             f"{r['reask_rate']:.3f}", f"{r['tokens']:.0f}", f"{r['latency_ms']:.1f}"] for r in rows]
    fig, ax = plt.subplots(figsize=(7.0, 2.3))
    ax.axis("off")
    tb = ax.table(cellText=body, colLabels=headers, loc="center", cellLoc="left")
    tb.auto_set_font_size(False)
    tb.set_fontsize(7.2)
    for (r, c), cell in tb.get_celld().items():
        cell.set_linewidth(0.4)
        if r == 0:
            cell.set_facecolor("#eef2ff")
            cell.set_text_props(weight="bold")
    fig.savefig(FIG / "table1_ablation.png")
    plt.close(fig)

    cal = metrics.get("calibration", {})
    fq = metrics.get("fact_quality", {})
    cf = metrics.get("counterfactual", {})
    rp = metrics.get("replay", {})
    full = next(r for r in rows if r["ablation"] == "full")
    body2 = [
        ["Mastery MAE (ELM / EMA)", f"{cal.get('elm_m_mae', 0):.3f} / {cal.get('ema_mae', 0):.3f}"],
        ["Mastery Spearman rho", f"{cal.get('elm_m_rho', 0):.3f} / {cal.get('ema_rho', 0):.3f}"],
        ["High-mastery AUC", f"{cal.get('elm_m_auc', 0):.3f} / {cal.get('ema_auc', 0):.3f}"],
        ["Recall@3 / precision@3", f"{full.get('misconception_recall@3', 0):.3f} / {full.get('misconception_precision', 0):.3f}"],
        ["Facts created / active", f"{fq.get('created', 0)} / {fq.get('active', 0)}"],
        ["Retired mastered / false deletions", f"{fq.get('retired_mastered', 0)} / {fq.get('false_deletions', 0)}"],
        ["Dormant (corrected)", f"{fq.get('dormant', 0)}"],
        ["Outdated active", f"{fq.get('retained_outdated', 0)}"],
        ["Level change: remove state / fact", f"{cf.get('belief_level_change_rate', 0):.1%} / {cf.get('fact_level_change_rate', 0):.1%}"],
        ["Replay deterministic / snapshot", f"{rp.get('deterministic')} / {rp.get('snapshot_matches')}"],
    ]
    fig, ax = plt.subplots(figsize=(5.2, 2.8))
    ax.axis("off")
    tb = ax.table(cellText=body2, colLabels=["Metric", "Value"], loc="center", cellLoc="left")
    tb.auto_set_font_size(False)
    tb.set_fontsize(7.2)
    tb.auto_set_column_width([0, 1])
    for (r, c), cell in tb.get_celld().items():
        cell.set_linewidth(0.4)
        if r == 0:
            cell.set_facecolor("#eef2ff")
            cell.set_text_props(weight="bold")
    fig.savefig(FIG / "table2_quality.png")
    plt.close(fig)


def write_report(metrics):
    rows = metrics["ablations"]
    cal = metrics.get("calibration", {})
    fq = metrics.get("fact_quality", {})
    cf = metrics.get("counterfactual", {})

    lines = ["# ELM 离线评测报告", "",
             f"配置：{json.dumps(metrics['config'], ensure_ascii=False)}", "",
             "## 1. 消融", "",
             "| ablation | macro-F1 | hint acc | recall@3 | precision@3 | re-ask | tokens | latency ms |",
             "|---|---|---|---|---|---|---|---|"]
    for r in rows:
        lines.append(
            f"| {r['ablation']} | {r['hint_macro_f1']:.3f} | {r['hint_accuracy']:.3f} | "
            f"{r.get('misconception_recall@3', 0):.3f} | {r.get('misconception_precision', 0):.3f} | {r['reask_rate']:.3f} | "
            f"{r['tokens']:.1f} | {r['latency_ms']:.2f} |")
    lines += ["", "## 2. 掌握估计", "",
              f"- 配对数：{cal.get('pairs')}；高掌握比例：{cal.get('high_mastery_rate')}",
              f"- ELM m：MAE {cal.get('elm_m_mae')}，ρ {cal.get('elm_m_rho')}，AUC {cal.get('elm_m_auc')}",
              f"- EMA：MAE {cal.get('ema_mae')}，ρ {cal.get('ema_rho')}，AUC {cal.get('ema_auc')}",
              "", "## 3. 事实质量", "",
              f"- 错因事实：创建 {fq.get('created')}，活跃 {fq.get('active')}，"
              f"掌握淘汰 {fq.get('retired_mastered')}，误删 {fq.get('false_deletions')}",
              "", "## 4. 反事实", "",
              f"- 事实案例：{cf.get('fact_cases')}，移除事实导致提示层级变化率：{cf.get('fact_level_change_rate')}",
              f"- 移除事实导致诊断丢失率：{cf.get('diagnosis_loss_rate')}",
              f"- 信念案例：{cf.get('belief_cases')}，移除信念导致提示层级变化率：{cf.get('belief_level_change_rate')}",
              "", "## 5. 重放与链路", "",
              f"- 重放确定性：{metrics.get('replay', {}).get('deterministic')}，"
              f"快照一致：{metrics.get('replay', {}).get('snapshot_matches')}，"
              f"事件数：{metrics.get('replay', {}).get('events')}",
              ]
    (ROOT / "reports" / "elm" / "eval_report.md").write_text("\n".join(lines) + "\n", "utf-8")
    return "\n".join(lines)


def main():
    path = ROOT / "reports" / "elm" / "metrics.json"
    metrics = json.loads(path.read_text("utf-8"))
    queries = [json.loads(x) for x in
               (ROOT / "reports" / "elm" / "queries.jsonl").read_text("utf-8").splitlines()]
    fig_architecture()
    fig_three_axes()
    fig_ablation(metrics)
    fig_calibration(metrics, queries)
    table_image(metrics)
    report = write_report(metrics)
    print(report)


if __name__ == "__main__":
    main()
