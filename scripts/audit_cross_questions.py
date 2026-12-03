"""跨章节综合题质量审计：结构、解析、答案分布、重复与可疑项。

只产出报告，不删除、不改题库。
"""
from __future__ import annotations

import json
import pathlib
import re
from collections import Counter

ROOT = pathlib.Path(__file__).resolve().parent.parent
BANK = ROOT / "data" / "content" / "bank" / "questions.json"
OUT = ROOT / "reports" / "questions" / "cross_review.md"


def norm(s: str) -> str:
    return re.sub(r"\s+", "", str(s or ""))


def main() -> None:
    bank = json.loads(BANK.read_text(encoding="utf-8"))
    items = [q for q in bank if len([c for c in (q.get("concepts") or []) if c]) >= 2]
    flags = Counter()
    rows = []
    seen = {}
    for q in items:
        text = str(q.get("text") or "")
        opts = [str(o) for o in (q.get("options") or [])]
        ans = str(q.get("answer") or "").strip()
        exp = str(q.get("explanation") or "")
        concepts = [str(c) for c in q.get("concepts") or []]
        issues = []
        if len(opts) != 4:
            issues.append("options!=4")
        if ans and len(ans) == 1 and ans.upper() in "ABCD" and opts:
            if "ABCD".index(ans.upper()) >= len(opts):
                issues.append("answer_out_of_range")
        elif opts and ans not in opts:
            issues.append("answer_not_in_options")
        if len(norm(exp)) < 12:
            issues.append("explanation_short")
        if any(p in text or any(p in o for o in opts) for p in ("以上都", "都不对", "都正确")):
            issues.append("banned_option")
        key = norm(text)
        if key in seen:
            issues.append("duplicate")
        seen[key] = 1
        if not any(c in exp for c in concepts):
            issues.append("explanation_no_concept")
        if len(opts) >= 2:
            lengths = [len(o) for o in opts]
            if max(lengths) > 3 * max(1, min(lengths)):
                issues.append("option_length_skew")
        for i in issues:
            flags[i] += 1
        rows.append({"id": q.get("id"), "concepts": concepts,
                     "text": text[:90], "answer": ans, "difficulty": q.get("difficulty"),
                     "issues": issues})

    lines = [
        "# 跨章节综合题质量审计", "",
        f"- 多概念题：{len(items)}",
        f"- 有问题标记：{sum(1 for r in rows if r['issues'])}",
        f"- 答案分布：{dict(sorted(Counter(r['answer'] for r in rows).items()))}",
        "", "## 风险标记", "",
    ]
    for k, v in flags.most_common():
        lines.append(f"- {k}: {v}")
    lines += ["", "## 需人工重点看", ""]
    for r in rows:
        if r["issues"]:
            lines.append(f"- `{r['id']}` {'/'.join(r['issues'])} | {r['concepts']} | {r['text']}")
    lines += ["", "## 抽样", ""]
    for r in rows[:12]:
        lines.append(f"### {r['id']} | {r['concepts']} | 答案 {r['answer']} | 难度 {r['difficulty']}")
        lines.append(f"{r['text']}")
        lines.append("")
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text("\n".join(lines) + "\n", "utf-8")
    print(f"items={len(items)} flagged={sum(1 for r in rows if r['issues'])} report={OUT}")
    print("flags:", dict(flags))


if __name__ == "__main__":
    main()
