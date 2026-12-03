"""去重：精确重复 + 文本近似重复（可替换为嵌入相似度）。"""
from __future__ import annotations

import difflib
from collections import defaultdict

from kt.questions.model import norm_text


def similarity(a: str, b: str) -> float:
    return difflib.SequenceMatcher(None, norm_text(a), norm_text(b)).ratio()


def find_duplicates(items: list[dict], threshold: float = 0.9) -> list[dict]:
    """返回重复对；exact 优先，near 按相似度降序。"""
    exact: dict[str, list[dict]] = defaultdict(list)
    for item in items:
        exact[norm_text(item.get("text", ""))].append(item)
    pairs: list[dict] = []
    for key, group in exact.items():
        if len(group) > 1:
            for i in range(1, len(group)):
                pairs.append({
                    "kind": "exact", "score": 1.0,
                    "a": group[0].get("id"), "b": group[i].get("id"),
                    "text": group[0].get("text", "")[:120],
                })
    seen = {(p["a"], p["b"]) for p in pairs}
    # 近似：按长度分桶，避免全量两两比较
    buckets: dict[int, list[dict]] = defaultdict(list)
    for item in items:
        n = len(norm_text(item.get("text", "")))
        if n:
            buckets[n // 40].append(item)
    for bucket in buckets.values():
        for i in range(len(bucket)):
            for j in range(i + 1, len(bucket)):
                a, b = bucket[i], bucket[j]
                key = (a.get("id"), b.get("id"))
                if key in seen or key[::-1] in seen:
                    continue
                ta, tb = a.get("text", ""), b.get("text", "")
                if not ta or not tb:
                    continue
                score = similarity(ta, tb)
                if score >= threshold:
                    pairs.append({"kind": "near", "score": round(score, 3),
                                  "a": a.get("id"), "b": b.get("id"),
                                  "text": ta[:120]})
    pairs.sort(key=lambda p: (p["kind"] != "exact", -p["score"]))
    return pairs
