"""批量生成跨章节综合题 candidate。

用法：
  python scripts/generate_cross_candidates.py --count 2 --workers 3
只写 data/content/generated/candidates/，不发布、不进学生题库。
"""
from __future__ import annotations

import argparse
import json
import sys
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from kt.agents import Agent  # noqa: E402
from kt.question_gen import CAND_DIR, QuestionGenerator  # noqa: E402


def load() -> tuple[list[dict], dict[str, str]]:
    links = json.loads((ROOT / "data" / "content" / "graph" / "cross_links.json")
                       .read_text("utf-8")).get("links") or []
    courses = json.loads((ROOT / "data" / "content" / "courses.json").read_text("utf-8"))
    modules = {c["name"]: c.get("module", "") for c in courses.get("concepts") or []}
    return links, modules


def existing_pairs() -> set[tuple[str, str]]:
    out: set[tuple[str, str]] = set()
    if not CAND_DIR.exists():
        return out
    for p in CAND_DIR.glob("*.json"):
        try:
            data = json.loads(p.read_text("utf-8"))
            target = data.get("target") or {}
            a, b = target.get("concept"), target.get("concept2")
            if a and b:
                out.add((a, b))
        except Exception:  # noqa: BLE001
            continue
    return out


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--count", type=int, default=2)
    ap.add_argument("--workers", type=int, default=3)
    ap.add_argument("--limit", type=int, default=0)
    ap.add_argument("--force", action="store_true")
    ap.add_argument("--timeout", type=int, default=60)
    args = ap.parse_args()

    links, modules = load()
    if args.limit:
        links = links[:args.limit]
    done = existing_pairs()
    todo = [x for x in links if args.force or (x["a"], x["b"]) not in done]
    print(f"pairs={len(links)} existing={len(links) - len(todo)} todo={len(todo)}")

    agent = Agent.build()
    gen = QuestionGenerator(agent)

    def one(link: dict) -> dict:
        a, b = link["a"], link["b"]
        target = {
            "concept": a, "concept2": b,
            "module": modules.get(a, ""), "level": 3,
            "m": 0.8, "status": "independent",
            "misconception": "", "context": "",
        }
        t0 = time.time()
        try:
            items = gen.generate_candidates(target, n=args.count, timeout=args.timeout)
            return {"a": a, "b": b, "ok": True, "count": len(items),
                    "ids": [q.get("id") for q in items],
                    "seconds": round(time.time() - t0, 1),
                    "errors": [i for q in items for i in ((q.get("validation") or {}).get("issues") or [])]}
        except Exception as e:  # noqa: BLE001
            return {"a": a, "b": b, "ok": False, "count": 0,
                    "seconds": round(time.time() - t0, 1), "error": str(e)[:200]}

    results = []
    if args.workers <= 1:
        for link in todo:
            r = one(link)
            results.append(r)
            print(f"{r['a']} × {r['b']}: {r.get('count', 0)} ({r.get('seconds')}s)")
    else:
        with ThreadPoolExecutor(max_workers=args.workers) as ex:
            futs = {ex.submit(one, link): link for link in todo}
            for f in as_completed(futs):
                r = f.result()
                results.append(r)
                print(f"{r['a']} × {r['b']}: {r.get('count', 0)} ({r.get('seconds')}s)")

    # 统计累计候选（而不是只统计本次），便于分批生成
    by_pair: dict[tuple[str, str], list[dict]] = {}
    if CAND_DIR.exists():
        for p in CAND_DIR.glob("*.json"):
            try:
                data = json.loads(p.read_text("utf-8"))
            except Exception:  # noqa: BLE001
                continue
            t = data.get("target") or {}
            a, b = t.get("concept"), t.get("concept2")
            if a and b:
                by_pair.setdefault((a, b), []).extend(data.get("questions") or [])
    covered = len(by_pair)
    all_items = [q for qs in by_pair.values() for q in qs]
    valid = sum(1 for q in all_items if (q.get("validation") or {}).get("ok"))
    missing = [(x["a"], x["b"]) for x in links if (x["a"], x["b"]) not in by_pair]
    report = ROOT / "reports" / "questions"
    report.mkdir(parents=True, exist_ok=True)
    lines = [
        "# 跨章节综合题批量生成", "",
        f"- 概念对：{len(links)}；已覆盖：{covered}；缺：{len(missing)}",
        f"- 累计 candidate：{len(all_items)}；校验通过：{valid}",
        f"- 本次运行：{len(todo)} 对；本次生成：{sum(r.get('count', 0) for r in results)}",
        "", "| 概念 A | 概念 B | candidate | 状态 |", "|---|---|---|---|",
    ]
    for link in sorted(links, key=lambda x: (x["a"], x["b"])):
        qs = by_pair.get((link["a"], link["b"]), [])
        state = "待生成" if not qs else ("校验通过" if all((q.get("validation") or {}).get("ok") for q in qs) else "有问题")
        lines.append(f"| {link['a']} | {link['b']} | {len(qs)} | {state} |")
    if missing:
        lines += ["", "## 未覆盖", ""] + [f"- {a} × {b}" for a, b in missing]
    (report / "cross_batch.md").write_text("\n".join(lines) + "\n", "utf-8")
    print(f"done pairs={covered}/{len(links)} candidates={len(all_items)} valid={valid} report={report / 'cross_batch.md'}")


if __name__ == "__main__":
    main()
