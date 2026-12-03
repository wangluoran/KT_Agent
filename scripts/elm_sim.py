"""ELM 离线评测：合成学生长程仿真 + 消融实验。

- 概念与题目来自真实题库（data/content/bank/questions.json），难度用题目自带 difficulty；
- 学生是可控的潜变量模型（掌握度、错因偏置、遗忘、提示反应）；
- 记忆系统只看到事件流，看不到潜变量；
- 每组消融在同一事件流上重放检索，保证可比。

运行：
  python scripts/elm_sim.py --students 12 --sessions 20
输出：
  reports/elm/metrics.json
  reports/elm/queries.jsonl
  reports/elm/eval_report.md
"""
from __future__ import annotations

import argparse
import hashlib
import json
import math
import random
import shutil
import statistics
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from kt.elm import retrieve  # noqa: E402
from kt.elm.facts import FactStore  # noqa: E402
from kt.elm.service import ELMService  # noqa: E402

TS = 1_700_000_000
DAY = 86400
GAP = 4 * DAY
LETTERS = "ABCD"

PREFERRED_CONCEPTS = [
    "长度和时间的测量", "运动的描述", "运动的快慢", "测量平均速度",
    "声音的产生与传播", "声音的特性", "温度", "熔化和凝固",
    "汽化和液化", "光的直线传播", "光的反射", "平面镜成像",
]


def h01(*parts) -> float:
    material = "|".join(str(p) for p in parts)
    return int(hashlib.sha1(material.encode("utf-8")).hexdigest()[:8], 16) / 0xFFFFFFFF


def load_bank() -> dict:
    path = ROOT / "data" / "content" / "bank" / "questions.json"
    questions = json.loads(path.read_text("utf-8"))
    by_concept: dict[str, list[dict]] = {}
    for q in questions:
        options = q.get("options") or []
        if len(options) < 3 or not q.get("answer"):
            continue
        for c in q.get("concepts") or []:
            by_concept.setdefault(c, []).append(q)
    return by_concept


def pick_concepts(by_concept: dict, n: int) -> list[str]:
    picked = [c for c in PREFERRED_CONCEPTS if len(by_concept.get(c, [])) >= 3][:n]
    if len(picked) < n:
        ranked = sorted(by_concept, key=lambda c: -len(by_concept[c]))
        for c in ranked:
            if c not in picked and len(by_concept[c]) >= 3:
                picked.append(c)
            if len(picked) >= n:
                break
    return picked[:n]


def answer_index(q: dict) -> int:
    opts = q.get("options") or []
    ans = str(q.get("answer") or "").strip()
    for i, o in enumerate(opts):
        if str(o).strip() == ans:
            return i
    return 0


class SimStudent:
    def __init__(self, idx: int, concepts: list[str], by_concept: dict):
        self.idx = idx
        self.sid = f"sim_{idx:02d}"
        start = idx % 4
        self.concepts = (concepts[start:] + concepts[:start])[:8]
        self.by_concept = by_concept
        self.m = {c: 0.15 + 0.7 * h01(idx, c, "m") for c in concepts}
        self.bias: dict[str, int | None] = {}
        self.bias_letter: dict[str, str | None] = {}
        for c in concepts:
            if h01(idx, c, "bias") < 0.5:
                q = by_concept[c][0]
                ci = answer_index(q)
                b = (ci + 1 + int(h01(idx, c, "which") * (len(q["options"]) - 1))) % len(q["options"])
                if b == ci:
                    b = (b + 1) % len(q["options"])
                self.bias[c] = b
                self.bias_letter[c] = LETTERS[b]
            else:
                self.bias[c] = None
                self.bias_letter[c] = None
        self.ema = {c: 0.0 for c in concepts}
        self.n = {c: 0 for c in concepts}
        self.wrong_letter: dict[tuple[str, str], int] = {}
        self.practiced: list[str] = []

    def apply_forgetting(self, dt: float) -> None:
        factor = math.exp(-dt / (45 * DAY))
        for c in self.concepts:
            self.m[c] = 0.3 + (self.m[c] - 0.3) * factor
            if self.m[c] > 0.82 and self.bias[c] is not None:
                self.bias[c] = None
                self.bias_letter[c] = None

    def choose_concept(self, session: int, rng: random.Random) -> str:
        unpracticed = [c for c in self.concepts if c not in self.practiced]
        if unpracticed and (session < 3 or rng.random() < 0.3):
            return unpracticed[0]
        pool = self.practiced or self.concepts
        return min(pool, key=lambda c: (self.m[c], h01(self.idx, c, session)))

    def pick_item(self, concept: str, rng: random.Random) -> dict:
        items = self.by_concept[concept]
        return items[rng.randrange(len(items))]

    def hint_level(self, m: float, rng: random.Random) -> int:
        if rng.random() < max(0.02, 0.5 - 0.4 * m):
            return 2 if rng.random() < 0.35 else 1
        return 0


def oracle_hint(m: float) -> int:
    if m < 0.35:
        return 2
    if m < 0.6:
        return 1
    return 0


def policy_hint(bundle: dict) -> int:
    mu = 0.5
    beliefs = bundle.get("beliefs") or []
    if beliefs:
        b = beliefs[0]
        mu = float(b.get("mu", 0.5))
        if b.get("status") in ("attempted", "unstable"):
            mu = min(mu, 0.45)
    # 提示层级只由掌握信念决定；事实用于"讲什么"，不用于"讲多深"
    if mu < 0.25:
        return 2
    if mu < 0.55:
        return 1
    return 0


def needs_clarification(bundle: dict) -> bool:
    return not (bundle.get("beliefs") or bundle.get("facts") or bundle.get("episodes"))


def has_gold_misconception(st: SimStudent, concept: str) -> bool:
    letter = st.bias_letter.get(concept)
    if not letter:
        return False
    return st.wrong_letter.get((concept, letter), 0) >= 2


def gold_id(st: SimStudent, concept: str) -> str:
    letter = st.bias_letter.get(concept)
    return f"option:{letter}" if letter else ""


def bundle_has_gold(bundle: dict, gid: str) -> bool:
    for f in bundle.get("facts") or []:
        if f.get("misconception_id") == gid:
            return True
        if gid.startswith("option:") and f.get("text", "").find(gid.split(":", 1)[1]) >= 0:
            return True
    return False


def simulate(students: int, sessions: int, out_dir: Path, seed: int = 7):
    rng = random.Random(seed)
    by_concept = load_bank()
    concepts = pick_concepts(by_concept, 12)
    mem_root = out_dir / "_mem"
    if mem_root.exists():
        shutil.rmtree(mem_root, ignore_errors=True)
    svc = ELMService(root=mem_root, enabled=True)

    queries: list[dict] = []
    calibr: list[dict] = []
    final_states: list[SimStudent] = []
    counterfactual = {"with_fact": 0, "with_belief": 0, "fact_level_change": 0,
                      "belief_level_change": 0, "diagnosis_loss": 0}

    for s_i in range(students):
        st = SimStudent(s_i, concepts, by_concept)
        last_ts = TS + s_i * 10_000
        for sess in range(sessions):
            if sess:
                st.apply_forgetting(GAP)
            ts = last_ts + GAP
            last_ts = ts
            concept = st.choose_concept(sess, rng)
            st.practiced.append(concept)
            m_before = st.m[concept]

            # 会话开始时检索（只看得到已巩固的过去）
            for ab in ("none", "flat", "beliefs", "beliefs_facts", "no_graph", "no_decay", "full"):
                t0 = time.perf_counter()
                b = svc.bundle(st.sid, {"concepts": [concept]}, consumer="tutor", now=ts, ablation=ab)
                ms = (time.perf_counter() - t0) * 1000
                gold = has_gold_misconception(st, concept)
                queries.append({
                    "student": st.sid, "session": sess, "concept": concept,
                    "ablation": ab, "latent_m": round(m_before, 4),
                    "has_gold": gold, "gold_id": gold_id(st, concept) if gold else "",
                    "recall_at3": 1 if (gold and bundle_has_gold(b, gold_id(st, concept))) else 0,
                    "policy_hint": policy_hint(b),
                    "oracle_hint": oracle_hint(m_before),
                    "mu": next((float(x.get("mu", 0.5)) for x in (b.get("beliefs") or [])), 0.5),
                    "has_misc_fact": any(f.get("kind") == "misconception" for f in (b.get("facts") or [])),
                    "misc_n": sum(1 for f in (b.get("facts") or []) if f.get("kind") == "misconception"),
                    "misc_hit": sum(1 for f in (b.get("facts") or [])
                                    if f.get("kind") == "misconception" and f.get("misconception_id") == gold_id(st, concept)),
                    "asked": needs_clarification(b),
                    "tokens": b.get("token_estimate", 0),
                    "candidates": b.get("candidate_count", 0),
                    "ms": round(ms, 2),
                })
                if ab == "full" and gold:
                    facts = b.get("facts") or []
                    misc = [f for f in facts if f.get("kind") == "misconception"]
                    if misc:
                        counterfactual["with_fact"] += 1
                        no_facts = {**b, "facts": [f for f in facts if f.get("kind") != "misconception"]}
                        counterfactual["fact_level_change"] += int(policy_hint(b) != policy_hint(no_facts))
                        counterfactual["diagnosis_loss"] += int(bundle_has_gold(b, gold_id(st, concept)) and
                                                               not bundle_has_gold(no_facts, gold_id(st, concept)))
                    if b.get("beliefs"):
                        counterfactual["with_belief"] += 1
                        no_belief = {**b, "beliefs": []}
                        counterfactual["belief_level_change"] += int(policy_hint(b) != policy_hint(no_belief))

            beliefs = svc.beliefs(st.sid, "concept")
            key = f"concept::{concept}"
            if key in beliefs:
                calibr.append({
                    "student": st.sid, "concept": concept, "session": sess,
                    "latent": m_before, "elm_m": beliefs[key]["mu"],
                    "omega": beliefs[key].get("omega", 0.5),
                    "beta": round((float(beliefs[key]["success"]) + 1.0) /
                                  (float(beliefs[key]["success"]) + float(beliefs[key]["failure"]) + 2.0), 4),
                    "ema": round(st.ema[concept], 4),
                })

            # 本次会话 6 次作答
            for _ in range(6):
                item = st.pick_item(concept, rng)
                level = st.hint_level(st.m[concept], rng)
                if level:
                    svc.write(st.sid, "hint", {"concepts": [concept], "level": level},
                              session=f"s{sess}", ts=ts, source={"app": "sim"})
                q_idx = answer_index(item)
                p = min(0.97, max(0.03, st.m[concept] + (0.5 - float(item.get("difficulty") or 0.5)) * 0.5 + 0.14 * level))
                correct = rng.random() < p
                if correct:
                    idx = q_idx
                elif st.bias[concept] is not None and rng.random() < 0.6:
                    idx = int(st.bias[concept])
                else:
                    idx = (q_idx + 1 + rng.randrange(len(item["options"]) - 1)) % len(item["options"])
                letter = LETTERS[idx]
                svc.write(st.sid, "answer", {
                    "concepts": [concept], "correct": correct, "item": item["id"],
                    "response": letter, "family": concept, "hints_used": level,
                    "duration_ms": 12000 + int(15000 * h01(st.idx, item["id"], sess)),
                }, session=f"s{sess}", ts=ts, source={"app": "sim", "item": item["id"]})

                st.n[concept] += 1
                alpha = max(0.15, 1.0 / (st.n[concept] + 1))
                st.ema[concept] = round(st.ema[concept] + alpha * ((1 if correct else 0) - st.ema[concept]), 4)
                if correct:
                    st.m[concept] = min(0.95, st.m[concept] + 0.03 * (1 - st.m[concept]) + 0.01)
                else:
                    st.wrong_letter[(concept, letter)] = st.wrong_letter.get((concept, letter), 0) + 1
                    st.m[concept] = min(0.95, st.m[concept] + 0.005 + 0.01 * level)
                ts += 45

            svc.write(st.sid, "session_end", {"concepts": [concept]},
                      session=f"s{sess}", ts=ts, source={"app": "sim"})
            svc.consolidate(st.sid, trigger="session_end", now=ts)
        final_states.append(st)

    # ── 汇总 ──
    metrics = {"config": {"students": students, "sessions": sessions, "concepts": concepts, "seed": seed}}
    def macro_f1(rows):
        labels = (0, 1, 2)
        f1s = []
        for c in labels:
            tp = sum(1 for q in rows if q["policy_hint"] == c and q["oracle_hint"] == c)
            fp = sum(1 for q in rows if q["policy_hint"] == c and q["oracle_hint"] != c)
            fn = sum(1 for q in rows if q["policy_hint"] != c and q["oracle_hint"] == c)
            prec = tp / (tp + fp) if tp + fp else 0.0
            rec = tp / (tp + fn) if tp + fn else 0.0
            f1s.append(2 * prec * rec / (prec + rec) if prec + rec else 0.0)
        return round(sum(f1s) / len(f1s), 4)

    ab_rows = []
    for ab in ("none", "flat", "beliefs", "beliefs_facts", "no_graph", "no_decay", "full"):
        rows = [q for q in queries if q["ablation"] == ab]
        gold_rows = [q for q in rows if q["has_gold"]]
        ab_rows.append({
            "ablation": ab,
            "queries": len(rows),
            "gold_queries": len(gold_rows),
            "misconception_recall@3": round(statistics.mean([q["recall_at3"] for q in gold_rows]), 4) if gold_rows else 0.0,
            "hint_accuracy": round(statistics.mean([q["policy_hint"] == q["oracle_hint"] for q in rows]), 4),
            "hint_macro_f1": macro_f1(rows),
            "oracle_hint2_recall": round(statistics.mean([q["policy_hint"] == 2 for q in rows if q["oracle_hint"] == 2]), 4) if any(q["oracle_hint"] == 2 for q in rows) else 0.0,
            "oracle_hint0_recall": round(statistics.mean([q["policy_hint"] == 0 for q in rows if q["oracle_hint"] == 0]), 4) if any(q["oracle_hint"] == 0 for q in rows) else 0.0,
            "hint_gap": round(statistics.mean([abs(q["policy_hint"] - q["oracle_hint"]) for q in rows]), 4),
            "support_recall": round(statistics.mean([q["policy_hint"] >= 1 for q in rows if q["oracle_hint"] >= 1]), 4) if any(q["oracle_hint"] >= 1 for q in rows) else 0.0,
            "over_help_rate": round(statistics.mean([q["policy_hint"] > 0 for q in rows if q["oracle_hint"] == 0]), 4) if any(q["oracle_hint"] == 0 for q in rows) else 0.0,
            "reask_rate": round(statistics.mean([q["asked"] for q in rows]), 4),
            "tokens": round(statistics.mean([q["tokens"] for q in rows]), 1),
            "latency_ms": round(statistics.mean([q["ms"] for q in rows]), 2),
            "candidates": round(statistics.mean([q["candidates"] for q in rows]), 1),
            "misconception_precision": round(sum(q["misc_hit"] for q in gold_rows) / max(1, sum(q["misc_n"] for q in gold_rows)), 4),
        })
    metrics["ablations"] = ab_rows

    if calibr:
        elm_mae = statistics.mean([abs(c["elm_m"] - c["latent"]) for c in calibr])
        ema_mae = statistics.mean([abs(c["ema"] - c["latent"]) for c in calibr])
        try:
            from scipy.stats import spearmanr
            rho_elm = spearmanr([c["latent"] for c in calibr], [c["elm_m"] for c in calibr]).statistic
            rho_ema = spearmanr([c["latent"] for c in calibr], [c["ema"] for c in calibr]).statistic
        except Exception:  # noqa: BLE001
            rho_elm = rho_ema = 0.0
        def _mae(key):
            return round(statistics.mean([abs(c[key] - c["latent"]) for c in calibr]), 4)

        def _rho(key):
            try:
                from scipy.stats import spearmanr
                return round(float(spearmanr([c["latent"] for c in calibr], [c[key] for c in calibr]).statistic), 4)
            except Exception:  # noqa: BLE001
                return 0.0

        labels = [1 if c["latent"] >= 0.45 else 0 for c in calibr]

        def _auc(key):
            try:
                from sklearn.metrics import roc_auc_score
                return round(float(roc_auc_score(labels, [c[key] for c in calibr])), 4)
            except Exception:  # noqa: BLE001
                return 0.0

        metrics["calibration"] = {
            "pairs": len(calibr),
            "high_mastery_rate": round(sum(labels) / max(1, len(labels)), 4),
            "elm_m_mae": _mae("elm_m"), "elm_m_rho": _rho("elm_m"), "elm_m_auc": _auc("elm_m"),
            "beta_mae": _mae("beta"), "beta_rho": _rho("beta"), "beta_auc": _auc("beta"),
            "omega_mae": _mae("omega"), "omega_rho": _rho("omega"), "omega_auc": _auc("omega"),
            "ema_mae": _mae("ema"), "ema_rho": _rho("ema"), "ema_auc": _auc("ema"),
        }

    # 事实质量：保守保留 vs 错误删除
    quality = {"created": 0, "active": 0, "dormant": 0, "retired_stale": 0, "retired_mastered": 0,
               "false_deletions": 0, "retained_outdated": 0}
    for st in final_states:
        facts = FactStore(mem_root).load(st.sid)
        for f in facts:
            if f.get("kind") != "misconception":
                continue
            quality["created"] += 1
            expected = f"option:{st.bias_letter.get(f.get('subject'))}" if st.bias_letter.get(f.get("subject")) else ""
            mid = str(f.get("misconception_id") or "")
            fstatus = str(f.get("status") or "")
            if fstatus == "retired":
                reason = str(f.get("retired_reason") or "")
                if reason == "stale":
                    quality["retired_stale"] += 1
                elif reason == "mastered":
                    quality["retired_mastered"] += 1
                if expected and mid == expected:
                    quality["false_deletions"] += 1
            elif fstatus == "dormant":
                quality["dormant"] = quality.get("dormant", 0) + 1
            else:
                quality["active"] += 1
                if mid != expected:
                    quality["retained_outdated"] += 1
    quality["false_deletion_rate"] = round(quality["false_deletions"] / max(1, quality["created"]), 4)
    quality["outdated_active_rate"] = round(quality["retained_outdated"] / max(1, quality["active"]), 4)
    metrics["fact_quality"] = quality

    n = counterfactual["with_fact"]
    metrics["counterfactual"] = {
        "fact_cases": counterfactual["with_fact"],
        "fact_level_change_rate": round(counterfactual["fact_level_change"] / max(1, counterfactual["with_fact"]), 4),
        "diagnosis_loss_rate": round(counterfactual["diagnosis_loss"] / max(1, counterfactual["with_fact"]), 4),
        "belief_cases": counterfactual["with_belief"],
        "belief_level_change_rate": round(counterfactual["belief_level_change"] / max(1, counterfactual["with_belief"]), 4),
    }

    # 重放验证
    replay = svc.verify("sim_00", rounds=3)
    metrics["replay"] = replay

    out_dir.mkdir(parents=True, exist_ok=True)
    (out_dir / "metrics.json").write_text(json.dumps(metrics, ensure_ascii=False, indent=1), "utf-8")
    with (out_dir / "queries.jsonl").open("w", encoding="utf-8") as f:
        for q in queries:
            f.write(json.dumps(q, ensure_ascii=False) + "\n")
    return metrics


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--students", type=int, default=12)
    ap.add_argument("--sessions", type=int, default=20)
    ap.add_argument("--out", default=str(ROOT / "reports" / "elm"))
    args = ap.parse_args()
    m = simulate(args.students, args.sessions, Path(args.out))
    print(json.dumps({k: m[k] for k in ("calibration", "fact_quality", "counterfactual", "replay")},
                     ensure_ascii=False, indent=1))
    for row in m["ablations"]:
        print(row)


if __name__ == "__main__":
    main()
