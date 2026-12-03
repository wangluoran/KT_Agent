"""审计现有题库与生成题池（Q1 基线）。

用法：python scripts/audit_questions.py
输出：reports/questions/audit.md + 终端摘要
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from kt.questions.audit import audit_items  # noqa: E402


def load_items() -> list[dict]:
    items: list[dict] = []
    bank = ROOT / "data" / "content" / "bank" / "questions.json"
    if bank.exists():
        for q in json.loads(bank.read_text("utf-8")):
            q = dict(q)
            q["_source"] = "bank"
            items.append(q)
    for f in sorted((ROOT / "data" / "content" / "generated" / "questions").glob("*.json")):
        try:
            data = json.loads(f.read_text("utf-8"))
        except Exception:
            continue
        for q in data.get("questions") or []:
            q = dict(q)
            q["_source"] = f"pool:{data.get('concept')}:L{data.get('level')}"
            items.append(q)
    return items


def main() -> None:
    items = load_items()
    report = audit_items(items)
    out = ROOT / "reports" / "questions"
    out.mkdir(parents=True, exist_ok=True)
    lines = [
        "# 题库审计（Q1 基线）", "",
        f"- 题目总数：{report['count']}",
        f"- 校验失败：{report['invalid']}",
        f"- 重复对：{report['duplicate_pairs']}",
        f"- 答案分布：{report['answer_distribution']}",
        f"- 均衡后分布：{report['balanced_distribution']}",
        f"- 难度：{report['difficulty']}",
        f"- 概念覆盖：{report['concepts']}",
        "", "## 失败类型", "",
    ]
    for k, v in sorted(report["failure_counts"].items(), key=lambda x: -x[1]):
        lines.append(f"- {k}: {v}")
    lines += ["", "## 重复样例", ""]
    for d in report["duplicates"][:10]:
        lines.append(f"- {d['kind']} {d['score']} {d['a']} / {d['b']}：{d['text']}")
    (out / "audit.md").write_text("\n".join(lines) + "\n", "utf-8")

    print(f"items={report['count']} invalid={report['invalid']} dup_pairs={report['duplicate_pairs']}")
    print("answers:", report["answer_distribution"], "-> balanced:", report["balanced_distribution"])
    print("difficulty:", report["difficulty"], "concepts:", report["concepts"])
    print("failures:", report["failure_counts"])
    print("report:", out / "audit.md")


if __name__ == "__main__":
    main()
