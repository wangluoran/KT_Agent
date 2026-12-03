"""Q4 评测：概念复习负荷、迁移状态、规划先修合规。

用法：python scripts/q4_eval.py
输出：reports/review/q4_eval.md
"""
from __future__ import annotations

import json
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from kt.elm.service import ELMService  # noqa: E402
from kt.graph.store import GraphStore  # noqa: E402
from kt.questions.planner import build_targets  # noqa: E402
from kt.review import scheduler as rs  # noqa: E402


def main() -> None:
    graph = GraphStore().load()
    elm = ELMService()
    now = int(time.time())
    students = sorted(p.name for p in (ROOT / "data" / "students").iterdir() if p.is_dir())
    rows = []
    total_due = total_sched = total_lapses = 0
    total_targets = total_violations = 0
    for sid in students:
        doc = rs.load(sid)
        concepts = doc.get("concepts") or {}
        due = [c for c, e in concepts.items() if int(e.get("due") or 0) <= now]
        intervals = [int(e.get("interval") or 0) for e in concepts.values()]
        lapses = sum(int(e.get("lapses") or 0) for e in concepts.values())
        targets = build_targets(elm, sid, graph, limit=20) if concepts else []
        violations = 0
        for t in targets:
            # 目标概念不应存在未满足前置
            from kt.graph.query import unmet_prereqs
            beliefs = elm.beliefs(sid, "concept")
            facts = elm.facts(sid, now=now)
            from kt.graph.overlay import build_overlay
            ov = build_overlay(graph, beliefs, facts, now=now)
            if unmet_prereqs(graph, t["concept"], ov):
                violations += 1
        total_due += len(due)
        total_sched += len(concepts)
        total_lapses += lapses
        total_targets += len(targets)
        total_violations += violations
        rows.append((sid, len(concepts), len(due), round(sum(intervals) / max(1, len(intervals)), 1),
                     lapses, len(targets), violations))

    out = ROOT / "reports" / "review"
    out.mkdir(parents=True, exist_ok=True)
    lines = [
        "# Q4 复习与规划评测", "",
        f"- 学生数：{len(students)}",
        f"- 已排复习概念：{total_sched}",
        f"- 当前到期：{total_due}",
        f"- 累计 lapses：{total_lapses}",
        f"- 规划目标：{total_targets}，先修违规：{total_violations}",
        "", "| 学生 | 概念 | 到期 | 平均间隔(天) | lapses | 目标 | 先修违规 |",
        "|---|---|---|---|---|---|---|",
    ]
    for r in rows:
        lines.append("| " + " | ".join(str(x) for x in r) + " |")
    (out / "q4_eval.md").write_text("\n".join(lines) + "\n", "utf-8")
    print("\n".join(lines[:8]))
    print("report:", out / "q4_eval.md")


if __name__ == "__main__":
    main()
