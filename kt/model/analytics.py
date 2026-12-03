"""离线分析：学生画像统计、班级教师报告、薄弱知识点推荐。

数据来源（不再依赖任何训练交互日志）：
  - Memory 增量交互记录（data/memory/<student_id>/interactions.jsonl）
  - question_context.json（题目→知识点，题目侧资产，随权重/仓库交付）

设计原则：学生是否"有数据"完全取决于其是否产生了交互；没有交互的学生
画像为空（由调用方给出友好提示），而不是去读数据集预置历史。
"""
from __future__ import annotations

import json
from collections import Counter, defaultdict
from pathlib import Path

from kt.paths import DATA

# data/analytics_cache.json：按交互增量重算的画像缓存（可选）
CACHE = DATA / "analytics_cache.json"


class Analytics:
    """基于增量交互（Memory）的分析器；内存缓存学生画像。"""

    def __init__(self, data_dir: Path = DATA, predictor=None):
        self.data_dir = Path(data_dir)
        self.predictor = predictor
        self.context = json.loads((self.data_dir / "question_context.json").read_text("utf-8"))
        self.mappings = json.loads((self.data_dir / "mappings.json").read_text("utf-8"))
        # 题目文本：problem_id -> text
        self.text: dict[str, str] = {}
        txt_path = self.data_dir / "question_text.jsonl"
        if txt_path.exists():
            for line in txt_path.read_text("utf-8").splitlines():
                if not line.strip():
                    continue
                r = json.loads(line)
                self.text[r["problem_id"]] = r["text"]
        self.all_concepts = sorted({str(c) for ctx in self.context for c in (ctx.get("concepts") or []) if str(c).strip()})
        # problem_id -> 内置 item 索引（用于读知识点）；用户题库题走 predictor
        self._pid_to_item: dict[str, int] = {pid: i for i, pid in enumerate(self.mappings["items"])}

    # ── 内部：解析一次交互的知识点 ──
    def _concepts_of(self, rec: dict) -> list[str]:
        cs = [str(c).strip() for c in (rec.get("concepts") or []) if str(c).strip()]
        if cs:
            return cs
        # 回退：按 problem_id 找内置题目知识点
        pid = str(rec.get("problem_id") or "")
        item = self._pid_to_item.get(pid)
        if item is not None:
            return [str(c).strip() for c in (self.context[item].get("concepts") or []) if str(c).strip()]
        return []

    # ── 单生画像（基于增量交互记录）──
    def student_profile(self, interactions: list[dict], student_id: str = "") -> dict:
        """由该生增量交互记录生成统计画像（无任何数据集依赖）。"""
        records = [r for r in (interactions or []) if r]
        if not records:
            return {"error": "该学生暂无作答交互记录。请先完成几道题，系统会自动累积历史再生成画像。"}
        n = len(records)
        labels = [1 if r.get("label") else 0 for r in records]
        acc = sum(labels) / n
        ts = [int(r.get("timestamp") or 0) for r in records]

        concept_stats: dict[str, list[int]] = defaultdict(lambda: [0, 0])
        for r in records:
            ok = 1 if r.get("label") else 0
            for c in self._concepts_of(r):
                if c:
                    concept_stats[c][0] += ok
                    concept_stats[c][1] += 1

        mastery, weak, strong = {}, [], []
        for c, (ok, tot) in concept_stats.items():
            if tot <= 0:
                continue
            m = ok / tot
            mastery[c] = round(m, 3)
            if m < 0.6:
                weak.append({"concept": c, "mastery": round(m, 3), "attempts": tot})
            if m > 0.85:
                strong.append({"concept": c, "mastery": round(m, 3), "attempts": tot})
        weak.sort(key=lambda x: x["mastery"])
        strong.sort(key=lambda x: -x["mastery"])

        if n > 1 and max(ts) > min(ts):
            span_days = max((max(ts) - min(ts)) / 86400.0, 1.0)
            recent_days = 30.0
            recent = sum(1 for t in ts if t >= max(ts) - recent_days * 86400)
            intensity = round(recent / recent_days, 2)
            freq_per_day = round(n / span_days, 2)
        else:
            intensity, freq_per_day = 0.0, 0.0

        return {
            "user_id": student_id,
            "total_answered": n,
            "accuracy": round(acc, 3),
            "recent_intensity_per_day": intensity,
            "freq_per_day": freq_per_day,
            "num_weak_concepts": len(weak),
            "num_strong_concepts": len(strong),
            "weak_concepts": weak[:12],
            "strong_concepts": strong[:12],
            "concept_mastery": mastery,
        }

    # ── 推荐：根据薄弱知识点找未做过的相关题目 ──
    def recommend(self, interactions: list[dict], student_id: str = "", top_k: int = 5) -> dict:
        profile = self.student_profile(interactions, student_id)
        if "error" in profile:
            return profile
        done = {str(r.get("problem_id")) for r in (interactions or [])}
        weak_conc = {w["concept"] for w in profile["weak_concepts"]}
        scored = []
        for item, ctx in enumerate(self.context):
            pid = self.mappings["items"][item]
            if pid in done:
                continue
            conc = {str(c).strip() for c in (ctx.get("concepts") or []) if str(c).strip()}
            overlap = conc & weak_conc
            if overlap:
                scored.append({
                    "item": item, "problem_id": pid,
                    "text": (self.text.get(pid) or "")[:160],
                    "matched_concepts": sorted(overlap)[:4],
                    "score": len(overlap),
                })
        scored.sort(key=lambda x: -x["score"])
        return {"user_id": student_id, "recommendations": scored[:top_k],
                "weak_concepts": profile["weak_concepts"]}

    # ── 班级教师报告（对传入的多个学生画像聚合）──
    def class_report(self, student_profiles: list[dict]) -> dict:
        """聚合多名学生的画像（由调用方为每个学生传入其画像）。

        无数据集依赖：调用方遍历班级成员，用各自 Memory 交互生成画像后传入。
        """
        profiles = [p for p in (student_profiles or []) if p and "error" not in p]
        concept_sum: dict[str, list] = defaultdict(lambda: [0.0, 0])
        for p in profiles:
            for c, m in p.get("concept_mastery", {}).items():
                concept_sum[c][0] += m
                concept_sum[c][1] += 1
        heat = {c: round(s / cnt, 3) for c, (s, cnt) in concept_sum.items() if cnt >= 3}
        heat_sorted = sorted(heat.items(), key=lambda x: x[1])
        warnings = [{"concept": c, "class_mastery": m} for c, m in heat_sorted if m < 0.6]
        dist = [{"user_id": p["user_id"], "accuracy": p["accuracy"], "answered": p["total_answered"]} for p in profiles]
        return {
            "student_count": len(profiles),
            "class_avg_accuracy": round(sum(p["accuracy"] for p in profiles) / max(len(profiles), 1), 3),
            "concept_heatmap": [{"concept": c, "mastery": m} for c, m in heat_sorted],
            "warning_concepts": warnings,
            "students": dist,
        }
