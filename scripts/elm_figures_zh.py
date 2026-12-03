"""生成中文论文的图表（论文/图/表），输出到 paper/figures/zh/。"""
from __future__ import annotations

import json
import math
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
from matplotlib import font_manager  # noqa: E402
from matplotlib.patches import FancyArrowPatch, FancyBboxPatch  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "paper" / "figures" / "zh"
OUT.mkdir(parents=True, exist_ok=True)

FONT_PATH = Path(r"C:\Windows\Fonts\msyh.ttc")
if FONT_PATH.exists():
    font_manager.fontManager.addfont(str(FONT_PATH))
    plt.rcParams["font.family"] = font_manager.FontProperties(fname=str(FONT_PATH)).get_name()
plt.rcParams["axes.unicode_minus"] = False
plt.rcParams.update({"font.size": 9, "figure.dpi": 160, "savefig.dpi": 300,
                     "savefig.bbox": "tight", "axes.spines.top": False,
                     "axes.spines.right": False})

ZHS = {
    "none": "无记忆", "flat": "情节平铺", "beliefs": "仅信念",
    "beliefs_facts": "信念+事实", "no_graph": "无图谱",
    "no_decay": "无衰减", "full": "完整",
}


def box(ax, x, y, w, h, title, sub="", fc="#eef2ff", ec="#4c5fd5", ls="-"):
    ax.add_patch(FancyBboxPatch((x, y), w, h, boxstyle="round,pad=0.010,rounding_size=0.018",
                                linewidth=1.0, edgecolor=ec, facecolor=fc, linestyle=ls))
    cy = y + h / 2 + (0.028 if sub else 0)
    ax.text(x + w / 2, cy, title, ha="center", va="center", fontsize=8.4, weight="bold")
    if sub:
        ax.text(x + w / 2, y + h / 2 - 0.045, sub, ha="center", va="center", fontsize=7.0)


def arrow(ax, x1, y1, x2, y2):
    ax.add_patch(FancyArrowPatch((x1, y1), (x2, y2), arrowstyle="-|>", mutation_scale=9,
                                 linewidth=0.9, color="#444"))


def fig1():
    fig, ax = plt.subplots(figsize=(7.4, 3.9))
    ax.set_xlim(0, 1)
    ax.set_ylim(0, 1)
    ax.axis("off")
    box(ax, 0.02, 0.80, 0.30, 0.14, "使用方", "辅导 · 教练 · 备课 · 报告")
    box(ax, 0.37, 0.80, 0.33, 0.14, "检索与组装", "打分 · 预算 · 引用", "#ecfeff", "#0e7490")
    box(ax, 0.76, 0.46, 0.22, 0.48, "权限与审计", "作用域 · 审计\n删除 · 导出", "#f5f3ff", "#6d28d9")
    box(ax, 0.02, 0.48, 0.20, 0.22, "学生状态", "m · ω · 状态", "#f0fdf4", "#15803d")
    box(ax, 0.26, 0.48, 0.20, 0.22, "事实+会话", "事实 · 摘要", "#fefce8", "#a16207")
    box(ax, 0.50, 0.48, 0.20, 0.22, "派生索引", "概念 · 事实 · 会话", "#fdf2f8", "#be185d", ls="--")
    box(ax, 0.02, 0.10, 0.68, 0.18, "学习记录", "只追加 · 哈希链 · 可重放", "#f1f5f9", "#334155")
    arrow(ax, 0.32, 0.87, 0.37, 0.87)
    for x in (0.45, 0.53, 0.60):
        arrow(ax, 0.53, 0.80, x, 0.70)
    for x in (0.12, 0.36, 0.60):
        arrow(ax, x, 0.30, x, 0.48)
    arrow(ax, 0.76, 0.70, 0.70, 0.84)
    ax.text(0.13, 0.39, "派生", fontsize=6.6, color="#666")
    ax.text(0.61, 0.39, "整理", fontsize=6.6, color="#666")
    ax.text(0.705, 0.745, "过滤", fontsize=6.6, color="#666")
    fig.savefig(OUT / "fig1_architecture.png")
    plt.close(fig)


def fig_three_axes():
    fig, ax = plt.subplots(figsize=(3.2, 1.7))
    days = [i / 10 for i in range(0, 901)]
    ax.plot(days, [math.exp(-d / 7) for d in days], label="取用优先级 acc", color="#c2410c")
    ax.plot(days, [0.2 + 0.7 * math.exp(-d / 45) for d in days], label="掌握估计 m", color="#15803d")
    ax.plot(days, [1.0 for _ in days], "--", label="记录可信度 ω", color="#4c5fd5")
    ax.set_xlabel("距证据的天数")
    ax.set_ylabel("取值")
    ax.set_ylim(0, 1.05)
    ax.legend(fontsize=6.8, frameon=False, loc="center right")
    fig.savefig(OUT / "fig2_three_axes.png")
    plt.close(fig)


def fig_ablation(metrics):
    rows = metrics["ablations"]
    names = [ZHS.get(r["ablation"], r["ablation"]) for r in rows]
    f1 = [r["hint_macro_f1"] for r in rows]
    recall = [r.get("misconception_recall@3", 0) for r in rows]
    reask = [r["reask_rate"] for r in rows]
    x = range(len(names))
    fig, axes = plt.subplots(1, 3, figsize=(7.4, 2.2))
    for ax, vals, title, color in zip(
        axes, (f1, recall, reask),
        ("提示层级宏 F1", "错因召回@3", "澄清请求率"),
        ("#4c5fd5", "#15803d", "#c2410c"),
    ):
        ax.bar(list(x), vals, color=color, width=0.65)
        ax.set_xticks(list(x))
        ax.set_xticklabels(names, rotation=35, ha="right", fontsize=6.6)
        ax.set_title(title, fontsize=8.5)
        ax.set_ylim(0, 1.0)
    fig.tight_layout()
    fig.savefig(OUT / "fig3_ablation.png")
    plt.close(fig)


def fig_calibration(metrics):
    cal = metrics.get("calibration", {})
    fig, ax = plt.subplots(figsize=(3.2, 2.2))
    labels = ["ELM m", "EMA", "β 后验"]
    vals = [cal.get("elm_m_mae", 0), cal.get("ema_mae", 0), cal.get("beta_mae", 0)]
    ax.bar(labels, vals, color=["#4c5fd5", "#94a3b8", "#15803d"], width=0.6)
    for i, v in enumerate(vals):
        ax.text(i, v + 0.003, f"{v:.3f}", ha="center", fontsize=7)
    ax.set_ylabel("相对潜在掌握度的 MAE")
    ax.set_title("掌握估计误差", fontsize=8.5)
    fig.savefig(OUT / "fig4_calibration.png")
    plt.close(fig)


def table1(metrics):
    rows = metrics["ablations"]
    headers = ["配置", "召回@3", "宏 F1", "澄清率", "Tokens", "延迟(ms)"]
    body = [[ZHS.get(r["ablation"], r["ablation"]),
             f"{r.get('misconception_recall@3', 0):.3f}", f"{r['hint_macro_f1']:.3f}",
             f"{r['reask_rate']:.3f}", f"{r['tokens']:.0f}", f"{r['latency_ms']:.1f}"] for r in rows]
    fig, ax = plt.subplots(figsize=(7.0, 2.4))
    ax.axis("off")
    tb = ax.table(cellText=body, colLabels=headers, loc="center", cellLoc="center")
    tb.auto_set_font_size(False)
    tb.set_fontsize(7.4)
    for (r, c), cell in tb.get_celld().items():
        cell.set_linewidth(0.4)
        if r == 0:
            cell.set_facecolor("#eef2ff")
            cell.set_text_props(weight="bold")
    fig.savefig(OUT / "table1_ablation.png")
    plt.close(fig)


def table2(metrics):
    rows = metrics["ablations"]
    cal = metrics.get("calibration", {})
    fq = metrics.get("fact_quality", {})
    cf = metrics.get("counterfactual", {})
    rp = metrics.get("replay", {})
    full = next(r for r in rows if r["ablation"] == "full")
    body = [
        ["掌握 MAE（ELM / EMA）", f"{cal.get('elm_m_mae', 0):.3f} / {cal.get('ema_mae', 0):.3f}"],
        ["掌握 Spearman ρ（ELM / EMA）", f"{cal.get('elm_m_rho', 0):.3f} / {cal.get('ema_rho', 0):.3f}"],
        ["高掌握 AUC（ELM / EMA）", f"{cal.get('elm_m_auc', 0):.3f} / {cal.get('ema_auc', 0):.3f}"],
        ["错因召回@3 / 精度@3", f"{full.get('misconception_recall@3', 0):.3f} / {full.get('misconception_precision', 0):.3f}"],
        ["错因事实：创建 / 活跃", f"{fq.get('created', 0)} / {fq.get('active', 0)}"],
        ["掌握淘汰 / 误删", f"{fq.get('retired_mastered', 0)} / {fq.get('false_deletions', 0)}"],
        ["休眠（已纠正）", f"{fq.get('dormant', 0)}"],
        ["过时但活跃", f"{fq.get('retained_outdated', 0)}"],
        ["移除学生状态 / 事实的层级变化", f"{cf.get('belief_level_change_rate', 0):.1%} / {cf.get('fact_level_change_rate', 0):.1%}"],
        ["重放确定 / 快照一致", ("是 / 是" if rp.get('deterministic') and rp.get('snapshot_matches') else "否 / 否")],
    ]
    fig, ax = plt.subplots(figsize=(5.4, 2.9))
    ax.axis("off")
    tb = ax.table(cellText=body, colLabels=["指标", "数值"], loc="center", cellLoc="left")
    tb.auto_set_font_size(False)
    tb.set_fontsize(7.4)
    tb.auto_set_column_width([0, 1])
    for (r, c), cell in tb.get_celld().items():
        cell.set_linewidth(0.4)
        if r == 0:
            cell.set_facecolor("#eef2ff")
            cell.set_text_props(weight="bold")
    fig.savefig(OUT / "table2_quality.png")
    plt.close(fig)


def main():
    metrics = json.loads((ROOT / "reports" / "elm" / "metrics.json").read_text("utf-8"))
    fig1()
    fig_three_axes()
    fig_ablation(metrics)
    fig_calibration(metrics)
    table1(metrics)
    table2(metrics)
    print("中文图表已生成:", OUT)


if __name__ == "__main__":
    main()
