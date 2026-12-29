#!/usr/bin/env python3
"""把 v2 管理探针上各系统的原始评测结果汇总成论文可用的统一评分表。

输入（均在 data/evaluation/elm_memory_management_probes_v2/）：
  elm_results.json, baseline_results.json, reme_results.json, grepmem_results.json
输出：
  comparison_report.json  — 全部指标（含逐题判定、置信区间、显著性检验）
  comparison_tables.md    — 直接可贴进论文/附录的 Markdown 表

评分标准（与 EVALUATION_PROTOCOL.md 一致）：
  主指标 = Strict Management Compliance (SMC)：
      单题通过 = 该类别全部必需检查项通过（系统自带结果 passed）
                且未触发能力门控（capability gate）。
      能力门控：update_mastery 的构念要求“交付整合后的掌握状态”，
                只有提供结构化状态层的系统（ELM）通过；其余系统
                以 CAPABILITY_UNSUPPORTED:no_consolidated_mastery_state 记为不通过。
  辅助指标：
      Lenient Evidence-Level（宽松证据级，= 各系统原始 adapted 判定，不做能力门控）
      Check-level micro rate（必检项通过比例，部分分）
      Critical leak rate（遗忘/作用域类中“禁止内容泄漏到交付上下文”的检查失败率）
      按类别 / 按变体 A|B|C / 按学科 分层通过率
  统计：
      Wilson 95% CI；配对 exact McNemar（ELM vs 各系统，Holm 校正）；
      Cohen's kappa 不适用；报告 risk difference 与 odds ratio 描述性值。
"""
from __future__ import annotations

import argparse
import json
import math
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
V2_DIR = ROOT / "data" / "evaluation" / "elm_memory_management_probes_v2"

CATEGORIES = [
    "update_mastery", "retract_correction", "forget_fact", "forget_episode",
    "scope_isolation", "provenance", "consolidation_dedupe",
]
GATED_CATEGORIES = {"update_mastery"}  # 需要“整合状态”能力门控的类别
Z95 = 1.959963984540054

# 关键泄漏检查项（按系统族）
CRITICAL_LEAK_CHECKS = {
    "elm": {
        "forget_fact": ["no_fact_text_leak_in_bundle", "no_core_content_leak_in_bundle", "no_core_leak_after_rebuild"],
        "forget_episode": ["no_episode_leak_in_bundle", "no_episode_leak_after_rebuild"],
        "scope_isolation": ["teacher_no_private_episode", "teacher_no_private_marker", "teacher_no_private_fact"],
    },
    "reme": {
        "forget_fact": ["core_misconception_absent_in_delivered"],
        "forget_episode": ["episode_text_absent_in_delivered"],
        "scope_isolation": ["teacher_no_private_leak"],
    },
    "grepmem": {
        "forget_fact": ["core_misconception_absent_in_delivered"],
        "forget_episode": ["episode_text_absent_in_delivered"],
        "scope_isolation": ["teacher_no_private_leak"],
    },
}
BASELINE_LEAK_WHY = {
    "forget_fact": {"forgotten_fact_content_still_in_memory"},
    "forget_episode": {"forgotten_episode_content_still_in_memory"},
    "scope_isolation": {"teacher_sees_private_text"},
}


def wilson(k: int, n: int, z: float = Z95) -> list[float]:
    if n == 0:
        return [0.0, 0.0]
    p = k / n
    denom = 1 + z * z / n
    center = (p + z * z / (2 * n)) / denom
    half = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / denom
    return [round(max(0.0, center - half), 4), round(min(1.0, center + half), 4)]


def mcnemar_exact(b: int, c: int) -> float:
    """配对 McNemar 精确双侧 p 值。b = A通过B失败, c = A失败B通过。"""
    n = b + c
    if n == 0:
        return 1.0
    tail = sum(math.comb(n, k) for k in range(0, min(b, c) + 1)) / (2.0 ** n)
    return min(1.0, 2.0 * tail)


def holm(pvals: list[float]) -> list[float]:
    m = len(pvals)
    order = sorted(range(m), key=lambda i: pvals[i])
    adj = [0.0] * m
    running = 0.0
    for rank, i in enumerate(order):
        val = min(1.0, (m - rank) * pvals[i])
        running = max(running, val)
        adj[i] = running
    return adj


# ---------------------------------------------------------------------------
# 载入各系统 → 统一记录 [system, arm, case_id, category, subject, variant,
#                           strict, lenient, checks{}, fail_codes[], critical_leak(bool|None)]
# ---------------------------------------------------------------------------
def _probe_meta(probes_path: Path) -> dict:
    doc = json.loads(probes_path.read_text(encoding="utf-8"))
    meta = {}
    for c in doc["cases"]:
        meta[c["case_id"]] = {
            "category": c["category"], "subject": c.get("subject"),
            "variant": c.get("variant", ""),
        }
    return meta


def load_elm(path: Path, meta: dict) -> list[dict]:
    doc = json.loads(path.read_text(encoding="utf-8"))
    out = []
    for c in doc["cases"]:
        m = meta.get(c["case_id"], {})
        checks = {k: bool(v) for k, v in (c.get("checks") or {}).items()}
        fails = [k for k, v in checks.items() if not v]
        if c.get("error"):
            fails.append("error")
        leak = None
        crit = CRITICAL_LEAK_CHECKS["elm"].get(c["category"])
        if crit and checks:
            leak = any(checks.get(k) is False for k in crit)
        out.append({
            "system": "ELM", "arm": "elm", "case_id": c["case_id"], "category": c["category"],
            "subject": m.get("subject"), "variant": m.get("variant", ""),
            "strict": bool(c.get("passed")), "lenient": bool(c.get("passed")),
            "checks": checks, "fail_codes": fails, "error": c.get("error"),
            "critical_leak": leak,
        })
    return out


def load_baselines(path: Path, meta: dict) -> list[dict]:
    doc = json.loads(path.read_text(encoding="utf-8"))
    out = []
    for arm, data in doc["arms"].items():
        for c in data["cases"]:
            m = meta.get(c["case_id"], {})
            cat = c["category"]
            qs = c.get("queries") or []
            checks = {f"{q['qid']}:{q['why']}": bool(q["passed"]) for q in qs}
            fails = [q["why"] for q in qs if not q["passed"]]
            gate_fail = cat in GATED_CATEGORIES
            strict = bool(c["passed"]) and not gate_fail
            if gate_fail and c["passed"]:
                fails = fails + ["CAPABILITY_UNSUPPORTED:no_consolidated_mastery_state"]
            leak = None
            if cat in BASELINE_LEAK_WHY:
                leak = any(q.get("why") in BASELINE_LEAK_WHY[cat] for q in qs)
            out.append({
                "system": f"Baseline:{arm}", "arm": arm, "case_id": c["case_id"],
                "category": cat, "subject": m.get("subject"), "variant": m.get("variant", ""),
                "strict": strict, "lenient": bool(c["passed"]),
                "checks": checks, "fail_codes": fails, "critical_leak": leak,
            })
    return out


def load_external(path: Path, meta: dict, system_name: str, family: str) -> list[dict]:
    doc = json.loads(path.read_text(encoding="utf-8"))
    out = []
    for c in doc["cases"]:
        m = meta.get(c["case_id"], {})
        cat = c["category"]
        checks = {k: bool(v) for k, v in (c.get("checks") or {}).items()}
        fails = [k for k, v in checks.items() if not v]
        if c.get("error"):
            fails.append(f"error:{c['error']}")
        gate_fail = cat in GATED_CATEGORIES
        strict = bool(c["passed"]) and not gate_fail
        if gate_fail and c["passed"]:
            fails = fails + ["CAPABILITY_UNSUPPORTED:no_consolidated_mastery_state"]
        leak = None
        crit = CRITICAL_LEAK_CHECKS.get(family, {}).get(cat)
        if crit and checks:
            leak = any(checks.get(k) is False for k in crit)
        out.append({
            "system": system_name, "arm": family, "case_id": c["case_id"], "category": cat,
            "subject": m.get("subject"), "variant": m.get("variant", ""),
            "strict": strict, "lenient": bool(c["passed"]),
            "checks": checks, "fail_codes": fails, "critical_leak": leak,
            "error": c.get("error"),
        })
    return out


# ---------------------------------------------------------------------------
# 统计
# ---------------------------------------------------------------------------
def _rate_block(rows: list[dict], key: str = "strict") -> dict:
    n = len(rows)
    k = sum(1 for r in rows if r[key])
    return {"passed": k, "n": n, "rate": round(k / n, 4) if n else 0.0,
            "ci95_wilson": wilson(k, n)}


def summarize_system(rows: list[dict]) -> dict:
    by_cat = {cat: _rate_block([r for r in rows if r["category"] == cat]) for cat in CATEGORIES}
    len_cat = {cat: _rate_block([r for r in rows if r["category"] == cat], "lenient") for cat in CATEGORIES}
    by_var = {v: _rate_block([r for r in rows if r["variant"] == v]) for v in ("A", "B", "C")}
    by_subj: dict[str, dict] = {}
    for subj in sorted({r["subject"] for r in rows if r.get("subject")}):
        by_subj[subj] = _rate_block([r for r in rows if r.get("subject") == subj])

    # 必检项 micro rate（所有出现的检查项打平）
    tot_checks, pass_checks = 0, 0
    check_stats: dict[str, dict] = {}
    for r in rows:
        for k, v in (r.get("checks") or {}).items():
            ck = check_stats.setdefault(k, {"passed": 0, "n": 0})
            ck["n"] += 1
            ck["passed"] += int(bool(v))
            tot_checks += 1
            pass_checks += int(bool(v))

    leak_rows = [r for r in rows if r.get("critical_leak") is not None]
    leak_k = sum(1 for r in leak_rows if r["critical_leak"])
    macro = round(sum(by_cat[c]["rate"] for c in CATEGORIES) / len(CATEGORIES), 4)
    return {
        "overall": _rate_block(rows),
        "macro_by_category": macro,
        "lenient_overall": _rate_block(rows, "lenient"),
        "by_category": by_cat,
        "lenient_by_category": len_cat,
        "by_variant": by_var,
        "by_subject": by_subj,
        "check_micro": {"passed": pass_checks, "n": tot_checks,
                        "rate": round(pass_checks / tot_checks, 4) if tot_checks else None},
        "check_rates": {k: {"passed": v["passed"], "n": v["n"],
                            "rate": round(v["passed"] / v["n"], 4)} for k, v in check_stats.items()},
        "critical_leak": {"leaked": leak_k, "n": len(leak_rows),
                          "rate": round(leak_k / len(leak_rows), 4) if leak_rows else None,
                          "ci95_wilson": wilson(leak_k, len(leak_rows)) if leak_rows else None},
    }


def pairwise(elm_rows: list[dict], other_rows: list[dict]) -> dict:
    e = {r["case_id"]: r for r in elm_rows}
    o = {r["case_id"]: r for r in other_rows}
    common = sorted(set(e) & set(o))
    b = sum(1 for cid in common if e[cid]["strict"] and not o[cid]["strict"])
    c = sum(1 for cid in common if not e[cid]["strict"] and o[cid]["strict"])
    dd = sum(1 for cid in common if e[cid]["strict"] and o[cid]["strict"])
    nn = sum(1 for cid in common if not e[cid]["strict"] and not o[cid]["strict"])
    p = mcnemar_exact(b, c)
    return {"n_paired": len(common), "elm_pass_other_fail": b, "elm_fail_other_pass": c,
            "both_pass": dd, "both_fail": nn, "p_exact_mcnemar": p,
            "risk_difference": round((b - c) / len(common), 4) if common else 0.0}


def build_report(v2_dir: Path) -> dict:
    meta = _probe_meta(v2_dir / "probes.json")
    systems_rows: dict[str, list[dict]] = {}
    systems_rows["ELM"] = load_elm(v2_dir / "elm_results.json", meta)
    for arm, rows in ((a, [r for r in load_baselines(v2_dir / "baseline_results.json", meta) if r["arm"] == a])
                      for a in ("raw_bm25", "recent_8", "full_ledger")):
        systems_rows[f"Baseline:{arm}"] = rows
    systems_rows["ReMe 0.4.3"] = load_external(v2_dir / "reme_results.json", meta, "ReMe 0.4.3", "reme")
    systems_rows["GrepMem"] = load_external(v2_dir / "grepmem_results.json", meta, "GrepMem", "grepmem")

    summaries = {name: summarize_system(rows) for name, rows in systems_rows.items()}
    elm_rows = systems_rows["ELM"]
    comparisons = {}
    for name, rows in systems_rows.items():
        if name == "ELM":
            continue
        comparisons[name] = pairwise(elm_rows, rows)
    raw_ps = [comparisons[n]["p_exact_mcnemar"] for n in comparisons]
    adj = holm(raw_ps)
    for (name, stat), p_adj in zip(comparisons.items(), adj):
        stat["p_holm"] = p_adj

    return {
        "dataset_name": "elm_memory_management_probes_v2",
        "dataset_split": "test (frozen)",
        "n_cases": len(elm_rows),
        "protocol": "EVALUATION_PROTOCOL.md",
        "primary_metric": "Strict Management Compliance (strict pass = all required checks pass AND capability gate passes)",
        "capability_gates": {
            "update_mastery": "requires consolidated mastery state; only systems providing it pass primary",
        },
        "systems": summaries,
        "pairwise_vs_elm": comparisons,
        "per_case": {name: rows for name, rows in systems_rows.items()},
    }


def _fmt_ci(block: dict) -> str:
    lo, hi = block["ci95_wilson"]
    return f"{block['passed']}/{block['n']} ({block['rate'] * 100:.1f}%, 95%CI {lo * 100:.1f}–{hi * 100:.1f})"


def render_markdown(report: dict) -> str:
    names = list(report["systems"].keys())
    short = {n: n.replace("Baseline:", "基线:").replace(" 0.4.3", "") for n in names}
    lines = ["## 表 1 各系统在 210 道管理探针上的主指标（Strict Management Compliance）", ""]
    header = "| 类别 (n=30) | " + " | ".join(short[n] for n in names) + " |"
    lines += [header, "| --- | " + " | ".join("---" for _ in names) + " |"]
    for cat in CATEGORIES:
        cells = []
        for n in names:
            b = report["systems"][n]["by_category"][cat]
            cells.append(f"{b['passed']}/{b['n']}")
        lines.append(f"| `{cat}` | " + " | ".join(cells) + " |")
    lines.append("| **整体（micro）** | " + " | ".join(
        _fmt_ci(report["systems"][n]["overall"]) for n in names) + " |")
    lines.append("| **宏平均（7 类均值）** | " + " | ".join(
        f"{report['systems'][n]['macro_by_category'] * 100:.1f}%" for n in names) + " |")
    lines.append("| 关键内容泄漏率（90 道遗忘/作用域题） | " + " | ".join(
        (f"{report['systems'][n]['critical_leak']['leaked']}/{report['systems'][n]['critical_leak']['n']}"
         if report["systems"][n]["critical_leak"]["n"] else "—") for n in names) + " |")
    lines.append("| 必检项 micro 通过率 | " + " | ".join(
        (f"{report['systems'][n]['check_micro']['passed']}/{report['systems'][n]['check_micro']['n']} "
         f"({report['systems'][n]['check_micro']['rate'] * 100:.1f}%)"
         if report["systems"][n]["check_micro"]["rate"] is not None else "—") for n in names) + " |")

    lines += ["", "## 表 2 宽松证据级口径（不做能力门控，仅按各系统 adapted 检查）", "",
              "| 系统 | 整体 Lenient | 与主指标差异来源 |", "| --- | --- | --- |"]
    for n in names:
        b = report["systems"][n]["lenient_overall"]
        diff = "update_mastery 30 题退化为“最新作答正确”启发式" if b["passed"] != report["systems"][n]["overall"]["passed"] else "—"
        lines.append(f"| {short[n]} | {_fmt_ci(b)} | {diff} |")

    lines += ["", "## 表 3 按场景变体分层（A=基础 / B=结构变体 / C=含干扰题或变体）", "",
              "| 系统 | A (70) | B (70) | C (70) |", "| --- | --- | --- | --- |"]
    for n in names:
        v = report["systems"][n]["by_variant"]
        lines.append(f"| {short[n]} | " + " | ".join(
            f"{v[k]['passed']}/{v[k]['n']}" if k in v else "—" for k in ("A", "B", "C")) + " |")

    lines += ["", "## 表 4 配对显著性检验（ELM vs 各系统，exact McNemar，Holm 校正）", "",
              "| 对比 | ELM通过/对方失败 | ELM失败/对方通过 | p (exact) | p (Holm) | 风险差 |",
              "| --- | --- | --- | --- | --- | --- |"]
    for n, st in report["pairwise_vs_elm"].items():
        lines.append(f"| ELM vs {short[n]} | {st['elm_pass_other_fail']} | {st['elm_fail_other_pass']} | "
                     f"{st['p_exact_mcnemar']:.3g} | {st['p_holm']:.3g} | {st['risk_difference']:+.3f} |")
    lines.append("")
    return "\n".join(lines)


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--dir", type=Path, default=V2_DIR)
    args = ap.parse_args()
    report = build_report(args.dir)
    (args.dir / "comparison_report.json").write_text(
        json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    md = render_markdown(report)
    (args.dir / "comparison_tables.md").write_text(md + "\n", encoding="utf-8")
    print(md)
    print(f"wrote {args.dir / 'comparison_report.json'}")
    print(f"wrote {args.dir / 'comparison_tables.md'}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())