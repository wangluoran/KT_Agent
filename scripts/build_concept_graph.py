"""构建概念图谱 KG1：课程先修 + 题库索引 + 共现边。

用法：
  python scripts/build_concept_graph.py
  python scripts/build_concept_graph.py --no-questions
输出：
  data/content/graph/kg-YYYYMMDD.json
  data/content/graph/latest.json
  reports/graph/audit.md
不覆盖旧的 data/content/knowledge_graph.json。
"""
from __future__ import annotations

import argparse
import json
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from kt.elm.io_utils import write_json_atomic  # noqa: E402
from kt.graph.build import build_graph  # noqa: E402
from kt.graph.layout import compute_layout  # noqa: E402


def load() -> tuple[dict, list[dict]]:
    courses = json.loads((ROOT / "data" / "content" / "courses.json").read_text("utf-8"))
    questions = json.loads((ROOT / "data" / "content" / "bank" / "questions.json").read_text("utf-8"))
    return courses, questions


def audit_md(graph: dict) -> str:
    s = graph["stats"]
    v = graph.get("validation") or {}
    lines = [
        "# KG1 概念图谱审计", "",
        f"- 版本：{graph['version']}",
        f"- 内容哈希：`{graph['hash']}`",
        f"- 节点：{s['nodes']}（{s['node_types']}）",
        f"- 边：{s['edges']}（{s['edge_rels']}）",
        f"- 概念：{s['concepts']}（课程 {s['course_concepts']}，题库补充 {s['bank_only_concepts']}）",
        f"- 根节点：{s['roots']}（课程 {s['course_roots']}，题库补充 {s['roots'] - s['course_roots']}）；模块：{s['modules']}",
        f"- 跨章节边：{s.get('cross_chapter_edges', 0)}",
        f"- 题目映射率：{s['mapping_rate']:.1%}（{s['mapped_questions']}/{s['questions']}）",
        f"- 校验：{'通过' if v.get('ok') else '有问题'}；先修边 {v.get('prereq_edges')}，环 {len(v.get('cycles') or [])}",
        "",
        "## 课程概念无题目", "",
    ]
    missing = [n for n in graph["nodes"] if n.get("source") == "course" and not n.get("has_items")]
    lines += [f"- {n['label']}" for n in missing[:40]] or ["- 无"]
    lines += ["", "## 构建问题", ""]
    lines += [f"- {i}" for i in (graph.get("issues") or [])[:40]] or ["- 无"]
    return "\n".join(lines) + "\n"


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--no-questions", action="store_true")
    args = ap.parse_args()

    courses, questions = load()
    links_path = ROOT / "data" / "content" / "graph" / "cross_links.json"
    cross_links = json.loads(links_path.read_text("utf-8")).get("links") if links_path.exists() else []
    graph = build_graph(courses, questions, include_questions=not args.no_questions,
                        cross_links=cross_links)
    layout = compute_layout(graph)
    graph["layout"] = {"modules": layout["modules"], "nodes": layout["nodes"]}

    out_dir = ROOT / "data" / "content" / "graph"
    out_dir.mkdir(parents=True, exist_ok=True)
    stamp = time.strftime("%Y%m%d")
    path = out_dir / f"kg-{stamp}.json"
    write_json_atomic(path, graph)
    write_json_atomic(out_dir / "latest.json", {
        "file": path.name, "version": graph["version"],
        "hash": graph["hash"], "generated_at": int(time.time()),
        "stats": graph["stats"],
    })
    report = ROOT / "reports" / "graph"
    report.mkdir(parents=True, exist_ok=True)
    (report / "audit.md").write_text(audit_md(graph), "utf-8")

    print(f"graph: {path}")
    print("stats:", json.dumps(graph["stats"], ensure_ascii=False))
    print("validation:", json.dumps(graph.get("validation") or {}, ensure_ascii=False)[:500])
    print("report:", report / "audit.md")


if __name__ == "__main__":
    main()
