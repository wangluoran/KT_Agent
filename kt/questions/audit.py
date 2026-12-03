"""题库审计：校验失败、重复、答案分布、难度与概念覆盖。"""
from __future__ import annotations

from collections import Counter

from kt.questions.balance import answer_distribution, balance_batch
from kt.questions.dedupe import find_duplicates
from kt.questions.model import normalize_item
from kt.questions.validate import validate_item


def audit_items(items: list[dict], *, threshold: float = 0.9, do_dedupe: bool = True) -> dict:
    normalized = [normalize_item(it) for it in items]
    failures: Counter[str] = Counter()
    invalid: list[dict] = []
    for item in normalized:
        res = validate_item(item)
        if not res["ok"]:
            failures.update(res["issues"])
            invalid.append({"id": item["id"], "issues": res["issues"]})
    duplicates = find_duplicates(normalized, threshold=threshold) if do_dedupe else []
    balanced = balance_batch(normalized)
    diffs = [float(i.get("difficulty") or 0.5) for i in normalized]
    concepts = {c for i in normalized for c in (i.get("concept_ids") or [])}
    return {
        "count": len(normalized),
        "invalid": len(invalid),
        "invalid_samples": invalid[:10],
        "failure_counts": dict(failures),
        "duplicate_pairs": len(duplicates),
        "duplicates": duplicates[:20],
        "answer_distribution": answer_distribution(normalized),
        "balanced_distribution": answer_distribution(balanced),
        "difficulty": {
            "min": round(min(diffs), 3) if diffs else 0,
            "mean": round(sum(diffs) / len(diffs), 3) if diffs else 0,
            "max": round(max(diffs), 3) if diffs else 0,
        },
        "concepts": len(concepts),
        "concepts_sample": sorted(concepts)[:20],
    }
